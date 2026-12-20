"use client";

import * as React from "react";
import { useRouter } from "next/navigation";
import { ArrowRight } from "lucide-react";

import { Dot } from "@/components/charts/chart-kit";
import { DeviceNote, DeviceSelect } from "@/components/device-select";
import { CircuitDiagram, DIAGRAM_LIMIT } from "@/components/compiler/circuit-diagram";
import { useCompiler } from "@/components/compiler-provider";
import { PageContainer } from "@/components/layout/page-container";
import { PageHeader } from "@/components/layout/page-header";
import { Code, Empty, ErrorNotice } from "@/components/shared/notice";
import { StatCard, StatCardGrid } from "@/components/shared/stat-card";
import { CaseGrid } from "@/components/suite/case-grid";
import { InteractionLegend, InteractionView, pairStats } from "@/components/suite/interaction-view";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardFooter, CardHeader, CardTab, CardTabs, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tabs } from "@/components/ui/tabs";
import { ApiFailure, api } from "@/lib/api";
import { TOOL_SERIES, contenders } from "@/lib/bench";
import { chance, successOf, useDevice } from "@/lib/fidelity";
import { chipLabel, chipName, fmt, ratio } from "@/lib/format";
import type { ChipSpec, SuiteCaseDetail, SuiteListing, SuitePart } from "@/lib/types";
import { useBench } from "@/lib/use-bench";
import { cn } from "@/lib/utils";

const DESCRIPTION =
  "The circuits every model is measured on. Pick one to see what it looks like, which of its qubits have to meet, and how each compiler did on it.";
const NUM = "text-right tabular-nums";
const PARTS: { key: SuitePart; label: string; note: string }[] = [
  {
    key: "suite",
    label: "Benchmark suite",
    note: "The 66 circuits behind every headline number: six families, at four sizes, on up to three chip shapes. The models’ settings were chosen by looking at these.",
  },
  {
    key: "scrambled",
    label: "Held-out: scrambled",
    note: "The same 66 circuits with their qubit numbers shuffled. Nothing about the gates changes, only which qubit is called what, so the default layout no longer happens to suit them.",
  },
  {
    key: "new_random",
    label: "Held-out: new random",
    note: "55 random circuits from five seeds the benchmark suite does not use. These and the scrambled circuits are never used for choosing a setting.",
  },
];

/** The same circuit in the other numbering: a suite circuit's scrambled twin, or the reverse. */
function twinOf(id: string, part: SuitePart): string | null {
  if (part === "suite") return `${id}-scrambled`;
  if (part === "scrambled") return id.replace(/-scrambled$/, "");
  return null;
}

function Numbering({ detail, title, current }: { detail: SuiteCaseDetail; title: string; current: boolean }) {
  const stats = pairStats(detail);
  return (
    <div className={cn("flex min-w-0 flex-col gap-3 rounded-lg border p-3", current && "border-foreground/40")}>
      <div className="flex flex-wrap items-baseline justify-between gap-x-3 gap-y-1">
        <h3 className="text-sm font-semibold">
          {title}
          {current ? <span className="ml-2 text-xs font-normal text-muted-foreground">selected</span> : null}
        </h3>
        <p className="text-xs text-muted-foreground tabular-nums">
          <span className="font-medium text-foreground">
            {fmt(stats.neighbours)} of {fmt(stats.pairs)}
          </span>{" "}
          pairs start as neighbours · average distance {stats.distance.toFixed(1)}
        </p>
      </div>
      <InteractionView detail={detail} />
    </div>
  );
}

