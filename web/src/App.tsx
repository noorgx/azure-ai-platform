import { useCallback, useEffect, useState } from "react";
import { Bot, Gauge, RefreshCw, Send, ShieldCheck } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs, TabsList, TabsTrigger } from "@/components/ui/tabs";

type Team = {
  team: string;
  name: string;
  tpm_limit: number;
  monthly_quota: number;
  prompt_tokens: number;
  completion_tokens: number;
  cost_usd: number;
  calls: number;
  tpm_used_now: number;
  quota_used: number;
  quota_used_share: number;
};
type Hour = { hour: string; team: string; tokens: number; cost_usd: number; errors: number };
type Answer = { answer: string; sources: string[]; usage: { prompt: number; completion: number } | null; seconds: number };

const n = (v: number) => v.toLocaleString("en-US");
const usd = (v: number) => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 4 })}`;
// Categorical slots in fixed order: a team keeps its colour whatever the filter.
const COLORS = ["#2563eb", "#d97706", "#059669", "#7c3aed", "#db2777"];

function QuotaBar({ share }: { share: number }) {
  const pct = Math.min(100, share * 100);
  const color = share >= 0.8 ? "bg-red-600" : share >= 0.5 ? "bg-amber-500" : "bg-blue-600";
  return (
    <div className="flex items-center gap-2">
      <div className="h-2 w-32 overflow-hidden rounded-full bg-muted">
        <div className={`h-full rounded-full ${color}`} style={{ width: `${Math.max(pct, 1)}%` }} />
      </div>
      <span className="text-xs tabular-nums text-muted-foreground">{pct.toFixed(1)}%</span>
    </div>
  );
}

/** Tokens per hour, one line per team; legend below, hover shows the hour's numbers. */
function TokensChart({ rows, teams }: { rows: Hour[]; teams: string[] }) {
  const [hover, setHover] = useState<number | null>(null);
  const hours = [...new Set(rows.map((r) => r.hour))].sort();
  if (hours.length < 2) return <p className="py-10 text-center text-sm text-muted-foreground">Not enough traffic yet.</p>;
  const W = 760, H = 220, L = 56, B = 22;
  const at = (team: string, h: string) => rows.find((r) => r.team === team && r.hour === h)?.tokens ?? 0;
  const max = Math.max(1, ...rows.map((r) => r.tokens)) * 1.1;
  const x = (i: number) => L + (i / (hours.length - 1)) * (W - L - 8);
  const y = (v: number) => 8 + (1 - v / max) * (H - B - 8);
  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        className="w-full"
        role="img"
        aria-label="Tokens by team over time"
        onMouseMove={(e) => {
          const r = (e.currentTarget as SVGSVGElement).getBoundingClientRect();
          const px = ((e.clientX - r.left) / r.width) * W;
          setHover(Math.max(0, Math.min(hours.length - 1, Math.round(((px - L) / (W - L - 8)) * (hours.length - 1)))));
        }}
        onMouseLeave={() => setHover(null)}
      >
        {[0, 0.5, 1].map((f) => (
          <g key={f}>
            <line x1={L} x2={W - 8} y1={y(max * f)} y2={y(max * f)} className="stroke-border" />
            <text x={L - 6} y={y(max * f) + 3} textAnchor="end" className="fill-muted-foreground text-[10px]">
              {n(Math.round(max * f))}
            </text>
          </g>
        ))}
        {teams.map((t, ti) => (
          <path key={t} d={hours.map((h, i) => `${i ? "L" : "M"}${x(i)},${y(at(t, h))}`).join(" ")} fill="none" stroke={COLORS[ti % COLORS.length]} strokeWidth={2} />
        ))}
        {hover != null && <line x1={x(hover)} x2={x(hover)} y1={8} y2={H - B} className="stroke-muted-foreground" strokeDasharray="3 3" />}
        <text x={L} y={H - 6} className="fill-muted-foreground text-[10px]">{new Date(hours[0]).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}</text>
        <text x={W - 8} y={H - 6} textAnchor="end" className="fill-muted-foreground text-[10px]">
          {new Date(hours[hours.length - 1]).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })}
        </text>
      </svg>
      <div className="mt-1 flex flex-wrap gap-4 text-xs text-muted-foreground">
        {teams.map((t, ti) => (
          <span key={t} className="flex items-center gap-1">
            <span className="inline-block h-0.5 w-4" style={{ background: COLORS[ti % COLORS.length] }} /> {t}
          </span>
        ))}
      </div>
      {hover != null && (
        <div className="pointer-events-none absolute top-1 right-2 rounded-md border bg-background px-2 py-1 text-xs shadow-sm">
          {new Date(hours[hover]).toLocaleString([], { hour: "2-digit", minute: "2-digit" })} ·{" "}
          {teams.map((t) => `${t} ${n(at(t, hours[hover]))}`).join(" · ")}
        </div>
      )}
    </div>
  );
}

export default function App() {
  const [tab, setTab] = useState("teams");
  const [teams, setTeams] = useState<Team[]>([]);
  const [hours, setHours] = useState<Hour[]>([]);
  const [q, setQ] = useState("What is the hotel limit per night in a Tier 1 city?");
  const [a, setA] = useState<Answer | null>(null);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setTeams((await (await fetch("/gw/admin/usage")).json()).teams);
    setHours(await (await fetch("/gw/admin/usage/daily?days=2&minutes=5")).json());
  }, []);
  useEffect(() => {
    load();
  }, [load]);

  const total = teams.reduce((s, t) => s + t.cost_usd, 0);
  const tokens = teams.reduce((s, t) => s + t.prompt_tokens + t.completion_tokens, 0);
  const active = [...new Set(hours.map((h) => h.team))];

  return (
    <div className="min-h-screen bg-muted/40">
      <header className="border-b bg-background">
        <div className="mx-auto flex max-w-7xl items-center gap-3 px-6 py-3">
          <ShieldCheck className="size-5" />
          <span className="font-semibold">AI platform</span>
          <Badge variant="outline">private · gateway enforced</Badge>
          <Tabs value={tab} onValueChange={(v) => setTab(String(v))} className="ml-6">
            <TabsList>
              <TabsTrigger value="teams">Teams and cost</TabsTrigger>
              <TabsTrigger value="assistant">Handbook assistant</TabsTrigger>
            </TabsList>
          </Tabs>
          <Button size="sm" variant="outline" className="ml-auto" onClick={load}>
            <RefreshCw className="size-4" /> Refresh
          </Button>
        </div>
      </header>
      <main className="mx-auto max-w-7xl space-y-6 px-6 py-6">
        {tab === "teams" && (
          <>
            <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
              {[
                ["Teams onboarded", String(teams.length)],
                ["Tokens this month", n(tokens)],
                ["Cost this month", usd(total)],
                ["Calls this month", n(teams.reduce((s, t) => s + t.calls, 0))],
              ].map(([l, v]) => (
                <Card key={l} className="gap-1 py-4">
                  <CardContent className="px-4">
                    <div className="text-xs text-muted-foreground">{l}</div>
                    <div className="text-2xl font-semibold tabular-nums">{v}</div>
                  </CardContent>
                </Card>
              ))}
            </div>
            <Card className="pb-0">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-base">
                  <Gauge className="size-4" /> Budgets and chargeback
                </CardTitle>
                <CardDescription>Limits from Terraform (var.teams); usage from the gateway. In Azure: APIM token metrics in Application Insights.</CardDescription>
              </CardHeader>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Team</TableHead>
                    <TableHead className="text-right">Tokens/min limit</TableHead>
                    <TableHead className="text-right">Used this minute</TableHead>
                    <TableHead>Monthly quota</TableHead>
                    <TableHead className="text-right">Tokens</TableHead>
                    <TableHead className="text-right">Calls</TableHead>
                    <TableHead className="text-right">Cost</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {teams.map((t) => (
                    <TableRow key={t.team}>
                      <TableCell>
                        <div className="font-medium">{t.name}</div>
                        <div className="text-xs text-muted-foreground">{t.team}</div>
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{n(t.tpm_limit)}</TableCell>
                      <TableCell className="text-right tabular-nums">{n(t.tpm_used_now)}</TableCell>
                      <TableCell>
                        <QuotaBar share={t.quota_used_share} />
                        <div className="text-xs text-muted-foreground tabular-nums">
                          {n(t.quota_used)} of {n(t.monthly_quota)}
                        </div>
                      </TableCell>
                      <TableCell className="text-right tabular-nums">{n(t.prompt_tokens + t.completion_tokens)}</TableCell>
                      <TableCell className="text-right tabular-nums">{n(t.calls)}</TableCell>
                      <TableCell className="text-right tabular-nums">{usd(t.cost_usd)}</TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </Card>
            <Card>
              <CardHeader>
                <CardTitle className="text-base">Tokens by team, 5-minute buckets</CardTitle>
                <CardDescription>Last 2 days</CardDescription>
              </CardHeader>
              <CardContent>
                <TokensChart rows={hours} teams={active} />
              </CardContent>
            </Card>
          </>
        )}
        {tab === "assistant" && (
          <Card className="max-w-3xl">
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-base">
                <Bot className="size-4" /> Handbook assistant
              </CardTitle>
              <CardDescription>The platform's sample app: AI Search retrieval, the chat deployment, both through the gateway as team "handbook".</CardDescription>
            </CardHeader>
            <CardContent className="space-y-4">
              <form
                className="flex gap-2"
                onSubmit={async (e) => {
                  e.preventDefault();
                  setBusy(true);
                  try {
                    const r = await fetch("/rag/ask", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ question: q }) });
                    setA(await r.json());
                  } finally {
                    setBusy(false);
                  }
                }}
              >
                <Input value={q} onChange={(e) => setQ(e.target.value)} />
                <Button type="submit" disabled={busy}>
                  <Send className="size-4" /> Ask
                </Button>
              </form>
              {a && (
                <div className="space-y-2 rounded-md border bg-background p-4 text-sm">
                  <p className="leading-relaxed">{a.answer}</p>
                  <div className="flex flex-wrap items-center gap-2 text-xs text-muted-foreground">
                    Sources:{" "}
                    {a.sources.map((s) => (
                      <Badge key={s} variant="outline">
                        {s}
                      </Badge>
                    ))}
                    <span className="ml-auto tabular-nums">
                      {a.usage ? `${n(a.usage.prompt)} in · ${n(a.usage.completion)} out · ` : ""}
                      {a.seconds} s
                    </span>
                  </div>
                </div>
              )}
            </CardContent>
          </Card>
        )}
      </main>
    </div>
  );
}
