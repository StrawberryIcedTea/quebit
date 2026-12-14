"use client";

import * as React from "react";

import { Dot, Legend } from "@/components/charts/chart-kit";
import { TrendChart } from "@/components/charts/trend-chart";
import { Field } from "@/components/compiler/source-controls";
import { PageContainer } from "@/components/layout/page-container";
import { PageHeader } from "@/components/layout/page-header";
import { Code, Empty, ErrorNotice } from "@/components/shared/notice";
import { StatCard, StatCardGrid } from "@/components/shared/stat-card";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { ApiFailure, api } from "@/lib/api";
import { TOOL_SERIES, bestOf, runsOf, toolOf, type Bench, type ModelInfo } from "@/lib/bench";
import { chipName, fmt, ratio, when } from "@/lib/format";
import type { Run } from "@/lib/types";
import { useBench } from "@/lib/use-bench";
import { cn } from "@/lib/utils";

const DESCRIPTION =
  "Each model keeps its own history. Record a run each time you change a model. The suite is fixed at 66 cases (6 circuit families, at 8, 16, 32 and 64 qubits, on line, grid and heavy-hex chips), so totals are comparable between iterations and between models.";

/** Fewer gates is the goal, so a drop is the good direction. */
function DeltaBadge({ now, before }: { now: number; before: number | undefined }) {
  if (before == null || before === 0) return null;
  const change = ((now - before) / before) * 100;
  if (Math.abs(change) < 0.05) return <Badge variant="outline">No change</Badge>;
  return (
    <Badge variant={change < 0 ? "success" : "danger"}>
      {change < 0 ? "↓" : "↑"} {Math.abs(change).toFixed(1)}%
    </Badge>
  );
}

/** Which code a run was recorded on: a git commit when there is one, a fingerprint otherwise. */
function CodeCell({ run }: { run: Run }) {
  const commit = run.git?.commit;
  const [text, explanation] = !commit
    ? [run.code_hash, "Fingerprint of the code this run used. No git commit was recorded."]
    : run.git?.uncommitted
      ? [`${commit} + edits`, `Commit ${commit} plus edits that were not committed, so this exact code cannot be checked out again.`]
      : [commit, `Git commit. Run "git checkout ${commit}" to get this exact code back.`];
  return (
    <Tooltip>
      <TooltipTrigger asChild>
        <span className="font-mono text-xs">{text}</span>
      </TooltipTrigger>
      <TooltipContent className="max-w-64">{explanation}</TooltipContent>
    </Tooltip>
  );
}

function ChecksBadge({ run }: { run: Run }) {
  if (!run.all_legal) return <Badge variant="danger">Illegal output</Badge>;
  if (run.verified.failed) return <Badge variant="danger">{run.verified.failed} wrong</Badge>;
  if (run.verified.passed) return <Badge variant="success">{run.verified.passed} verified</Badge>;
  return <Badge variant="outline">Fits chip, not simulated</Badge>;
}

/** Rows that select something behave like buttons for the keyboard too. */
function selectable(selected: boolean, onSelect: () => void) {
  return {
    "data-state": selected ? "selected" : undefined,
    "aria-selected": selected,
    tabIndex: 0,
    onClick: onSelect,
    onKeyDown: (event: React.KeyboardEvent) => {
      if (event.key === "Enter" || event.key === " ") {
        event.preventDefault();
        onSelect();
      }
    },
    className: "cursor-pointer outline-none focus-visible:bg-muted/50",
  };
}

const NUM = "text-right tabular-nums";

