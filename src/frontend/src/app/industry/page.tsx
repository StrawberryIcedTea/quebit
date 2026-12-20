"use client";

import { AccuracyTable } from "@/components/accuracy-table";
import { Dot, Legend } from "@/components/charts/chart-kit";
import { FamilyChart } from "@/components/charts/family-chart";
import { TimeChart } from "@/components/charts/time-chart";
import { HeldOutTable } from "@/components/held-out-table";
import { PageContainer } from "@/components/layout/page-container";
import { PageHeader } from "@/components/layout/page-header";
import { Code, Empty, ErrorNotice } from "@/components/shared/notice";
import { Badge } from "@/components/ui/badge";
import { Card, CardAction, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { contenders, familyOf, type Contender } from "@/lib/bench";
import { chipName, fmt, when } from "@/lib/format";
import { useBench } from "@/lib/use-bench";
import { cn } from "@/lib/utils";

const DESCRIPTION =
  "The two main production compilers, run on this machine on exactly the same cases as our own models. These are measurements, not figures quoted from papers. Each of our models is shown at its best recorded run.";
const NUM = "text-right tabular-nums";

function ContenderCard({ contender, fewest }: { contender: Contender; fewest: boolean }) {
  const { run, tool, totals } = contender;
  const tag = run ? run.label : tool ? `${tool.vendor} · ${tool.version}` : "";
  const settings = run
    ? `QueBit model “${contender.key}”. Its best of ${contender.runCount} recorded ${contender.runCount === 1 ? "run" : "runs"}, ${when(run.recorded_at)}.`
    : (tool?.settings ?? "");
  const row = (label: string, value: string, strong = false) => (
    <div className="flex items-baseline justify-between gap-3">
      <dt className="text-muted-foreground">{label}</dt>
      <dd className={cn("tabular-nums", strong && "font-semibold")}>{value}</dd>
    </div>
  );
  return (
    <Card className="h-full">
      <CardContent className="flex flex-col gap-3">
        <h3 className="flex flex-wrap items-center gap-2 text-sm font-semibold">
          <Dot color={contender.color} />
          {contender.name}
          <Badge variant="secondary">{tag}</Badge>
          {fewest ? <Badge variant="success">Fewest gates</Badge> : null}
        </h3>
        <dl className="flex flex-col gap-1 text-sm">
          {row("Two-qubit gates, all cases", fmt(totals.two_qubit_out), true)}
          {row("Two-qubit depth, all cases", fmt(totals.depth_out))}
          {row("Compile time, all cases", `${fmt(Math.round(totals.time_ms))} ms`)}
        </dl>
        <p className="text-xs text-muted-foreground">{settings}</p>
      </CardContent>
    </Card>
  );
}

export default function IndustryPage() {
  const { bench, heldOut, error } = useBench();
  const header = <PageHeader title="Industry baselines" description={DESCRIPTION} />;

  if (error) {
    return (
      <PageContainer>
        {header}
        <ErrorNotice>{error}</ErrorNotice>
      </PageContainer>
    );
  }
  if (!bench) {
    return (
      <PageContainer>
        {header}
        <Card>
          <Empty>Loading…</Empty>
        </Card>
      </PageContainer>
    );
  }
  const base = bench.baselines;
  if (!base) {
    return (
      <PageContainer>
        {header}
        <Card>
          <Empty>
            {bench.staleBaselines !== null ? "The baselines on disk were measured on an older version of the suite." : "No baselines measured yet."} Run{" "}
            <Code>uv run --group baselines quebit-baselines</Code> in the project folder.
          </Empty>
        </Card>
      </PageContainer>
    );
  }

  const { ours, tools, all } = contenders(bench);
  const fewest = Math.min(...all.map((c) => c.totals.two_qubit_out));
  const caseIds = Object.keys(base.tools[0].cases);

  return (
    <PageContainer>
      {header}
      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {all.map((c) => (
          <ContenderCard key={c.key} contender={c} fewest={c.totals.two_qubit_out === fewest} />
        ))}
      </div>

      <Card>
        <CardHeader>
          <CardTitle>Two-qubit gates after compiling, by circuit family</CardTitle>
          <CardAction>
            <Legend series={all} />
          </CardAction>
        </CardHeader>
        <CardContent>
          <FamilyChart contenders={all} caseIds={caseIds} metric="two_qubit_out" what="two-qubit gates" />
        </CardContent>
        <CardFooter className="text-xs text-muted-foreground">
          Each bar sums every case of a family (8 to 64 qubits, all chip shapes), so the 64-qubit cases dominate. Lower is better.
        </CardFooter>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Two-qubit depth after compiling, by circuit family</CardTitle>
          <CardAction>
            <Legend series={all} />
          </CardAction>
        </CardHeader>
        <CardContent>
          <FamilyChart contenders={all} caseIds={caseIds} metric="depth_out" what="two-qubit depth" />
        </CardContent>
        <CardFooter className="text-xs text-muted-foreground">
          Depth is the number of layers of two-qubit gates, which sets how long the circuit takes to run on the chip. Each bar sums every case of a family. Lower is better.
        </CardFooter>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Compile time for the whole suite</CardTitle>
          <CardAction className="text-xs text-muted-foreground">Seconds, on this machine</CardAction>
        </CardHeader>
        <CardContent>
          <TimeChart contenders={all} />
        </CardContent>
        <CardFooter className="text-xs text-muted-foreground">
          The axis is logarithmic: each gridline is ten times the one before, because the times span several orders of magnitude. Lower is better. Qiskit’s time is for one
          seed; its gate counts are the best of 5 seeds, which costs five times as long.
        </CardFooter>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Every case</CardTitle>
          <CardAction className="text-xs text-muted-foreground">Baselines measured {when(base.measured_at)}. The lowest gate count in each row is bold</CardAction>
        </CardHeader>
        <CardContent flush>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Circuit</TableHead>
                <TableHead className={NUM}>Qubits</TableHead>
                <TableHead>Chip</TableHead>
                <TableHead className={NUM}>Before</TableHead>
                {all.map((c) => (
                  <TableHead key={c.key} className={NUM}>
                    {c.name}
                  </TableHead>
                ))}
                {tools.map((c, i) => (
                  <TableHead key={c.key} className={cn(NUM, i === tools.length - 1 && "pr-4")}>
                    {c.name} depth
                  </TableHead>
                ))}
              </TableRow>
            </TableHeader>
            <TableBody>
              {caseIds.map((id) => {
                const values = all.map((c) => c.value(id, "two_qubit_out"));
                const lowest = Math.min(...values.filter((v): v is number => v !== null));
                const [, qubits, chip] = id.match(/-(\d+)-(\w+)$/) ?? [];
                const known = ours.map((c) => c.cases?.[id]).find(Boolean);
                return (
                  <TableRow key={id}>
                    <TableCell className="pl-4">{known ? known.family_label : familyOf(id)}</TableCell>
                    <TableCell className={NUM}>{qubits}</TableCell>
                    <TableCell>{chipName(chip ?? "")}</TableCell>
                    <TableCell className={NUM}>{known ? fmt(known.two_qubit_in) : "–"}</TableCell>
                    {values.map((value, i) => (
                      <TableCell key={all[i].key} className={cn(NUM, value === lowest && "font-semibold")}>
                        {value === null ? "–" : fmt(value)}
                      </TableCell>
                    ))}
                    {tools.map((c, i) => (
                      <TableCell key={c.key} className={cn(NUM, i === tools.length - 1 && "pr-4")}>
                        {fmt(c.value(id, "depth_out") ?? 0)}
                      </TableCell>
                    ))}
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <AccuracyTable contenders={all} caseIds={caseIds} />

      <HeldOutTable bench={bench} heldOut={heldOut} />

      <Card>
        <CardHeader>
          <CardTitle>How far to trust these numbers</CardTitle>
        </CardHeader>
        <CardContent>
          <ul className="flex list-disc flex-col gap-2 pl-5 text-sm">
            <li>
              <b className="font-semibold">Each tool is run in one reasonable configuration</b>, shown on its card. Either may do better with different settings, TKET in
              particular, whose result depends heavily on the pass sequence chosen.
            </li>
            <li>
              <b className="font-semibold">Qiskit’s routing is randomised</b>, so its figure is the best of 5 seeds. Our models are deterministic unless a model says
              otherwise.
            </li>
            <li>
              <b className="font-semibold">Our settings were tuned on this suite.</b> The table above, on circuits nothing was tuned on, is the fairer comparison.
            </li>
            <li>
              <b className="font-semibold">The suite is small and home-made.</b> The standard public suites (QASMBench, MQT Bench, QUEKO) are not loaded yet, so nothing
              here can be compared with figures in published papers.
            </li>
            <li>
              <b className="font-semibold">To refresh</b> after upgrading a tool or changing the suite: <Code>uv run --group baselines quebit-baselines</Code>
            </li>
          </ul>
        </CardContent>
      </Card>
    </PageContainer>
  );
}
