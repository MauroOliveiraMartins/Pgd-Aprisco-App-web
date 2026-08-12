from dotenv import load_dotenv
from pathlib import Path
import os

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends, UploadFile, File, Query, Header
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, BeforeValidator, ConfigDict
from typing import List, Optional, Annotated, Literal
from datetime import datetime, timezone, timedelta
from bson import ObjectId
from fastapi.responses import StreamingResponse
import bcrypt
import jwt
import logging
import io
import uuid
import requests

# ------------------------------------------------------------------ DB / APP
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI(title="Aprisco Church PGD")
api = APIRouter(prefix="/api")

JWT_ALGORITHM = "HS256"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("aprisco")

# ------------------------------------------------------------------ OBJECT STORAGE
STORAGE_BASE = (os.environ.get("INTEGRATION_PROXY_URL") or "").strip() or "https://integrations.emergentagent.com"
STORAGE_URL = STORAGE_BASE.rstrip("/") + "/objstore/api/v1/storage"
EMERGENT_KEY = os.environ.get("EMERGENT_LLM_KEY")
APP_NAME = "aprisco-pgd"
storage_key = None
MIME_TYPES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "webp": "image/webp", "gif": "image/gif"}


def init_storage(force: bool = False):
    global storage_key
    if storage_key and not force:
        return storage_key
    resp = requests.post(f"{STORAGE_URL}/init", json={"emergent_key": EMERGENT_KEY}, timeout=30)
    resp.raise_for_status()
    storage_key = resp.json()["storage_key"]
    return storage_key


def put_object(path: str, data: bytes, content_type: str) -> dict:
    key = init_storage()
    resp = requests.put(f"{STORAGE_URL}/objects/{path}",
                        headers={"X-Storage-Key": key, "Content-Type": content_type},
                        data=data, timeout=120)
    if resp.status_code == 404:
        key = init_storage(force=True)
        resp = requests.put(f"{STORAGE_URL}/objects/{path}",
                            headers={"X-Storage-Key": key, "Content-Type": content_type},
                            data=data, timeout=120)
    resp.raise_for_status()
    return resp.json()


def get_object(path: str):
    key = init_storage()
    resp = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    if resp.status_code == 404:
        key = init_storage(force=True)
        resp = requests.get(f"{STORAGE_URL}/objects/{path}", headers={"X-Storage-Key": key}, timeout=60)
    resp.raise_for_status()
    return resp.content, resp.headers.get("Content-Type", "application/octet-stream")

# ------------------------------------------------------------------ HELPERS
PyObjectId = Annotated[str, BeforeValidator(str)]


def now_utc():
    return datetime.now(timezone.utc)


def hash_password(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except Exception:
        return False


def get_jwt_secret() -> str:
    return os.environ["JWT_SECRET"]


def create_access_token(user_id: str, email: str, role: str) -> str:
    payload = {
        "sub": user_id, "email": email, "role": role,
        "exp": now_utc() + timedelta(days=7), "type": "access",
    }
    return jwt.encode(payload, get_jwt_secret(), algorithm=JWT_ALGORITHM)


def serialize(doc):
    if not doc:
        return doc
    doc = dict(doc)
    doc["id"] = str(doc.pop("_id"))
    doc.pop("password_hash", None)
    return doc


async def get_current_user(request: Request) -> dict:
    token = request.cookies.get("access_token")
    if not token:
        auth = request.headers.get("Authorization", "")
        if auth.startswith("Bearer "):
            token = auth[7:]
    if not token:
        raise HTTPException(status_code=401, detail="Não autenticado")
    try:
        payload = jwt.decode(token, get_jwt_secret(), algorithms=[JWT_ALGORITHM])
        user = await db.users.find_one({"_id": ObjectId(payload["sub"])})
        if not user:
            raise HTTPException(status_code=401, detail="Usuário não encontrado")
        return serialize(user)
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Sessão expirada")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Token inválido")


def require_role(*roles):
    async def checker(user: dict = Depends(get_current_user)):
        if user["role"] not in roles:
            raise HTTPException(status_code=403, detail="Permissão insuficiente")
        return user
    return checker


# ------------------------------------------------------------------ MODELS
class RegisterInput(BaseModel):
    name: str
    email: EmailStr
    password: str
    role: str = "membro"
    phone: Optional[str] = ""


class LoginInput(BaseModel):
    email: EmailStr
    password: str


class GroupInput(BaseModel):
    name: str
    leader_id: Optional[str] = None
    coleader_id: Optional[str] = None
    day_of_week: str = "Terça"
    time: str = "19:30"
    neighborhood: str = ""
    address: str = ""
    category: str = "Misto"
    capacity: int = 12
    description: str = ""
    active: bool = True


class MemberInput(BaseModel):
    name: str
    phone: Optional[str] = ""
    email: Optional[str] = ""
    group_id: Optional[str] = None
    is_visitor: bool = False


class AttendanceInput(BaseModel):
    group_id: str
    date: str
    present_member_ids: List[str] = []
    visitors_count: int = 0
    word_summary: str = ""
    prayer_requests: str = ""
    offering: float = 0.0


class EventInput(BaseModel):
    title: str
    description: str = ""
    date: str
    time: str = ""
    type: str = "reuniao"
    phase: Optional[str] = None


class ContactInput(BaseModel):
    name: str
    phone: str
    group_id: str
    message: str = ""