function ModelsCard({ bench, selected, onSelect }: { bench: Bench; selected: string; onSelect: (key: string) => void }) {
  const qiskit = toolOf(bench, "qiskit");
  const tket = toolOf(bench, "tket");
  return (
    <Card>
      <CardHeader>
        <CardTitle>Models</CardTitle>
        <CardAction className="text-xs text-muted-foreground">Select a model to record and inspect its iterations</CardAction>
      </CardHeader>
      <CardContent flush>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Model</TableHead>
              <TableHead>Key</TableHead>
              <TableHead className={NUM}>Iterations</TableHead>
              <TableHead className={NUM}>Latest</TableHead>
              <TableHead className={NUM}>Best</TableHead>
              <TableHead className={NUM}>Best against Qiskit</TableHead>
              <TableHead className={cn(NUM, "pr-4")}>Best against TKET</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {bench.models.map((model) => {
              const runs = runsOf(bench, model.key);
              const latest = runs.at(-1);
              const best = bestOf(runs);
              return (
                <TableRow key={model.key} {...selectable(model.key === selected, () => onSelect(model.key))}>
                  <TableCell className="max-w-md min-w-56 pl-4 whitespace-normal">
                    <span className="inline-flex items-center gap-2 font-medium">
                      <Dot color={model.color} />
                      {model.name}
                      {model.missing ? <Badge variant="outline">No longer in the code</Badge> : null}
                    </span>
                    {model.description ? <div className="mt-0.5 text-xs text-muted-foreground">{model.description}</div> : null}
                  </TableCell>
                  <TableCell className="font-mono text-xs">{model.key}</TableCell>
                  <TableCell className={NUM}>{runs.length}</TableCell>
                  <TableCell className={NUM}>{latest ? fmt(latest.totals.two_qubit_out) : "–"}</TableCell>
                  <TableCell className={NUM}>{best ? fmt(best.totals.two_qubit_out) : "–"}</TableCell>
                  <TableCell className={NUM}>{best ? ratio(best.totals.two_qubit_out, qiskit?.totals.two_qubit_out) : "–"}</TableCell>
                  <TableCell className={cn(NUM, "pr-4")}>{best ? ratio(best.totals.two_qubit_out, tket?.totals.two_qubit_out) : "–"}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </CardContent>
      <CardFooter className="block text-xs text-muted-foreground">
        Latest and Best are total two-qubit gates over all cases of the suite. New models are added in <Code>src/quebit/models.py</Code>.
      </CardFooter>
    </Card>
  );
}

function Recorder({ model, onRecorded }: { model: ModelInfo; onRecorded: (run: Run) => void }) {
  const [label, setLabel] = React.useState("");
  const [notes, setNotes] = React.useState("");
  const [recording, setRecording] = React.useState(false);
  const [error, setError] = React.useState<string | null>(null);

  const record = async () => {
    if (!label.trim()) {
      setError("Give the run a label first, for example “v1: look-ahead router”.");
      return;
    }
    setRecording(true);
    setError(null);
    try {
      const run = await api.record({ label, notes, model: model.key });
      setLabel("");
      setNotes("");
      onRecorded(run);
    } catch (failure) {
      setError(failure instanceof ApiFailure ? failure.message : String(failure));
    } finally {
      setRecording(false);
    }
  };
  const onEnter = (event: React.KeyboardEvent) => {
    if (event.key === "Enter") record();
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Record an iteration of “{model.name}”</CardTitle>
      </CardHeader>
      <CardContent className="flex flex-col gap-3">
        <div className="flex flex-wrap items-end gap-3">
          <Field label="Label" className="min-w-48 flex-1">
            <Input value={label} onChange={(event) => setLabel(event.target.value)} onKeyDown={onEnter} placeholder="v1: look-ahead router" className="text-foreground" />
          </Field>
          <Field label="What changed (optional)" className="min-w-64 flex-[2]">
            <Input
              value={notes}
              onChange={(event) => setNotes(event.target.value)}
              onKeyDown={onEnter}
              placeholder="Scores each SWAP against the next 5 gates"
              className="text-foreground"
            />
          </Field>
          <Button onClick={record} disabled={recording}>
            {recording ? "Running the suite…" : "Record run"}
          </Button>
        </div>
        {error ? <ErrorNotice>{error}</ErrorNotice> : null}
      </CardContent>
      <CardFooter className="block text-xs text-muted-foreground">
        Runs this model’s code as it is on disk and appends the result to <Code>benchmarks/runs.json</Code>. From a terminal:{" "}
        <Code>
          uv run quebit-bench --model {model.key} --label &quot;…&quot;
        </Code>
      </CardFooter>
    </Card>
  );
}

function Iterations({ bench, model, runId, onSelectRun }: { bench: Bench; model: ModelInfo; runId: string | null; onSelectRun: (id: string) => void }) {
  const runs = runsOf(bench, model.key);
  const qiskit = toolOf(bench, "qiskit");
  const tket = toolOf(bench, "tket");
  if (!runs.length) {
    return (
      <Card>
        <Empty>No runs recorded for “{model.name}” yet. Record the first one to set its baseline.</Empty>
      </Card>
    );
  }
  const latest = runs[runs.length - 1];
  const previous = runs.at(-2);
  const selected = runs.find((r) => r.id === runId) ?? latest;

  return (
    <>
      <StatCardGrid>
        <StatCard
          label="Two-qubit gates"
          value={fmt(latest.totals.two_qubit_out)}
          badge={<DeltaBadge now={latest.totals.two_qubit_out} before={previous?.totals.two_qubit_out} />}
          hint={`Latest run of this model, all ${latest.cases.length} cases. ${fmt(latest.totals.two_qubit_in)} before compiling`}
        />
        <StatCard
          label="SWAPs added"
          value={fmt(latest.totals.swaps_added)}
          badge={<DeltaBadge now={latest.totals.swaps_added} before={previous?.totals.swaps_added} />}
          hint={`Latest run of this model, all ${latest.cases.length} cases`}
        />
        <StatCard
          label="Against Qiskit"
          value={qiskit ? ratio(latest.totals.two_qubit_out, qiskit.totals.two_qubit_out) : "–"}
          hint={qiskit ? `Qiskit needs ${fmt(qiskit.totals.two_qubit_out)}. Below 1.00× means we win` : "No baseline measured"}
        />
        <StatCard
          label="Against TKET"
          value={tket ? ratio(latest.totals.two_qubit_out, tket.totals.two_qubit_out) : "–"}
          hint={tket ? `TKET needs ${fmt(tket.totals.two_qubit_out)}. Below 1.00× means we win` : "No baseline measured"}
        />
      </StatCardGrid>

      <Card>
        <CardHeader>
          <CardTitle>Iterations of “{model.name}”</CardTitle>
          <CardAction className="text-xs text-muted-foreground">Newest first. Select a run to see its cases below</CardAction>
        </CardHeader>
        <CardContent flush>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Iteration</TableHead>
                <TableHead>Recorded</TableHead>
                <TableHead>Code</TableHead>
                <TableHead className={NUM}>Two-qubit gates</TableHead>
                <TableHead className={NUM}>SWAPs added</TableHead>
                <TableHead className={NUM}>Two-qubit depth</TableHead>
                <TableHead className={NUM}>Compile time</TableHead>
                <TableHead className={NUM}>Against Qiskit</TableHead>
                <TableHead className="pr-4">Checks</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {[...runs].reverse().map((run) => (
                <TableRow key={run.id} {...selectable(run.id === selected.id, () => onSelectRun(run.id))}>
                  <TableCell className="max-w-sm min-w-48 pl-4 whitespace-normal">
                    <span className="font-medium">{run.label}</span>
                    {run.notes ? <div className="mt-0.5 text-xs text-muted-foreground">{run.notes}</div> : null}
                  </TableCell>
                  <TableCell>{when(run.recorded_at)}</TableCell>
                  <TableCell>
                    <CodeCell run={run} />
                  </TableCell>
                  <TableCell className={NUM}>{fmt(run.totals.two_qubit_out)}</TableCell>
                  <TableCell className={NUM}>{fmt(run.totals.swaps_added)}</TableCell>
                  <TableCell className={NUM}>{fmt(run.totals.depth_out)}</TableCell>
                  <TableCell className={NUM}>{fmt(Number(run.totals.time_ms.toFixed(1)))} ms</TableCell>
                  <TableCell className={NUM}>{qiskit ? ratio(run.totals.two_qubit_out, qiskit.totals.two_qubit_out) : "–"}</TableCell>
                  <TableCell className="pr-4">
                    <ChecksBadge run={run} />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Cases in “{selected.label}”</CardTitle>
          <CardAction className="text-xs text-muted-foreground">Two-qubit gates after compiling. The lowest in each row is bold</CardAction>
        </CardHeader>
        <CardContent flush>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead className="pl-4">Circuit</TableHead>
                <TableHead className={NUM}>Qubits</TableHead>
                <TableHead>Chip</TableHead>
                <TableHead className={NUM}>Before</TableHead>
                <TableHead className={NUM}>{model.name}</TableHead>
                <TableHead className={NUM}>Qiskit</TableHead>
                <TableHead className={NUM}>TKET</TableHead>
                <TableHead className="pr-4">Result</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {selected.cases.map((c) => {
                const q = qiskit?.cases[c.id]?.two_qubit_out;
                const t = tket?.cases[c.id]?.two_qubit_out;
                const others = [q, t].filter((v): v is number => v != null);
                const lowest = Math.min(c.two_qubit_out, ...others);
                const cell = (value: number | undefined) => (
                  <TableCell className={cn(NUM, value === lowest && "font-semibold")}>{value == null ? "–" : fmt(value)}</TableCell>
                );
                return (
                  <TableRow key={c.id}>
                    <TableCell className="pl-4">{c.family_label}</TableCell>
                    <TableCell className={NUM}>{c.qubits}</TableCell>
                    <TableCell>{chipName(c.chip)}</TableCell>
                    <TableCell className={NUM}>{fmt(c.two_qubit_in)}</TableCell>
                    {cell(c.two_qubit_out)}
                    {cell(q)}
                    {cell(t)}
                    <TableCell className="pr-4">
                      {!others.length ? null : c.two_qubit_out <= Math.min(...others) ? (
                        <Badge variant="success">Best or equal</Badge>
                      ) : (
                        <Badge variant="outline">{ratio(c.two_qubit_out, Math.min(...others))} the best</Badge>
                      )}
                    </TableCell>
                  </TableRow>
                );
              })}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </>
  );
}

export default function BenchmarksPage() {
  const { bench, error, reload } = useBench();
  const [modelKey, setModelKey] = React.useState<string | null>(null);
  const [runId, setRunId] = React.useState<string | null>(null);

  const header = <PageHeader title="Iterations" description={DESCRIPTION} />;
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

  // Until a model is picked, show the one that was recorded most recently.
  const model = bench.models.find((m) => m.key === modelKey) ?? bench.models.find((m) => m.key === bench.runs.at(-1)?.model) ?? bench.models[0];
  if (!model) {
    return (
      <PageContainer>
        {header}
        <Card>
          <Empty>
            No models are registered. Add one in <Code>src/quebit/models.py</Code>.
          </Empty>
        </Card>
      </PageContainer>
    );
  }
  const charted = [...bench.models.filter((m) => runsOf(bench, m.key).length), ...TOOL_SERIES.filter((t) => toolOf(bench, t.key))];

  return (
    <PageContainer>
      {header}
      {bench.older ? (
        <Card>
          <CardContent className="text-sm text-muted-foreground">
            {fmt(bench.older)} earlier {bench.older === 1 ? "run was" : "runs were"} recorded on an older, smaller version of the suite and{" "}
            {bench.older === 1 ? "is" : "are"} not shown, because totals over different cases cannot be compared. {bench.older === 1 ? "It is" : "They are"} still in{" "}
            <Code>benchmarks/runs.json</Code>.
          </CardContent>
        </Card>
      ) : null}
      {bench.staleBaselines !== null ? (
        <ErrorNotice>
          The Qiskit and TKET baselines were measured on suite version {bench.staleBaselines}, not the current version {bench.suiteVersion}. Run{" "}
          <Code>uv run --group baselines quebit-baselines</Code> to refresh them.
        </ErrorNotice>
      ) : null}

      <ModelsCard
        bench={bench}
        selected={model.key}
        onSelect={(key) => {
          setModelKey(key);
          setRunId(null);
        }}
      />
      {model.missing ? null : (
        <Recorder
          key={model.key} // a different model starts with a clean form
          model={model}
          onRecorded={(run) => {
            setModelKey(run.model);
            setRunId(run.id);
            reload();
          }}
        />
      )}
      {bench.runs.length ? (
        <Card>
          <CardHeader>
            <CardTitle>Total two-qubit gates after compiling, by iteration</CardTitle>
            <CardAction>
              <Legend series={charted} />
            </CardAction>
          </CardHeader>
          <CardContent>
            <TrendChart bench={bench} />
          </CardContent>
          <CardFooter className="text-xs text-muted-foreground">
            Lower is better. Runs are in the order they were recorded, one line per model. The Qiskit and TKET lines are their totals on the same cases.
          </CardFooter>
        </Card>
      ) : null}
      <Iterations bench={bench} model={model} runId={runId} onSelectRun={setRunId} />
    </PageContainer>
  );
}