export default function SuitePage() {
  const router = useRouter();
  const { load } = useCompiler();
  const { bench, heldOut } = useBench();
  const { devices, device, choose } = useDevice();
  const [listing, setListing] = React.useState<SuiteListing | null>(null);
  const [error, setError] = React.useState<string | null>(null);
  const [part, setPart] = React.useState<SuitePart>("suite");
  const [selected, setSelected] = React.useState("qaoa-16-grid");
  const [details, setDetails] = React.useState<Record<string, SuiteCaseDetail>>({});

  const fail = (failure: unknown) => setError(failure instanceof ApiFailure ? failure.message : String(failure));

  React.useEffect(() => {
    let current = true;
    api.suite().then(
      (loaded) => current && setListing(loaded),
      (failure) => current && fail(failure),
    );
    return () => {
      current = false;
    };
  }, []);

  const chosen = listing?.cases.find((c) => c.id === selected) ?? null;
  const twin = chosen ? twinOf(chosen.id, chosen.part) : null;

  // Fetch the selected circuit, and its twin in the other numbering, once each.
  React.useEffect(() => {
    let current = true;
    for (const id of [selected, twin]) {
      if (!id || details[id]) continue;
      api.suiteCase(id).then(
        (detail) => current && setDetails((known) => ({ ...known, [id]: detail })),
        (failure) => current && fail(failure),
      );
    }
    return () => {
      current = false;
    };
  }, [selected, twin, details]);

  const header = <PageHeader title="Benchmark suite" description={DESCRIPTION} />;
  if (error) {
    return (
      <PageContainer>
        {header}
        <ErrorNotice>{error}</ErrorNotice>
      </PageContainer>
    );
  }
  if (!listing) {
    return (
      <PageContainer>
        {header}
        <Card>
          <Empty>Loading…</Empty>
        </Card>
      </PageContainer>
    );
  }

  const main = listing.cases.filter((c) => c.part === "suite");
  const held = listing.cases.filter((c) => c.part !== "suite");
  const largest = main.reduce((a, b) => (b.two_qubit_in > a.two_qubit_in ? b : a));
  const detail = details[selected] ?? null;
  const other = twin ? (details[twin] ?? null) : null;
  const note = PARTS.find((p) => p.key === part)?.note;

  const choosePart = (next: SuitePart) => {
    setPart(next);
    // Keep looking at the same circuit where the other set has it; otherwise take that set's first.
    const same = chosen && (next === "suite" || next === "scrambled") ? twinOf(chosen.id, chosen.part) : null;
    const target = listing.cases.find((c) => c.part === next && c.id === same) ?? listing.cases.find((c) => c.part === next);
    if (target) setSelected(target.id);
  };

  // Every compiler's figures for the selected circuit.
  type Row = { key: string; name: string; color: string; gates: number; depth: number };
  const rows: Row[] = [];
  if (chosen && bench) {
    if (chosen.part === "suite") {
      for (const c of contenders(bench).all) {
        const gates = c.value(chosen.id, "two_qubit_out");
        const depth = c.value(chosen.id, "depth_out");
        if (gates !== null && depth !== null) rows.push({ key: c.key, name: c.name, color: c.color, gates, depth });
      }
    } else if (heldOut) {
      for (const series of [...bench.models, ...TOOL_SERIES]) {
        const found = (heldOut.models[series.key] ?? heldOut.tools[series.key])?.cases?.[chosen.id];
        if (found) rows.push({ key: series.key, name: series.name, color: series.color, gates: found.two_qubit_out, depth: found.depth_out });
      }
    }
  }
  const fewest = Math.min(...rows.map((r) => r.gates));
  const shallowest = Math.min(...rows.map((r) => r.depth));
  const chanceOf = (row: Row) => (device && chosen ? successOf(row.gates, row.depth, chosen.qubits, device) : 0);
  const likeliest = Math.max(...rows.map(chanceOf));

  const openInPipeline = () => {
    if (!detail) return;
    const { shape, n, rows: chipRows, cols } = detail.chip_spec;
    const chip = (shape === "grid" || shape === "heavyhex" ? { shape, rows: chipRows ?? 1, cols: cols ?? n } : { shape, n }) as ChipSpec;
    load(detail.text, chip);
    router.push("/compiler");
  };

  return (
    <PageContainer>
      {header}

      <StatCardGrid>
        <StatCard label="Benchmark circuits" value={fmt(main.length)} hint={`${listing.families.length} families, at 8 to 64 qubits, on line, grid and heavy-hex chips`} />
        <StatCard label="Two-qubit gates going in" value={fmt(main.reduce((sum, c) => sum + c.two_qubit_in, 0))} hint="Before compiling. A model’s score is how many come out" />
        <StatCard label="Largest circuit" value={fmt(largest.two_qubit_in)} hint={`Two-qubit gates in ${largest.family_label}, ${largest.qubits} qubits`} />
        <StatCard label="Held-out circuits" value={fmt(held.length)} hint="Never used for tuning: the check that a gain is real" />
      </StatCardGrid>

      <Card>
        <CardHeader>
          <CardTitle>How a score is made</CardTitle>
        </CardHeader>
        <CardContent>
          <ol className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-2 xl:grid-cols-4">
            {[
              ["Compile", "A model compiles each circuit for its chip: it chooses where the qubits start and adds SWAPs until every two-qubit gate sits on a connection."],
              ["Check", "The result must fit the chip. On chips of up to 16 qubits it is also simulated, before and after, to check it still computes the same thing."],
              ["Count", "Three figures are taken per circuit: two-qubit gates, two-qubit depth, and how long compiling took."],
              ["Add up", "The figures are summed over all 66 circuits. That total is the model’s score, so the big circuits count for most of it."],
            ].map(([title, text], i) => (
              <li key={title} className="flex gap-3">
                <span className="flex size-6 shrink-0 items-center justify-center rounded-full bg-muted font-mono text-xs font-medium">{i + 1}</span>
                <span>
                  <b className="font-semibold">{title}.</b> <span className="text-muted-foreground">{text}</span>
                </span>
              </li>
            ))}
          </ol>
        </CardContent>
      </Card>

      <Tabs value={part} onValueChange={(value) => choosePart(value as SuitePart)} className="gap-0">
        <Card>
          <CardHeader className="overflow-x-auto">
            <CardTabs>
              {PARTS.map((p) => (
                <CardTab key={p.key} value={p.key}>
                  {p.label}
                  <span className="rounded-full bg-muted px-1.5 font-mono text-[0.6875rem] font-medium text-muted-foreground tabular-nums">
                    {listing.cases.filter((c) => c.part === p.key).length}
                  </span>
                </CardTab>
              ))}
            </CardTabs>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <p className="text-sm text-muted-foreground">{note} Each cell is one circuit; the number is its two-qubit gates before compiling.</p>
            <CaseGrid cases={listing.cases} families={listing.families} part={part} selected={selected} onSelect={setSelected} />
          </CardContent>
        </Card>
      </Tabs>

      {chosen ? (
        <>
          <Card>
            <CardHeader>
              <CardTitle>
                {chosen.family_label}, {chosen.qubits} qubits{chosen.part === "scrambled" ? ", scrambled" : ""}
              </CardTitle>
              <CardAction className="text-xs text-muted-foreground">
                {detail ? chipLabel(detail.chip_spec) : chipName(chosen.chip)} · {fmt(chosen.gates)} gates, {fmt(chosen.two_qubit_in)} of them two-qubit · depth{" "}
                {fmt(chosen.depth_in)}
              </CardAction>
            </CardHeader>
            <CardContent className="flex flex-col gap-4">
              <p className="text-sm text-muted-foreground">
                The chip, with program qubit <span className="font-mono">i</span> sitting on physical qubit <span className="font-mono">i</span>, which is where every model
                starts from. A line joins each pair of qubits that share a gate.
                {twin ? " The two pictures are the same circuit: only the numbering differs." : ""}
              </p>
              <InteractionLegend />
              {!detail ? (
                <Empty>Loading…</Empty>
              ) : twin ? (
                <div className="grid gap-4 xl:grid-cols-2">
                  {(chosen.part === "suite" ? [detail, other] : [other, detail]).map((d, i) =>
                    d ? (
                      <Numbering key={d.id} detail={d} title={i === 0 ? "As the suite numbers it" : "Scrambled"} current={d.id === selected} />
                    ) : (
                      <div key={i} className="rounded-lg border p-3">
                        <Empty>Loading…</Empty>
                      </div>
                    ),
                  )}
                </div>
              ) : (
                <Numbering detail={detail} title="As generated" current />
              )}
            </CardContent>
          </Card>

          <div className="grid gap-4 md:gap-6 xl:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
            <Card>
              <CardHeader>
                <CardTitle>The circuit</CardTitle>
                <CardAction>
                  <Button size="sm" variant="outline" onClick={openInPipeline} disabled={!detail}>
                    Open in Pipeline
                    <ArrowRight />
                  </Button>
                </CardAction>
              </CardHeader>
              <CardContent className="flex flex-col gap-3">
                {detail ? (
                  <>
                    <div className="max-h-[30rem] overflow-auto pb-1">
                      <CircuitDiagram gates={detail.gate_list} wires={detail.chip_qubits} prefix="q" />
                    </div>
                    <p className="text-xs text-muted-foreground">
                      Time runs left to right, one wire per qubit.
                      {detail.gates > DIAGRAM_LIMIT ? ` Only the first ${fmt(DIAGRAM_LIMIT)} of ${fmt(detail.gates)} gates are drawn.` : ""} Open it in the Pipeline to
                      watch a model compile it.
                    </p>
                  </>
                ) : (
                  <Empty>Loading…</Empty>
                )}
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>Results on this circuit</CardTitle>
                <CardAction>{device ? <DeviceSelect devices={devices} device={device} onChoose={choose} /> : null}</CardAction>
              </CardHeader>
              {rows.length ? (
                <CardContent flush>
                  <Table>
                    <TableHeader>
                      <TableRow>
                        <TableHead className="pl-4">Compiler</TableHead>
                        <TableHead className={NUM}>Two-qubit gates</TableHead>
                        <TableHead className={NUM}>× input</TableHead>
                        <TableHead className={cn(NUM, !device && "pr-4")}>Depth</TableHead>
                        {device ? <TableHead className={cn(NUM, "pr-4")}>Est. correct</TableHead> : null}
                      </TableRow>
                    </TableHeader>
                    <TableBody>
                      {rows.map((row) => (
                        <TableRow key={row.key}>
                          <TableCell className="pl-4">
                            <span className="flex items-center gap-2">
                              <Dot color={row.color} />
                              {row.name}
                            </span>
                          </TableCell>
                          <TableCell className={cn(NUM, row.gates === fewest && "font-semibold")}>{fmt(row.gates)}</TableCell>
                          <TableCell className={NUM}>{ratio(row.gates, chosen.two_qubit_in)}</TableCell>
                          <TableCell className={cn(NUM, !device && "pr-4", row.depth === shallowest && "font-semibold")}>{fmt(row.depth)}</TableCell>
                          {device ? (
                            <TableCell className={cn(NUM, "pr-4", chanceOf(row) === likeliest && "font-semibold")}>{chance(chanceOf(row))}</TableCell>
                          ) : null}
                        </TableRow>
                      ))}
                    </TableBody>
                  </Table>
                </CardContent>
              ) : (
                <Empty>
                  {chosen.part === "suite" ? (
                    "No recorded runs yet."
                  ) : (
                    <>
                      No held-out results yet. Run <Code>uv run quebit-bench --model mixed --held-out</Code>.
                    </>
                  )}
                </Empty>
              )}
              <CardFooter className="flex-col items-start gap-1.5 text-xs text-muted-foreground">
                <p>
                  {chosen.part === "suite" ? "Each model at its best recorded run." : "Each model’s latest held-out run."} The circuit goes in with{" "}
                  {fmt(chosen.two_qubit_in)} two-qubit gates. The best figure in each column is bold.
                </p>
                {device ? (
                  <>
                    <p>“Est. correct” is a rough estimate of how often one run on the chosen chip would have no error at all.</p>
                    <DeviceNote device={device} />
                  </>
                ) : null}
              </CardFooter>
            </Card>
          </div>
        </>
      ) : null}
    </PageContainer>
  );
}