# ------------------------------------------------------------------ AUTH ROUTES
def _auth_response(user_doc):
    token = create_access_token(str(user_doc["_id"]), user_doc["email"], user_doc["role"])
    data = serialize(user_doc)
    return {"user": data, "access_token": token, "token_type": "bearer"}


@api.post("/auth/register")
async def register(inp: RegisterInput, response: Response):
    email = inp.email.lower()
    if await db.users.find_one({"email": email}):
        raise HTTPException(status_code=400, detail="E-mail já cadastrado")
    if inp.role not in ("coordenador", "lider", "membro"):
        raise HTTPException(status_code=400, detail="Papel inválido")
    doc = {
        "name": inp.name, "email": email, "password_hash": hash_password(inp.password),
        "role": inp.role, "phone": inp.phone or "", "created_at": now_utc().isoformat(),
    }
    res = await db.users.insert_one(doc)
    doc["_id"] = res.inserted_id
    return _auth_response(doc)


@api.post("/auth/login")
async def login(inp: LoginInput):
    email = inp.email.lower()
    user = await db.users.find_one({"email": email})
    if not user or not verify_password(inp.password, user["password_hash"]):
        raise HTTPException(status_code=401, detail="E-mail ou senha incorretos")
    return _auth_response(user)


@api.get("/auth/me")
async def me(user: dict = Depends(get_current_user)):
    return user


@api.post("/auth/logout")
async def logout(response: Response):
    response.delete_cookie("access_token", path="/")
    return {"ok": True}


# ------------------------------------------------------------------ USERS
@api.get("/users")
async def list_users(role: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {}
    if role:
        q["role"] = role
    users = await db.users.find(q).sort("name", 1).to_list(500)
    return [serialize(u) for u in users]


@api.post("/users")
async def create_user(inp: RegisterInput, user: dict = Depends(require_role("coordenador"))):
    return await register(inp, Response())


# ------------------------------------------------------------------ GROUPS
async def _enrich_group(g):
    g = serialize(g)
    for key in ("leader_id", "coleader_id"):
        uid = g.get(key)
        if uid:
            u = await db.users.find_one({"_id": ObjectId(uid)}) if ObjectId.is_valid(uid) else None
            g[key.replace("_id", "_name")] = u["name"] if u else None
        else:
            g[key.replace("_id", "_name")] = None
    g["member_count"] = await db.members.count_documents({"group_id": g["id"], "active": True})
    g["photo_path"] = g.get("photo_path")
    return g


@api.get("/groups")
async def list_groups(active_only: bool = False):
    q = {"active": True} if active_only else {}
    groups = await db.groups.find(q).sort("name", 1).to_list(500)
    return [await _enrich_group(g) for g in groups]


@api.post("/groups")
async def create_group(inp: GroupInput, user: dict = Depends(require_role("coordenador"))):
    doc = inp.model_dump()
    doc["created_at"] = now_utc().isoformat()
    res = await db.groups.insert_one(doc)
    return await _enrich_group(await db.groups.find_one({"_id": res.inserted_id}))


@api.put("/groups/{group_id}")
async def update_group(group_id: str, inp: GroupInput, user: dict = Depends(require_role("coordenador", "lider"))):
    await db.groups.update_one({"_id": ObjectId(group_id)}, {"$set": inp.model_dump()})
    return await _enrich_group(await db.groups.find_one({"_id": ObjectId(group_id)}))


@api.delete("/groups/{group_id}")
async def delete_group(group_id: str, user: dict = Depends(require_role("coordenador"))):
    await db.groups.delete_one({"_id": ObjectId(group_id)})
    await db.members.delete_many({"group_id": group_id})
    await db.attendance.delete_many({"group_id": group_id})
    return {"ok": True}


@api.post("/groups/{group_id}/photo")
async def upload_group_photo(group_id: str, file: UploadFile = File(...), user: dict = Depends(require_role("coordenador", "lider"))):
    if not ObjectId.is_valid(group_id) or not await db.groups.find_one({"_id": ObjectId(group_id)}):
        raise HTTPException(status_code=404, detail="Grupo não encontrado")
    ext = (file.filename.rsplit(".", 1)[-1].lower() if "." in (file.filename or "") else "jpg")
    if ext not in MIME_TYPES:
        raise HTTPException(status_code=400, detail="Formato inválido (use JPG, PNG ou WEBP)")
    data = await file.read()
    if len(data) > 6 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="Imagem muito grande (máx 6MB)")
    path = f"{APP_NAME}/groups/{group_id}/{uuid.uuid4()}.{ext}"
    try:
        result = put_object(path, data, MIME_TYPES[ext])
    except Exception as e:
        logger.error(f"upload failed: {e}")
        raise HTTPException(status_code=502, detail="Falha no upload da imagem")
    await db.groups.update_one({"_id": ObjectId(group_id)}, {"$set": {"photo_path": result["path"]}})
    return {"photo_path": result["path"]}


@api.get("/group-photo/{path:path}")
async def serve_group_photo(path: str):
    try:
        data, content_type = get_object(path)
    except Exception:
        raise HTTPException(status_code=404, detail="Imagem não encontrada")
    return Response(content=data, media_type=content_type)


