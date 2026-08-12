import { useEffect, useState, useCallback } from "react";
import api, { downloadPdf } from "@/lib/apiClient";
import { currentMonth } from "@/lib/periods";
import { Card } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Button } from "@/components/ui/button";
import { Badge } from "@/components/ui/badge";
import {
  Table, TableBody, TableCell, TableHead, TableHeader, TableRow,
} from "@/components/ui/table";
import { FileDown, FileText, Boxes, Users, TrendingUp, CalendarCheck, UserPlus, DollarSign } from "lucide-react";
import { toast } from "sonner";

function Stat({ icon: Icon, label, value }) {
  return (
    <Card className="p-5">
      <div className="flex items-center gap-3">
        <span className="h-10 w-10 rounded-lg bg-primary/10 text-primary flex items-center justify-center">
          <Icon className="h-5 w-5" />
        </span>
        <div>
          <div className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">{label}</div>
          <div className="font-display text-2xl font-bold">{value}</div>
        </div>
      </div>
    </Card>
  );
}

export default function Reports() {
  const [month, setMonth] = useState(currentMonth());
  const [data, setData] = useState(null);
  const [downloading, setDownloading] = useState(false);

  const load = useCallback(() => {
    api.get("/reports/monthly/data", { params: { month } }).then((r) => setData(r.data)).catch(() => {});
  }, [month]);

  useEffect(() => { load(); }, [load]);

  const download = async () => {
    setDownloading(true);
    try {
      await downloadPdf("/reports/monthly/pdf", { month }, `relatorio-pgd-${month}.pdf`);
      toast.success("Relatório gerado!");
    } catch {
      toast.error("Erro ao gerar PDF");
    }
    setDownloading(false);
  };

  return (
    <div className="space-y-8 animate-fade-up" data-testid="reports-page">
      <div className="flex items-end justify-between gap-4 flex-wrap">
        <div>
          <h1 className="font-display text-3xl sm:text-4xl font-bold tracking-tight">Relatório Pastoral</h1>
          <p className="text-muted-foreground mt-1">Relatório mensal de frequência e destaques para o Pastor Sênior.</p>
        </div>
        <div className="flex items-end gap-3">
          <div>
            <Label className="text-xs">Mês de referência</Label>
            <Input type="month" value={month} onChange={(e) => setMonth(e.target.value)} className="mt-1.5 w-44" data-testid="report-month-input" />
          </div>
          <Button onClick={download} disabled={downloading} className="gap-2" data-testid="download-report-button">
            <FileDown className="h-4 w-4" /> {downloading ? "Gerando…" : "Baixar PDF"}
          </Button>
        </div>
      </div>

      {data && (
        <>
          <div className="grid grid-cols-2 lg:grid-cols-3 gap-4">
            <Stat icon={Boxes} label="PGDs Ativos" value={data.active_groups} />
            <Stat icon={Users} label="Membros" value={data.total_members} />
            <Stat icon={TrendingUp} label="Frequência Média" value={`${data.avg_rate}%`} />
            <Stat icon={CalendarCheck} label="Encontros" value={data.total_meetings} />
            <Stat icon={UserPlus} label="Visitantes" value={data.total_visitors} />
            <Stat icon={DollarSign} label="Ofertas" value={`R$ ${data.total_offering.toFixed(2)}`} />
          </div>

          <Card className="p-6">
            <h3 className="font-display text-lg font-semibold mb-4 flex items-center gap-2"><FileText className="h-5 w-5 text-primary" /> Frequência por Grupo</h3>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>Grupo</TableHead>
                  <TableHead>Líder</TableHead>
                  <TableHead>Bairro</TableHead>
                  <TableHead className="text-center">Encontros</TableHead>
                  <TableHead className="text-center">Membros</TableHead>
                  <TableHead className="text-center">Frequência</TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.per_group.map((p) => (
                  <TableRow key={p.name}>
                    <TableCell className="font-medium">{p.name}</TableCell>
                    <TableCell className="text-muted-foreground">{p.leader}</TableCell>
                    <TableCell className="text-muted-foreground">{p.neighborhood || "—"}</TableCell>
                    <TableCell className="text-center">{p.meetings}</TableCell>
                    <TableCell className="text-center">{p.members}</TableCell>
                    <TableCell className="text-center">
                      <Badge className={p.rate >= 75 ? "bg-[hsl(var(--emerald))]/15 text-[hsl(var(--emerald))] border-none" : "bg-primary/15 text-primary border-none"}>{p.rate}%</Badge>
                    </TableCell>
                  </TableRow>
                ))}
                {data.per_group.every((p) => p.meetings === 0) && (
                  <TableRow><TableCell colSpan={6} className="text-center text-muted-foreground py-6">Nenhum encontro registrado neste mês.</TableCell></TableRow>
                )}
              </TableBody>
            </Table>
          </Card>
        </>
      )}
    </div>
  );
}
