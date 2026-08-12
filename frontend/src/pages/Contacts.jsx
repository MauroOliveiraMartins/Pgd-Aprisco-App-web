import { useEffect, useState } from "react";
import api from "@/lib/apiClient";
import { Card } from "@/components/ui/card";
import { Badge } from "@/components/ui/badge";
import { Inbox, Phone, MessageSquare } from "lucide-react";

export default function Contacts() {
  const [contacts, setContacts] = useState([]);
  const [groups, setGroups] = useState({});

  useEffect(() => {
    api.get("/contacts").then((r) => setContacts(r.data)).catch(() => {});
    api.get("/groups").then((r) => {
      setGroups(Object.fromEntries(r.data.map((g) => [g.id, g.name])));
    }).catch(() => {});
  }, []);

  return (
    <div className="space-y-8 animate-fade-up" data-testid="contacts-page">
      <div>
        <h1 className="font-display text-3xl sm:text-4xl font-bold tracking-tight">Contatos & Interessados</h1>
        <p className="text-muted-foreground mt-1">Pessoas que solicitaram participar de um PGD pelo balcão de informações.</p>
      </div>

      {contacts.length === 0 ? (
        <Card className="p-12 text-center text-muted-foreground">
          <Inbox className="h-10 w-10 mx-auto mb-3 opacity-50" />
          Nenhuma solicitação de contato ainda.
        </Card>
      ) : (
        <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-6">
          {contacts.map((c) => (
            <Card key={c.id} className="p-6" data-testid="contact-card">
              <div className="flex items-center justify-between">
                <h3 className="font-display font-semibold text-lg">{c.name}</h3>
                <Badge variant="secondary">{groups[c.group_id] || "Grupo"}</Badge>
              </div>
              <div className="mt-3 space-y-2 text-sm text-muted-foreground">
                <div className="flex items-center gap-2"><Phone className="h-4 w-4 text-primary" /> {c.phone}</div>
                {c.message && <div className="flex items-start gap-2"><MessageSquare className="h-4 w-4 text-primary mt-0.5" /> {c.message}</div>}
              </div>
              <div className="text-xs text-muted-foreground mt-3">
                {new Date(c.created_at).toLocaleString("pt-BR")}
              </div>
            </Card>
          ))}
        </div>
      )}
    </div>
  );
}