# ------------------------------------------------------------------ MEMBERS
@api.get("/members")
async def list_members(group_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {"active": True}
    if group_id:
        q["group_id"] = group_id
    members = await db.members.find(q).sort("name", 1).to_list(2000)
    return [serialize(m) for m in members]


@api.post("/members")
async def create_member(inp: MemberInput, user: dict = Depends(require_role("coordenador", "lider"))):
    doc = inp.model_dump()
    doc.update({"active": True, "created_at": now_utc().isoformat()})
    res = await db.members.insert_one(doc)
    return serialize(await db.members.find_one({"_id": res.inserted_id}))


@api.put("/members/{member_id}")
async def update_member(member_id: str, inp: MemberInput, user: dict = Depends(require_role("coordenador", "lider"))):
    await db.members.update_one({"_id": ObjectId(member_id)}, {"$set": inp.model_dump()})
    return serialize(await db.members.find_one({"_id": ObjectId(member_id)}))


@api.delete("/members/{member_id}")
async def delete_member(member_id: str, user: dict = Depends(require_role("coordenador", "lider"))):
    await db.members.update_one({"_id": ObjectId(member_id)}, {"$set": {"active": False}})
    return {"ok": True}


# ------------------------------------------------------------------ ATTENDANCE
@api.get("/attendance")
async def list_attendance(group_id: Optional[str] = None, user: dict = Depends(get_current_user)):
    q = {}
    if group_id:
        q["group_id"] = group_id
    records = await db.attendance.find(q).sort("date", -1).to_list(1000)
    return [serialize(r) for r in records]


@api.post("/attendance")
async def create_attendance(inp: AttendanceInput, user: dict = Depends(require_role("coordenador", "lider"))):
    doc = inp.model_dump()
    doc.update({"created_by": user["id"], "created_at": now_utc().isoformat()})
    res = await db.attendance.insert_one(doc)
    return serialize(await db.attendance.find_one({"_id": res.inserted_id}))


# ------------------------------------------------------------------ EVENTS
@api.get("/events")
async def list_events():
    events = await db.events.find({}).sort("date", 1).to_list(500)
    return [serialize(e) for e in events]


@api.post("/events")
async def create_event(inp: EventInput, user: dict = Depends(require_role("coordenador", "lider"))):
    doc = inp.model_dump()
    doc["created_at"] = now_utc().isoformat()
    res = await db.events.insert_one(doc)
    return serialize(await db.events.find_one({"_id": res.inserted_id}))


@api.delete("/events/{event_id}")
async def delete_event(event_id: str, user: dict = Depends(require_role("coordenador", "lider"))):
    await db.events.delete_one({"_id": ObjectId(event_id)})
    return {"ok": True}


# ------------------------------------------------------------------ CONTACT (public)
@api.post("/contact")
async def create_contact(inp: ContactInput):
    doc = inp.model_dump()
    doc.update({"created_at": now_utc().isoformat(), "handled": False})
    await db.contacts.insert_one(doc)
    return {"ok": True}


@api.get("/contacts")
async def list_contacts(user: dict = Depends(require_role("coordenador", "lider"))):
    contacts = await db.contacts.find({}).sort("created_at", -1).to_list(500)
    return [serialize(c) for c in contacts]


# ------------------------------------------------------------------ DASHBOARD
@api.get("/dashboard")
async def dashboard(user: dict = Depends(get_current_user)):
    active_groups = await db.groups.count_documents({"active": True})
    total_members = await db.members.count_documents({"active": True})
    leaders = await db.users.count_documents({"role": "lider"})

    # attendance rate over last 6 records-groups
    records = await db.attendance.find({}).sort("date", 1).to_list(2000)
    groups = await db.groups.find({"active": True}).to_list(500)
    capacity_by_group = {str(g["_id"]): await db.members.count_documents({"group_id": str(g["_id"]), "active": True}) for g in groups}

    # group by date -> weekly trend
    weekly = {}
    for r in records:
        d = r["date"]
        gid = r["group_id"]
        present = len(r.get("present_member_ids", [])) + r.get("visitors_count", 0)
        base = max(capacity_by_group.get(gid, 0), 1)
        weekly.setdefault(d, {"present": 0, "base": 0})
        weekly[d]["present"] += present
        weekly[d]["base"] += base
    trend = []
    for d in sorted(weekly.keys())[-8:]:
        w = weekly[d]
        rate = round((w["present"] / w["base"]) * 100) if w["base"] else 0
        trend.append({"date": d, "rate": min(rate, 100), "present": w["present"]})

    avg_rate = round(sum(t["rate"] for t in trend) / len(trend)) if trend else 0

    # groups above 75%
    group_rates = []
    for g in groups:
        gid = str(g["_id"])
        recs = [r for r in records if r["group_id"] == gid]
        base = max(capacity_by_group.get(gid, 0), 1)
        if recs:
            gr = round(sum(len(r.get("present_member_ids", [])) + r.get("visitors_count", 0) for r in recs) / (len(recs) * base) * 100)
        else:
            gr = 0
        group_rates.append({"name": g["name"], "rate": min(gr, 100), "leader_id": g.get("leader_id")})
    group_rates.sort(key=lambda x: x["rate"], reverse=True)
    goal = await get_goal()
    above_75 = [g for g in group_rates if g["rate"] >= goal]

    total_visitors = sum(r.get("visitors_count", 0) for r in records)

    return {
        "active_groups": active_groups,
        "total_members": total_members,
        "leaders": leaders,
        "avg_attendance_rate": avg_rate,
        "goal": goal,
        "trend": trend,
        "group_rates": group_rates[:8],
        "above_75": above_75,
        "total_visitors": total_visitors,
    }


# ------------------------------------------------------------------ SETTINGS (META GLOBAL)
async def get_goal() -> int:
    s = await db.settings.find_one({"key": "global"})
    return int(s.get("attendance_goal", 75)) if s else 75


@api.get("/settings")
async def get_settings(user: dict = Depends(get_current_user)):
    return {"attendance_goal": await get_goal()}


class SettingsInput(BaseModel):
    attendance_goal: int = Field(75, ge=50, le=100)


@api.put("/settings")
async def update_settings(inp: SettingsInput, user: dict = Depends(require_role("coordenador"))):
    await db.settings.update_one({"key": "global"}, {"$set": {"attendance_goal": inp.attendance_goal}}, upsert=True)
    return {"attendance_goal": inp.attendance_goal}


# ------------------------------------------------------------------ RANKING
@api.get("/ranking")
async def ranking(user: dict = Depends(get_current_user)):
    records = await db.attendance.find({}).sort("date", 1).to_list(3000)
    groups = await db.groups.find({"active": True}).to_list(500)
    surveys = await db.surveys.find({}).to_list(2000)
    out = []
    for g in groups:
        gid = str(g["_id"])
        recs = [r for r in records if r["group_id"] == gid]
        base = max(await db.members.count_documents({"group_id": gid, "active": True}), 1)
        rate = min(round(sum(len(r.get("present_member_ids", [])) + r.get("visitors_count", 0) for r in recs) / (len(recs) * base) * 100), 100) if recs else 0
        gsurv = [s for s in surveys if s.get("group_id") == gid]
        sat = round(sum(s["satisfaction"] for s in gsurv) / len(gsurv), 1) if gsurv else 0
        leader = None
        if g.get("leader_id") and ObjectId.is_valid(g["leader_id"]):
            lu = await db.users.find_one({"_id": ObjectId(g["leader_id"])})
            leader = lu["name"] if lu else None
        # score: 70% attendance + 30% satisfaction(0-100)
        score = round(rate * 0.7 + (sat / 5 * 100) * 0.3)
        out.append({
            "group_id": gid, "name": g["name"], "leader": leader or "—",
            "rate": rate, "satisfaction": sat, "members": base if recs else await db.members.count_documents({"group_id": gid, "active": True}),
            "score": score,
        })
    out.sort(key=lambda x: x["score"], reverse=True)
    return out


# ------------------------------------------------------------------ PRAYER REQUESTS
class PrayerInput(BaseModel):
    name: str = Field(..., min_length=1)
    group_id: Optional[str] = None
    request: str = Field(..., min_length=1)
    visibility: Literal["publico", "confidencial"] = "publico"


class PrayerStatusInput(BaseModel):
    status: Literal["novo", "orando", "respondido"]


@api.post("/prayers")
async def create_prayer(inp: PrayerInput):
    vis = inp.visibility if inp.visibility in ("publico", "confidencial") else "publico"
    doc = inp.model_dump()
    doc["visibility"] = vis
    doc.update({"status": "novo", "prayer_count": 0, "created_at": now_utc().isoformat()})
    res = await db.prayers.insert_one(doc)
    return serialize(await db.prayers.find_one({"_id": res.inserted_id}))


async def _enrich_prayer(p, group_names):
    p = serialize(p)
    p["group_name"] = group_names.get(p.get("group_id")) if p.get("group_id") else None
    return p


@api.get("/prayers/public")
async def list_public_prayers():
    prayers = await db.prayers.find({"visibility": "publico"}).sort("created_at", -1).to_list(200)
    group_names = {str(g["_id"]): g["name"] for g in await db.groups.find({}).to_list(500)}
    return [await _enrich_prayer(p, group_names) for p in prayers]


@api.post("/prayers/{prayer_id}/pray")
async def pray_for(prayer_id: str):
    if not ObjectId.is_valid(prayer_id):
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    r = await db.prayers.update_one({"_id": ObjectId(prayer_id)}, {"$inc": {"prayer_count": 1}})
    if r.matched_count == 0:
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    p = await db.prayers.find_one({"_id": ObjectId(prayer_id)})
    return {"prayer_count": p.get("prayer_count", 0)}


@api.get("/prayers")
async def list_prayers(status: Optional[str] = None, user: dict = Depends(require_role("coordenador", "lider"))):
    q = {}
    if status:
        q["status"] = status
    prayers = await db.prayers.find(q).sort("created_at", -1).to_list(500)
    group_names = {str(g["_id"]): g["name"] for g in await db.groups.find({}).to_list(500)}
    return [await _enrich_prayer(p, group_names) for p in prayers]


@api.patch("/prayers/{prayer_id}/status")
async def update_prayer_status(prayer_id: str, inp: PrayerStatusInput, user: dict = Depends(require_role("coordenador", "lider"))):
    if inp.status not in ("novo", "orando", "respondido"):
        raise HTTPException(status_code=400, detail="Status inválido")
    if not ObjectId.is_valid(prayer_id):
        raise HTTPException(status_code=404, detail="Pedido não encontrado")
    await db.prayers.update_one({"_id": ObjectId(prayer_id)}, {"$set": {"status": inp.status}})
    return {"ok": True}


# ------------------------------------------------------------------ REPORTS / CERTIFICATES / SURVEYS
def month_range(month: str):
    try:
        y, m = month.split("-")
        y, m = int(y), int(m)
        assert 1 <= m <= 12
    except Exception:
        raise HTTPException(status_code=400, detail="Mês inválido (use YYYY-MM)")
    start = f"{y:04d}-{m:02d}-01"
    if m == 12:
        end = f"{y+1:04d}-01-01"
    else:
        end = f"{y:04d}-{m+1:02d}-01"
    return start, end


def quarter_range(quarter: str):
    try:
        y, q = quarter.split("-Q")
        y, q = int(y), int(q)
        assert 1 <= q <= 4
    except Exception:
        raise HTTPException(status_code=400, detail="Trimestre inválido (use YYYY-Qn)")
    sm = (q - 1) * 3 + 1
    start = f"{y:04d}-{sm:02d}-01"
    em = sm + 3
    end = f"{y+1:04d}-01-01" if em > 12 else f"{y:04d}-{em:02d}-01"
    return start, end


async def compute_period_stats(start, end):
    groups = await db.groups.find({"active": True}).to_list(500)
    per_group = []
    total_present = 0
    total_meetings = 0
    total_visitors = 0
    total_offering = 0.0
    for g in groups:
        gid = str(g["_id"])
        recs = await db.attendance.find({"group_id": gid, "date": {"$gte": start, "$lt": end}}).to_list(500)
        member_count = await db.members.count_documents({"group_id": gid, "active": True})
        base = max(member_count, 1)
        meetings = len(recs)
        present = sum(len(r.get("present_member_ids", [])) + r.get("visitors_count", 0) for r in recs)
        visitors = sum(r.get("visitors_count", 0) for r in recs)
        offering = sum(r.get("offering", 0) for r in recs)
        rate = min(round(present / (meetings * base) * 100), 100) if meetings else 0
        leader = None
        if g.get("leader_id") and ObjectId.is_valid(g["leader_id"]):
            lu = await db.users.find_one({"_id": ObjectId(g["leader_id"])})
            leader = lu["name"] if lu else None
        per_group.append({
            "name": g["name"], "leader": leader or "—", "neighborhood": g.get("neighborhood", ""),
            "meetings": meetings, "members": member_count, "rate": rate,
            "visitors": visitors, "offering": round(offering, 2),
        })
        total_meetings += meetings
        total_visitors += visitors
        total_offering += offering
        if meetings:
            total_present += rate
    avg_rate = round(total_present / len([p for p in per_group if p["meetings"]])) if any(p["meetings"] for p in per_group) else 0
    per_group.sort(key=lambda x: x["rate"], reverse=True)
    return {
        "active_groups": len(groups),
        "total_members": await db.members.count_documents({"active": True}),
        "avg_rate": avg_rate,
        "total_meetings": total_meetings,
        "total_visitors": total_visitors,
        "total_offering": round(total_offering, 2),
        "per_group": per_group,
        "above_75": [p for p in per_group if p["rate"] >= 75],
    }


async def compute_member_rates(start, end):
    groups = await db.groups.find({"active": True}).to_list(500)
    out = []
    for g in groups:
        gid = str(g["_id"])
        recs = await db.attendance.find({"group_id": gid, "date": {"$gte": start, "$lt": end}}).to_list(500)
        meetings = len(recs)
        if meetings == 0:
            continue
        members = await db.members.find({"group_id": gid, "active": True}).to_list(500)
        for m in members:
            mid = str(m["_id"])
            present = sum(1 for r in recs if mid in r.get("present_member_ids", []))
            out.append({
                "member_id": mid, "name": m["name"], "group_name": g["name"],
                "present": present, "meetings": meetings, "rate": round(present / meetings * 100),
            })
    return out


MONTHS_PT = ["", "Janeiro", "Fevereiro", "Março", "Abril", "Maio", "Junho",
             "Julho", "Agosto", "Setembro", "Outubro", "Novembro", "Dezembro"]


@api.get("/reports/monthly/data")
async def report_data(month: str, user: dict = Depends(require_role("coordenador", "lider"))):
    start, end = month_range(month)
    return await compute_period_stats(start, end)


@api.get("/reports/monthly/pdf")
async def report_pdf(month: str, user: dict = Depends(require_role("coordenador", "lider"))):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.units import cm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle

    start, end = month_range(month)
    stats = await compute_period_stats(start, end)
    y, m = month.split("-")
    period = f"{MONTHS_PT[int(m)]} de {y}"

    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, topMargin=2 * cm, bottomMargin=2 * cm)
    styles = getSampleStyleSheet()
    orange = colors.HexColor("#EA580C")
    slate = colors.HexColor("#0F172A")
    title = ParagraphStyle("t", parent=styles["Title"], textColor=slate, fontSize=20)
    h2 = ParagraphStyle("h2", parent=styles["Heading2"], textColor=orange)
    small = ParagraphStyle("s", parent=styles["Normal"], textColor=colors.HexColor("#64748B"), fontSize=9)

    story = []
    story.append(Paragraph("APRISCO CHURCH — ZONA NORTE", h2))
    story.append(Paragraph("Relatório Pastoral dos Pequenos Grupos de Discipulado", title))
    story.append(Paragraph(f"Período: {period}", small))
    story.append(Spacer(1, 0.6 * cm))

    kpi = [
        ["PGDs Ativos", "Membros", "Frequência Média", "Encontros", "Visitantes", "Ofertas"],
        [str(stats["active_groups"]), str(stats["total_members"]), f"{stats['avg_rate']}%",
         str(stats["total_meetings"]), str(stats["total_visitors"]), f"R$ {stats['total_offering']:.2f}"],
    ]
    kt = Table(kpi, colWidths=[2.8 * cm] * 6)
    kt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), slate),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
        ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
        ("BACKGROUND", (0, 1), (-1, 1), colors.HexColor("#FFF7ED")),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
    ]))
    story.append(kt)
    story.append(Spacer(1, 0.7 * cm))

    story.append(Paragraph("Frequência por Grupo", h2))
    rows = [["Grupo", "Líder", "Bairro", "Encontros", "Membros", "Frequência"]]
    for p in stats["per_group"]:
        rows.append([p["name"], p["leader"], p["neighborhood"], str(p["meetings"]), str(p["members"]), f"{p['rate']}%"])
    if len(rows) == 1:
        rows.append(["Sem registros no período", "", "", "", "", ""])
    gt = Table(rows, colWidths=[3.8 * cm, 3.2 * cm, 3 * cm, 2 * cm, 2 * cm, 2.5 * cm])
    gt.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), orange),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
        ("ALIGN", (3, 0), (-1, -1), "CENTER"),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#E2E8F0")),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
        ("TOPPADDING", (0, 0), (-1, -1), 5), ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    story.append(gt)
    story.append(Spacer(1, 0.7 * cm))

    story.append(Paragraph("Destaques — Grupos com meta atingida (≥ 75%)", h2))
    if stats["above_75"]:
        story.append(Paragraph(", ".join(f"{p['name']} ({p['rate']}%)" for p in stats["above_75"]), styles["Normal"]))
    else:
        story.append(Paragraph("Nenhum grupo atingiu a meta neste período.", small))
    story.append(Spacer(1, 1 * cm))
    story.append(Paragraph("Relatório gerado automaticamente pela plataforma de Gestão PGD.", small))

    doc.build(story)
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=relatorio-{month}.pdf"})


