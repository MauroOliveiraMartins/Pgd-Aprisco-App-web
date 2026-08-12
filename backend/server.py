from dotenv import load_dotenv
from pathlib import Path
import os

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

from fastapi import FastAPI, APIRouter, HTTPException, Request, Response, Depends
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
from pydantic import BaseModel, Field, EmailStr, BeforeValidator, ConfigDict
from typing import List, Optional, Annotated
from datetime import datetime, timezone, timedelta
from bson import ObjectId
import bcrypt
import jwt
import logging

# ------------------------------------------------------------------ DB / APP
mongo_url = os.environ['MONGO_URL']
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ['DB_NAME']]

app = FastAPI(title="Aprisco Church PGD")
api = APIRouter(prefix="/api")

JWT_ALGORITHM = "HS256"

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("aprisco")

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
    above_75 = [g for g in group_rates if g["rate"] >= 75]

    total_visitors = sum(r.get("visitors_count", 0) for r in records)

    return {
        "active_groups": active_groups,
        "total_members": total_members,
        "leaders": leaders,
        "avg_attendance_rate": avg_rate,
        "trend": trend,
        "group_rates": group_rates[:8],
        "above_75": above_75,
        "total_visitors": total_visitors,
    }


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


@app.on_event("startup")
async def on_startup():
    await db.users.create_index("email", unique=True)
    await seed()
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
