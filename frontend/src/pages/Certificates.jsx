import { useEffect, useState, useCallback } from "react";
import api, { downloadPdf } from "@/lib/apiClient";
import { currentQuarter, quarterOptions, quarterLabel } from "@/lib/periods";
import { Card } from "@/components/ui/card";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Select, SelectContent, SelectItem, SelectTrigger, SelectValue,
} from "@/components/ui/select";
import { Award, Download, Medal } from "lucide-react";
import { toast } from "sonner";

export default function Certificates() {
  const [quarter, setQuarter] = useState(currentQuarter());
  const [data, setData] = useState(null);

  const load = useCallback(() => {
    api.get("/certificates", { params: { quarter, threshold: 75 } }).then((r) => setData(r.data)).catch(() => {});
  }, [quarter]);

  useEffect(() => { load(); }, [load]);

  const gen = async (m) => {
    try {
      await downloadPdf("/certificates/pdf", { member_id: m.member_id, quarter }, `certificado-${m.name.replace(/\s/g, "_")}.pdf`);
      toast.success(`Certificado de ${m.name} gerado!`);
    } catch {
      toast.error("Erro ao gerar certificado");
    }
  };

  return (
    <div className="space-y-8 animate-fade-up" data-testid="certificates-page">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-bold tracking-tight">Certificados de Participação</h1>
          <p className="text-muted-foreground mt-1">Membros assíduos (frequência ≥ 75%) elegíveis no trimestre.</p>
        </div>
        <div>
          <Label className="text-xs">Trimestre</Label>
          <Select value={quarter} onValueChange={setQuarter}>
            <SelectTrigger className="mt-1.5 w-48" data-testid="certificate-quarter-select"><SelectValue /></SelectTrigger>
            <SelectContent>
              {quarterOptions().map((q) => <SelectItem key={q} value={q}>{quarterLabel(q)}</SelectItem>)}
            </SelectContent>
          </Select>
        </div>
      </div>

      {data && (
        <Card className="p-6">
          <div className="flex items-center justify-between mb-5">
            <h3 className="font-display text-lg font-semibold flex items-center gap-2"><Medal className="h-5 w-5 text-accent" /> Elegíveis</h3>
            <Badge variant="secondary">{data.eligible.length} de {data.total_evaluated} membros</Badge>
          </div>
          {data.eligible.length === 0 ? (
            <p className="text-muted-foreground text-sm py-6 text-center">Nenhum membro atingiu o critério de assiduidade neste trimestre.</p>
          ) : (
            <div className="grid sm:grid-cols-2 lg:grid-cols-3 gap-4" data-testid="certificate-eligible-list">
              {data.eligible.map((m) => (
                <div key={m.member_id} className="rounded-xl border border-border p-4 flex flex-col gap-3" data-testid="certificate-member-card">
                  <div className="flex items-start justify-between">
                    <div>
                      <div className="font-semibold">{m.name}</div>
                      <div className="text-xs text-muted-foreground">{m.group_name}</div>
                    </div>
                    <Award className="h-5 w-5 text-accent" />
                  </div>
                  <div className="flex items-center gap-2 text-sm text-muted-foreground">
                    <Badge className="bg-[hsl(var(--emerald))]/15 text-[hsl(var(--emerald))] border-none">{m.rate}%</Badge>
                    {m.present}/{m.meetings} encontros
                  </div>
                  <Button size="sm" variant="outline" className="gap-2" onClick={() => gen(m)} data-testid={`generate-certificate-${m.member_id}`}>
                    <Download className="h-4 w-4" /> Gerar certificado
                  </Button>
                </div>
              ))}
            </div>
          )}
        </Card>
      )}
    </div>
  );
}