def _draw_certificate(c, member_name, group_name, quarter):
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.lib import colors
    from reportlab.lib.units import cm

    W, H = landscape(A4)
    orange = colors.HexColor("#EA580C")
    gold = colors.HexColor("#F59E0B")
    q = quarter.replace("-Q", " · Trimestre ")

    c.setFillColor(colors.HexColor("#0B0F17"))
    c.rect(0, 0, W, H, fill=1, stroke=0)
    c.setStrokeColor(gold)
    c.setLineWidth(3)
    c.rect(1.2 * cm, 1.2 * cm, W - 2.4 * cm, H - 2.4 * cm, fill=0, stroke=1)
    c.setStrokeColor(orange)
    c.setLineWidth(1)
    c.rect(1.5 * cm, 1.5 * cm, W - 3 * cm, H - 3 * cm, fill=0, stroke=1)

    c.setFillColor(gold)
    c.setFont("Helvetica-Bold", 16)
    c.drawCentredString(W / 2, H - 3 * cm, "APRISCO CHURCH — ZONA NORTE")
    c.setFillColor(colors.white)
    c.setFont("Helvetica", 11)
    c.drawCentredString(W / 2, H - 3.8 * cm, "Pequenos Grupos de Discipulado")

    c.setFillColor(colors.white)
    c.setFont("Helvetica-Bold", 30)
    c.drawCentredString(W / 2, H - 6 * cm, "CERTIFICADO DE PARTICIPAÇÃO")

    c.setFont("Helvetica", 13)
    c.drawCentredString(W / 2, H - 7.6 * cm, "Concedido a")
    c.setFillColor(gold)
    c.setFont("Helvetica-Bold", 26)
    c.drawCentredString(W / 2, H - 9 * cm, member_name)

    c.setFillColor(colors.white)
    c.setFont("Helvetica", 12)
    c.drawCentredString(W / 2, H - 10.2 * cm, f"por sua assiduidade e dedicação no {group_name} durante o {q}.")

    c.setStrokeColor(colors.HexColor("#94A3B8"))
    c.setLineWidth(0.5)
    c.line(W / 2 - 4 * cm, 3 * cm, W / 2 + 4 * cm, 3 * cm)
    c.setFillColor(colors.HexColor("#94A3B8"))
    c.setFont("Helvetica-Oblique", 10)
    c.drawCentredString(W / 2, 2.5 * cm, "Coordenação de Pequenos Grupos de Discipulado")


