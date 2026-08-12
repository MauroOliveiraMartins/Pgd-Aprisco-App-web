import { useEffect, useState, useCallback } from "react";
import api from "@/lib/apiClient";
import { photoUrl } from "@/lib/apiClient";
import { useAuth } from "@/context/AuthContext";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { Badge } from "@/components/ui/badge";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import {
  Dialog, DialogContent, DialogHeader, DialogTitle, DialogFooter, DialogTrigger,
} from "@/components/ui/dialog";
import {
  AlertDialog, AlertDialogAction, AlertDialogCancel, AlertDialogContent,
  AlertDialogDescription, AlertDialogFooter, AlertDialogHeader, AlertDialogTitle, AlertDialogTrigger,
} from "@/components/ui/alert-dialog";
import { Plus, Pencil, Trash2, Users, MapPin, Clock, CalendarDays, UserPlus, X, Camera } from "lucide-react";
import { toast } from "sonner";

function PhotoUpload({ group, onDone, overlay }) {
  const [busy, setBusy] = useState(false);
  const upload = async (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy(true);
    const fd = new FormData();
    fd.append("file", file);
    try {
      await api.post(`/groups/${group.id}/photo`, fd, { headers: { "Content-Type": "multipart/form-data" } });
      toast.success("Foto atualizada!");
      onDone();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Erro ao enviar foto");
    }
    setBusy(false);
    e.target.value = "";
  };
  return (
    <label
      className={overlay
        ? "absolute bottom-2 right-2 h-9 w-9 rounded-full bg-black/60 backdrop-blur text-white flex items-center justify-center cursor-pointer hover:bg-black/80 transition-colors"
        : "flex items-center gap-2 text-sm text-primary cursor-pointer hover:underline"}
      data-testid={`group-photo-upload-${group.id}`}
    >
      <Camera className="h-4 w-4" />
      {!overlay && <span>{busy ? "Enviando…" : "Adicionar foto"}</span>}
      <input type="file" accept="image/*" className="hidden" onChange={upload} disabled={busy} />
    </label>
  );
}

const DAYS = ["Domingo", "Segunda", "Terça", "Quarta", "Quinta", "Sexta", "Sábado"];
const CATS = ["Misto", "Casais", "Jovens", "Homens", "Mulheres", "Adolescentes"];

const emptyGroup = {
  name: "", leader_id: "", coleader_id: "", day_of_week: "Terça", time: "19:30",
  neighborhood: "", address: "", category: "Misto", capacity: 12, description: "", active: true,
};

