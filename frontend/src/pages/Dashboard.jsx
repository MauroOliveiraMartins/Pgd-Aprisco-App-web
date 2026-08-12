import { useEffect, useState } from "react";
import api from "@/lib/apiClient";
import { useAuth } from "@/context/AuthContext";
import { Card } from "@/components/ui/card";
import { Progress } from "@/components/ui/progress";
import { Badge } from "@/components/ui/badge";
import {
  AreaChart, Area, XAxis, YAxis, Tooltip, ResponsiveContainer, BarChart, Bar, Cell,
} from "recharts";
import { Users, Boxes, TrendingUp, UserCheck, Target } from "lucide-react";

const fmtDate = (s) => {
  try {
    const d = new Date(s + "T00:00:00");
    return d.toLocaleDateString("pt-BR", { day: "2-digit", month: "short" });
  } catch { return s; }
};

function Kpi({ icon: Icon, label, value, suffix, testid, tone = "primary" }) {
  const tones = {
    primary: "text-primary bg-primary/10",
    gold: "text-accent bg-accent/10",
    emerald: "text-[hsl(var(--emerald))] bg-[hsl(var(--emerald))]/10",
    sky: "text-[hsl(var(--sky))] bg-[hsl(var(--sky))]/10",
  };
  return (
    <Card className="p-6" data-testid={testid}>
      <div className="flex items-center justify-between">
        <span className="text-xs font-semibold uppercase tracking-widest text-muted-foreground">{label}</span>
        <span className={`h-9 w-9 rounded-lg flex items-center justify-center ${tones[tone]}`}>
          <Icon className="h-5 w-5" />
        </span>
      </div>
      <div className="mt-4 font-display text-4xl font-bold">
        {value}
        {suffix && <span className="text-xl text-muted-foreground ml-1">{suffix}</span>}
      </div>
    </Card>
  );
}

const ChartTooltip = ({ active, payload, label }) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="rounded-lg border border-border bg-popover px-3 py-2 text-sm shadow-lg">
      <div className="font-medium">{fmtDate(label)}</div>
      <div className="text-primary">{payload[0].value}% presença</div>
    </div>
  );
};

export default function Dashboard() {
  const { user } = useAuth();
  const [data, setData] = useState(null);

  useEffect(() => {
    api.get("/dashboard").then((r) => setData(r.data)).catch(() => {});
  }, []);

  if (!data) return <div className="text-muted-foreground">Carregando indicadores…</div>;

  const trend = data.trend.map((t) => ({ ...t, label: t.date }));
  const goalMet = data.avg_attendance_rate >= 75;

  return (
    <div className="space-y-8 animate-fade-up" data-testid="dashboard-page">
      <div>
        <h1 className="font-display text-3xl sm:text-4xl font-bold tracking-tight">Painel de Indicadores</h1>
        <p className="text-muted-foreground mt-1">Olá, {user?.name?.split(" ")[0]}. Visão geral dos Pequenos Grupos de Discipulado.</p>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-6">
        <Kpi icon={Boxes} label="PGDs Ativos" value={data.active_groups} testid="dashboard-kpi-active-groups" tone="primary" />
        <Kpi icon={Users} label="Membros" value={data.total_members} testid="dashboard-kpi-total-members" tone="gold" />
        <Kpi icon={TrendingUp} label="Frequência Média" value={data.avg_attendance_rate} suffix="%" testid="dashboard-kpi-attendance-rate" tone="emerald" />
        <Kpi icon={UserCheck} label="Líderes Formados" value={data.leaders} testid="dashboard-kpi-leaders" tone="sky" />
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <Card className="p-6 lg:col-span-2" data-testid="dashboard-chart-attendance-trend">
          <div className="flex items-center justify-between mb-6">
            <div>
              <h3 className="font-display text-xl font-semibold">Tendência de Frequência</h3>
              <p className="text-sm text-muted-foreground">Últimas semanas de encontros</p>
            </div>
            <Badge className={goalMet ? "bg-[hsl(var(--emerald))]/15 text-[hsl(var(--emerald))] border-[hsl(var(--emerald))]/30" : "bg-destructive/15 text-destructive"}>
              <Target className="h-3.5 w-3.5 mr-1" /> Meta 75%
            </Badge>
          </div>
          <ResponsiveContainer width="100%" height={280}>
            <AreaChart data={trend} margin={{ left: -20, right: 8 }}>
              <defs>
                <linearGradient id="attGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor="hsl(21 90% 48%)" stopOpacity={0.5} />
                  <stop offset="100%" stopColor="hsl(21 90% 48%)" stopOpacity={0} />
                </linearGradient>
              </defs>
              <XAxis dataKey="label" tickFormatter={fmtDate} tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }} axisLine={false} tickLine={false} />
              <YAxis domain={[0, 100]} tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 12 }} axisLine={false} tickLine={false} />
              <Tooltip content={<ChartTooltip />} />
              <Area type="monotone" dataKey="rate" stroke="hsl(21 90% 48%)" strokeWidth={2.5} fill="url(#attGrad)" />
            </AreaChart>
          </ResponsiveContainer>
        </Card>

        <Card className="p-6" data-testid="dashboard-group-rates">
          <h3 className="font-display text-xl font-semibold mb-6">Frequência por Grupo</h3>
          <ResponsiveContainer width="100%" height={280}>
            <BarChart data={data.group_rates} layout="vertical" margin={{ left: 10, right: 16 }}>
              <XAxis type="number" domain={[0, 100]} hide />
              <YAxis type="category" dataKey="name" width={110} tick={{ fill: "hsl(var(--muted-foreground))", fontSize: 11 }} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: "hsl(var(--muted))" }} contentStyle={{ background: "hsl(var(--popover))", border: "1px solid hsl(var(--border))", borderRadius: 8 }} />
              <Bar dataKey="rate" radius={[0, 6, 6, 0]}>
                {data.group_rates.map((g, i) => (
                  <Cell key={i} fill={g.rate >= 75 ? "hsl(var(--emerald))" : "hsl(21 90% 48%)"} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </Card>
      </div>

      <Card className="p-6">
        <h3 className="font-display text-xl font-semibold mb-4">Grupos que atingiram a meta (≥ 75%)</h3>
        <div className="flex flex-wrap gap-3">
          {data.above_75.length === 0 && <p className="text-muted-foreground text-sm">Nenhum grupo atingiu a meta ainda nesta janela.</p>}
          {data.above_75.map((g) => (
            <div key={g.name} className="flex items-center gap-3 rounded-lg border border-[hsl(var(--emerald))]/30 bg-[hsl(var(--emerald))]/5 px-4 py-3">
              <span className="font-medium">{g.name}</span>
              <Badge className="bg-[hsl(var(--emerald))]/15 text-[hsl(var(--emerald))] border-none">{g.rate}%</Badge>
            </div>
          ))}
        </div>
      </Card>
    </div>
  );
}