@api.get("/certificates")
async def certificates_list(quarter: str, threshold: int = 75, user: dict = Depends(require_role("coordenador", "lider"))):
    start, end = quarter_range(quarter)
    rates = await compute_member_rates(start, end)
    eligible = sorted([r for r in rates if r["rate"] >= threshold], key=lambda x: x["rate"], reverse=True)
    return {"quarter": quarter, "threshold": threshold, "eligible": eligible, "total_evaluated": len(rates)}


@api.get("/certificates/pdf")
async def certificate_pdf(member_id: str, quarter: str, user: dict = Depends(require_role("coordenador", "lider"))):
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.pdfgen import canvas as pdfcanvas

    member = await db.members.find_one({"_id": ObjectId(member_id)}) if ObjectId.is_valid(member_id) else None
    if not member:
        raise HTTPException(status_code=404, detail="Membro não encontrado")
    group = await db.groups.find_one({"_id": ObjectId(member["group_id"])}) if member.get("group_id") and ObjectId.is_valid(member["group_id"]) else None

    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=landscape(A4))
    _draw_certificate(c, member["name"], group["name"] if group else "seu PGD", quarter)
    c.showPage()
    c.save()
    buf.seek(0)
    fname = member["name"].replace(" ", "_")
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=certificado-{fname}.pdf"})