function GroupForm({ leaders, initial, onSaved }) {
  const [open, setOpen] = useState(false);
  const [form, setForm] = useState(initial || emptyGroup);
  const isEdit = !!initial;
  const set = (k, v) => setForm((f) => ({ ...f, [k]: v }));

  const save = async (e) => {
    e.preventDefault();
    const payload = {
      ...form,
      capacity: Number(form.capacity) || 12,
      leader_id: form.leader_id || null,
      coleader_id: form.coleader_id || null,
    };
    try {
      if (isEdit) await api.put(`/groups/${initial.id}`, payload);
      else await api.post("/groups", payload);
      toast.success(isEdit ? "Grupo atualizado" : "Grupo criado");
      setOpen(false);
      if (!isEdit) setForm(emptyGroup);
      onSaved();
    } catch (err) {
      toast.error(err.response?.data?.detail || "Erro ao salvar");
    }
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        {isEdit ? (
          <Button variant="ghost" size="icon" data-testid={`edit-group-${initial.id}`}><Pencil className="h-4 w-4" /></Button>
        ) : (
          <Button className="gap-2" data-testid="add-group-button"><Plus className="h-4 w-4" /> Novo Grupo</Button>
        )}
      </DialogTrigger>
      <DialogContent className="max-h-[90vh] overflow-y-auto">
        <DialogHeader><DialogTitle>{isEdit ? "Editar Grupo" : "Novo Pequeno Grupo"}</DialogTitle></DialogHeader>
        <form onSubmit={save} className="space-y-4">
          <div>
            <Label>Nome do grupo</Label>
            <Input value={form.name} onChange={(e) => set("name", e.target.value)} required className="mt-1.5" data-testid="group-name-input" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Líder</Label>
              <Select value={form.leader_id || ""} onValueChange={(v) => set("leader_id", v)}>
                <SelectTrigger className="mt-1.5" data-testid="group-leader-assign-select"><SelectValue placeholder="Selecionar" /></SelectTrigger>
                <SelectContent>
                  {leaders.map((l) => <SelectItem key={l.id} value={l.id}>{l.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
            <div>
              <Label>Co-líder</Label>
              <Select value={form.coleader_id || ""} onValueChange={(v) => set("coleader_id", v)}>
                <SelectTrigger className="mt-1.5"><SelectValue placeholder="Opcional" /></SelectTrigger>
                <SelectContent>
                  {leaders.map((l) => <SelectItem key={l.id} value={l.id}>{l.name}</SelectItem>)}
                </SelectContent>
              </Select>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Dia</Label>
              <Select value={form.day_of_week} onValueChange={(v) => set("day_of_week", v)}>
                <SelectTrigger className="mt-1.5"><SelectValue /></SelectTrigger>
                <SelectContent>{DAYS.map((d) => <SelectItem key={d} value={d}>{d}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div>
              <Label>Horário</Label>
              <Input value={form.time} onChange={(e) => set("time", e.target.value)} className="mt-1.5" placeholder="19:30" />
            </div>
          </div>
          <div className="grid grid-cols-2 gap-4">
            <div>
              <Label>Categoria</Label>
              <Select value={form.category} onValueChange={(v) => set("category", v)}>
                <SelectTrigger className="mt-1.5"><SelectValue /></SelectTrigger>
                <SelectContent>{CATS.map((c) => <SelectItem key={c} value={c}>{c}</SelectItem>)}</SelectContent>
              </Select>
            </div>
            <div>
              <Label>Capacidade</Label>
              <Input type="number" value={form.capacity} onChange={(e) => set("capacity", e.target.value)} className="mt-1.5" min={1} max={30} />
            </div>
          </div>
          <div>
            <Label>Bairro</Label>
            <Input value={form.neighborhood} onChange={(e) => set("neighborhood", e.target.value)} className="mt-1.5" />
          </div>
          <div>
            <Label>Endereço</Label>
            <Input value={form.address} onChange={(e) => set("address", e.target.value)} className="mt-1.5" />
          </div>
          <div>
            <Label>Descrição</Label>
            <Textarea value={form.description} onChange={(e) => set("description", e.target.value)} className="mt-1.5" />
          </div>
          <DialogFooter>
            <Button type="submit" data-testid="save-group-button">{isEdit ? "Salvar" : "Criar grupo"}</Button>
          </DialogFooter>
        </form>
      </DialogContent>
    </Dialog>
  );
}

function MembersDialog({ group, onChanged }) {
  const [open, setOpen] = useState(false);
  const [members, setMembers] = useState([]);
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");

  const load = useCallback(() => {
    api.get("/members", { params: { group_id: group.id } }).then((r) => setMembers(r.data));
  }, [group.id]);

  useEffect(() => { if (open) load(); }, [open, load]);

  const add = async (e) => {
    e.preventDefault();
    if (!name.trim()) return;
    await api.post("/members", { name, phone, group_id: group.id, is_visitor: false });
    setName(""); setPhone("");
    load(); onChanged();
  };
  const remove = async (id) => {
    await api.delete(`/members/${id}`);
    load(); onChanged();
  };

  return (
    <Dialog open={open} onOpenChange={setOpen}>
      <DialogTrigger asChild>
        <Button variant="outline" size="sm" className="gap-1.5" data-testid={`manage-members-${group.id}`}>
          <UserPlus className="h-4 w-4" /> Membros
        </Button>
      </DialogTrigger>
      <DialogContent className="max-h-[85vh] overflow-y-auto">
        <DialogHeader><DialogTitle>Membros · {group.name}</DialogTitle></DialogHeader>
        <form onSubmit={add} className="flex gap-2">
          <Input placeholder="Nome" value={name} onChange={(e) => setName(e.target.value)} data-testid="member-name-input" />
          <Input placeholder="Telefone" value={phone} onChange={(e) => setPhone(e.target.value)} className="w-40" />
          <Button type="submit" size="icon" data-testid="add-member-button"><Plus className="h-4 w-4" /></Button>
        </form>
        <div className="space-y-2 mt-2">
          {members.map((m) => (
            <div key={m.id} className="flex items-center justify-between rounded-lg border border-border px-3 py-2">
              <div>
                <span className="font-medium text-sm">{m.name}</span>
                {m.phone && <span className="text-xs text-muted-foreground ml-2">{m.phone}</span>}
              </div>
              <Button variant="ghost" size="icon" onClick={() => remove(m.id)}><X className="h-4 w-4" /></Button>
            </div>
          ))}
          {members.length === 0 && <p className="text-sm text-muted-foreground py-4 text-center">Nenhum membro ainda.</p>}
        </div>
      </DialogContent>
    </Dialog>
  );
}

export default function Groups() {
  const { user } = useAuth();
  const [groups, setGroups] = useState([]);
  const [leaders, setLeaders] = useState([]);
  const isCoord = user?.role === "coordenador";

  const load = useCallback(() => {
    api.get("/groups").then((r) => setGroups(r.data));
  }, []);

  useEffect(() => {
    load();
    api.get("/users", { params: { role: "lider" } }).then((r) => setLeaders(r.data)).catch(() => {});
  }, [load]);

  const del = async (id) => {
    await api.delete(`/groups/${id}`);
    toast.success("Grupo removido");
    load();
  };

  return (
    <div className="space-y-8 animate-fade-up" data-testid="groups-page">
      <div className="flex items-center justify-between gap-4 flex-wrap">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-bold tracking-tight">Grupos & Líderes</h1>
          <p className="text-muted-foreground mt-1">Gestão dos Pequenos Grupos de Discipulado.</p>
        </div>
        {isCoord && <GroupForm leaders={leaders} onSaved={load} />}
      </div>

      <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6" data-testid="groups-list-table">
        {groups.map((g) => (
          <Card key={g.id} className="overflow-hidden flex flex-col" data-testid="group-card-item">
            {g.photo_path ? (
              <div className="relative h-36 w-full">
                <img src={photoUrl(g.photo_path)} alt={g.name} className="h-36 w-full object-cover" />
                <PhotoUpload group={g} onDone={load} overlay />
              </div>
            ) : (
              <div className="h-24 w-full bg-gradient-to-br from-primary/15 to-accent/10 flex items-center justify-center">
                <PhotoUpload group={g} onDone={load} />
              </div>
            )}
            <div className="p-6 flex flex-col flex-1">
            <div className="flex items-start justify-between gap-2">
              <h3 className="font-display text-lg font-semibold">{g.name}</h3>
              <Badge variant={g.active ? "default" : "secondary"}>{g.active ? "Ativo" : "Inativo"}</Badge>
            </div>
            <Badge variant="secondary" className="w-fit mt-2">{g.category}</Badge>
            <div className="mt-4 space-y-2 text-sm text-muted-foreground flex-1">
              <div className="flex items-center gap-2"><Users className="h-4 w-4 text-primary" /> {g.leader_name || "Sem líder"}</div>
              <div className="flex items-center gap-2"><MapPin className="h-4 w-4 text-primary" /> {g.neighborhood || "—"}</div>
              <div className="flex items-center gap-2"><CalendarDays className="h-4 w-4 text-primary" /> {g.day_of_week}</div>
              <div className="flex items-center gap-2"><Clock className="h-4 w-4 text-primary" /> {g.time}</div>
              <div className="flex items-center gap-2">
                <span className="font-medium text-foreground">{g.member_count}</span>/{g.capacity} membros
              </div>
            </div>
            <div className="mt-5 flex items-center gap-2">
              <MembersDialog group={g} onChanged={load} />
              {isCoord && (
                <>
                  <GroupForm leaders={leaders} initial={g} onSaved={load} />
                  <AlertDialog>
                    <AlertDialogTrigger asChild>
                      <Button variant="ghost" size="icon" data-testid={`delete-group-${g.id}`}><Trash2 className="h-4 w-4 text-destructive" /></Button>
                    </AlertDialogTrigger>
                    <AlertDialogContent>
                      <AlertDialogHeader>
                        <AlertDialogTitle>Remover {g.name}?</AlertDialogTitle>
                        <AlertDialogDescription>Isso removerá o grupo, seus membros e registros de frequência.</AlertDialogDescription>
                      </AlertDialogHeader>
                      <AlertDialogFooter>
                        <AlertDialogCancel>Cancelar</AlertDialogCancel>
                        <AlertDialogAction onClick={() => del(g.id)} data-testid="confirm-delete-group">Remover</AlertDialogAction>
                      </AlertDialogFooter>
                    </AlertDialogContent>
                  </AlertDialog>
                </>
              )}
            </div>
            </div>
          </Card>
        ))}
      </div>
      {groups.length === 0 && <p className="text-muted-foreground">Nenhum grupo cadastrado.</p>}
    </div>
  );
}