@api.get("/certificates/pdf/all")
async def certificates_pdf_all(quarter: str, threshold: int = 75, user: dict = Depends(require_role("coordenador", "lider"))):
    from reportlab.lib.pagesizes import landscape, A4
    from reportlab.pdfgen import canvas as pdfcanvas

    start, end = quarter_range(quarter)
    rates = await compute_member_rates(start, end)
    eligible = sorted([r for r in rates if r["rate"] >= threshold], key=lambda x: x["rate"], reverse=True)
    if not eligible:
        raise HTTPException(status_code=404, detail="Nenhum membro elegível neste trimestre")

    buf = io.BytesIO()
    c = pdfcanvas.Canvas(buf, pagesize=landscape(A4))
    for m in eligible:
        _draw_certificate(c, m["name"], m["group_name"], quarter)
        c.showPage()
    c.save()
    buf.seek(0)
    return StreamingResponse(buf, media_type="application/pdf",
                             headers={"Content-Disposition": f"attachment; filename=certificados-{quarter}.pdf"})


class SurveyInput(BaseModel):
    respondent_type: str = "membro"
    name: Optional[str] = ""
    group_id: Optional[str] = None
    satisfaction: int = Field(5, ge=1, le=5)
    engagement: int = Field(5, ge=1, le=5)
    would_recommend: bool = True
    comments: str = ""
    quarter: str


@api.post("/surveys")
async def create_survey(inp: SurveyInput):
    doc = inp.model_dump()
    doc["created_at"] = now_utc().isoformat()
    await db.surveys.insert_one(doc)
    return {"ok": True}


@api.get("/surveys")
async def list_surveys(quarter: Optional[str] = None, user: dict = Depends(require_role("coordenador", "lider"))):
    q = {}
    if quarter:
        q["quarter"] = quarter
    items = await db.surveys.find(q).sort("created_at", -1).to_list(1000)
    items = [serialize(i) for i in items]
    if not items:
        agg = {"count": 0, "avg_satisfaction": 0, "avg_engagement": 0, "recommend_pct": 0}
    else:
        n = len(items)
        agg = {
            "count": n,
            "avg_satisfaction": round(sum(i["satisfaction"] for i in items) / n, 1),
            "avg_engagement": round(sum(i["engagement"] for i in items) / n, 1),
            "recommend_pct": round(sum(1 for i in items if i["would_recommend"]) / n * 100),
        }

    # per-group breakdown
    group_names = {str(g["_id"]): g["name"] for g in await db.groups.find({}).to_list(500)}
    buckets = {}
    for i in items:
        gid = i.get("group_id") or "none"
        buckets.setdefault(gid, []).append(i)
    by_group = []
    for gid, rows in buckets.items():
        m = len(rows)
        by_group.append({
            "group_id": None if gid == "none" else gid,
            "group_name": "Sem grupo informado" if gid == "none" else group_names.get(gid, "Grupo removido"),
            "count": m,
            "avg_satisfaction": round(sum(r["satisfaction"] for r in rows) / m, 1),
            "avg_engagement": round(sum(r["engagement"] for r in rows) / m, 1),
            "recommend_pct": round(sum(1 for r in rows if r["would_recommend"]) / m * 100),
        })
    by_group.sort(key=lambda x: x["avg_satisfaction"], reverse=True)
    return {"aggregate": agg, "by_group": by_group, "responses": items}


# ------------------------------------------------------------------ SEED
@api.get("/")
async def root():
    return {"message": "Aprisco PGD API"}


async def seed():
    admin_email = os.environ["ADMIN_EMAIL"].lower()
    admin_password = os.environ["ADMIN_PASSWORD"]
    existing = await db.users.find_one({"email": admin_email})
    if existing is None:
        await db.users.insert_one({
            "name": "Renato (Coordenador Geral)", "email": admin_email,
            "password_hash": hash_password(admin_password), "role": "coordenador",
            "phone": "(11) 99999-0000", "created_at": now_utc().isoformat(),
        })
    elif not verify_password(admin_password, existing["password_hash"]):
        await db.users.update_one({"email": admin_email}, {"$set": {"password_hash": hash_password(admin_password)}})

    if await db.groups.count_documents({}) > 0:
        return

    # leaders
    leaders_data = [
        ("Ana Beatriz", "ana.lider@apriscozn.com"),
        ("Marcos Vinícius", "marcos.lider@apriscozn.com"),
        ("Juliana Prado", "juliana.lider@apriscozn.com"),
        ("Pr. Daniel Souza", "daniel.lider@apriscozn.com"),
        ("Fernanda Lima", "fernanda.lider@apriscozn.com"),
        ("Rogério Alves", "rogerio.lider@apriscozn.com"),
    ]
    leader_ids = []
    for name, email in leaders_data:
        r = await db.users.insert_one({
            "name": name, "email": email, "password_hash": hash_password("Lider@2026"),
            "role": "lider", "phone": "(11) 98888-1234", "created_at": now_utc().isoformat(),
        })
        leader_ids.append(str(r.inserted_id))

    groups_data = [
        ("PGD Restauração", "Santana", "Terça", "20:00", "Casais", 12),
        ("PGD Graça e Vida", "Tucuruvi", "Quarta", "19:30", "Misto", 10),
        ("PGD Jovem Conexão", "Vila Maria", "Quinta", "20:00", "Jovens", 12),
        ("PGD Águas Lindas", "Casa Verde", "Terça", "19:30", "Mulheres", 8),
        ("PGD Shekinah", "Mandaqui", "Sexta", "20:00", "Homens", 10),
        ("PGD Nova Aliança", "Jaçanã", "Quarta", "20:00", "Misto", 12),
    ]
    group_ids = []
    for i, (name, bairro, dia, hora, cat, cap) in enumerate(groups_data):
        r = await db.groups.insert_one({
            "name": name, "leader_id": leader_ids[i], "coleader_id": None,
            "day_of_week": dia, "time": hora, "neighborhood": bairro,
            "address": f"Rua Exemplo, {100 + i * 15} - {bairro}", "category": cat,
            "capacity": cap, "description": f"Grupo de discipulado no bairro {bairro}.",
            "active": True, "created_at": now_utc().isoformat(),
        })
        group_ids.append(str(r.inserted_id))

    # members per group
    first_names = ["João", "Maria", "Pedro", "Lucas", "Camila", "Rafael", "Bruna", "Tiago",
                   "Larissa", "Gabriel", "Patrícia", "Rodrigo", "Sofia", "André", "Carla", "Vitor"]
    import random
    member_ids_by_group = {}
    for gi, gid in enumerate(group_ids):
        count = random.randint(6, 11)
        ids = []
        for j in range(count):
            r = await db.members.insert_one({
                "name": f"{first_names[(gi * 3 + j) % len(first_names)]} {chr(65 + j)}.",
                "phone": "(11) 97777-0000", "email": "", "group_id": gid,
                "is_visitor": False, "active": True, "created_at": now_utc().isoformat(),
            })
            ids.append(str(r.inserted_id))
        member_ids_by_group[gid] = ids

    # attendance for last 6 weeks
    for wk in range(6, 0, -1):
        date = (now_utc() - timedelta(weeks=wk)).strftime("%Y-%m-%d")
        for gid in group_ids:
            ids = member_ids_by_group[gid]
            present = random.sample(ids, k=max(1, int(len(ids) * random.uniform(0.6, 0.95))))
            await db.attendance.insert_one({
                "group_id": gid, "date": date, "present_member_ids": present,
                "visitors_count": random.randint(0, 3),
                "word_summary": "Estudo sobre relacionamentos e comunhão.",
                "prayer_requests": "Pedidos por saúde e famílias.",
                "offering": round(random.uniform(20, 120), 2),
                "created_by": "seed", "created_at": now_utc().isoformat(),
            })

    # events / timeline
    events = [
        ("Capacitação de Líderes", "Treinamento inicial sobre metodologia e materiais.", -21, "capacitacao", "Fase 1: Preparação"),
        ("Lançamento do PGD na Congregação", "Apresentação oficial e abertura de inscrições.", -14, "lancamento", "Fase 2: Lançamento"),
        ("Reunião Quinzenal de Coordenação", "Alinhamento e compartilhamento de experiências.", -7, "reuniao", "Fase 3: Operação"),
        ("Reunião Quinzenal de Coordenação", "Alinhamento e planejamento das próximas semanas.", 7, "reuniao", "Fase 3: Operação"),
        ("Reunião Mensal com Pastor Sênior", "Relatório de andamento e direcionamentos estratégicos.", 12, "reuniao", "Fase 3: Operação"),
        ("Celebração Trimestral dos PGDs", "Momento de celebração e reconhecimento dos grupos.", 30, "celebracao", "Fase 3: Operação"),
    ]
    for title, desc, delta, tp, phase in events:
        await db.events.insert_one({
            "title": title, "description": desc,
            "date": (now_utc() + timedelta(days=delta)).strftime("%Y-%m-%d"),
            "time": "19:30", "type": tp, "phase": phase, "created_at": now_utc().isoformat(),
        })


async def seed_prayers():
    if await db.prayers.count_documents({}) > 0:
        return
    gids = [str(g["_id"]) for g in await db.groups.find({"active": True}).to_list(10)]
    if len(gids) < 4:
        return
    prayers = [
        ("Marta Ribeiro", gids[0], "Peço oração pela saúde da minha mãe, que está internada.", "publico", "orando", 12),
        ("Carlos Eduardo", gids[2], "Estou desempregado há 3 meses. Oração por uma porta de emprego.", "publico", "novo", 7),
        ("Fernanda Rocha", gids[3], "Restauração do meu casamento e paz na família.", "confidencial", "orando", 0),
        ("Débora Santos", gids[1], "Gratidão! Fui aprovada na faculdade. Deus é fiel!", "publico", "respondido", 21),
        ("Paulo Henrique", None, "Oração pela minha caminhada com Deus e por sabedoria nas decisões.", "publico", "novo", 3),
    ]
    for name, gid, req, vis, status, cnt in prayers:
        await db.prayers.insert_one({
            "name": name, "group_id": gid, "request": req, "visibility": vis,
            "status": status, "prayer_count": cnt, "created_at": now_utc().isoformat(),
        })


@app.on_event("startup")
async def on_startup():
    await db.users.create_index("email", unique=True)
    try:
        init_storage()
        logger.info("Object storage initialized")
    except Exception as e:
        logger.error(f"Storage init failed: {e}")
    await seed()
    await seed_prayers()
    # write test credentials
    try:
        creds = f"""# Test Credentials

## Coordenador (Admin)
- Email: {os.environ['ADMIN_EMAIL']}
- Senha: {os.environ['ADMIN_PASSWORD']}
- Role: coordenador

## Líder (exemplo)
- Email: ana.lider@apriscozn.com
- Senha: Lider@2026
- Role: lider

## Auth endpoints
- POST /api/auth/register
- POST /api/auth/login
- GET  /api/auth/me
- POST /api/auth/logout
"""
        Path("/app/memory/test_credentials.md").write_text(creds)
    except Exception as e:
        logger.warning(f"could not write creds: {e}")


app.include_router(api)
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("shutdown")
async def shutdown():
    client.close()
