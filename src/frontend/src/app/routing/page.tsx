"use client";

import * as React from "react";
import Link from "next/link";

import { ChipView } from "@/components/compiler/chip-view";
import { CompileStats } from "@/components/compiler/compile-stats";
import { SourceControls } from "@/components/compiler/source-controls";
import { useCompiler } from "@/components/compiler-provider";
import { PageContainer } from "@/components/layout/page-container";
import { PageHeader } from "@/components/layout/page-header";
import { Empty, ErrorNotice } from "@/components/shared/notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Slider } from "@/components/ui/slider";
import { chipLabel, fmt, gateText } from "@/lib/format";
import type { CompileResult, TraceStep } from "@/lib/types";
import { cn } from "@/lib/utils";

/** Long step lists are cut off here; the slider and Play still cover every step. */
const STEP_LIST_LIMIT = 1500;
const PLAY_INTERVAL_MS = 800;

function Narration({ step, start }: { step: TraceStep | null; start: number[] }) {
  if (!step) {
    const identity = start.every((physical, q) => physical === q);
    return (
      <>
        Start.{" "}
        {identity
          ? "Every program qubit q sits on the physical qubit p with the same number."
          : "Each program qubit q sits on the physical qubit p this model chose for it."}{" "}
        Press Next or Play to watch the router work.
      </>
    );
  }
  const where = step.qubits.map((p) => `p${p}`).join(" and ");
  if (step.inserted) {
    return (
      <>
        <b className="font-semibold">SWAP on {where}.</b> The router added this for “{step.serves}”, to bring qubits that need to interact closer together. It costs 3 CX gates.
      </>
    );
  }
  return (
    <>
      <b className="font-semibold">
        “{step.serves}” runs on {where}.
      </b>{" "}
      {step.qubits.length === 2 ? "Those two physical qubits are connected, so the gate can run." : "Single-qubit gates never need routing."}
    </>
  );
}

function Legend() {
  const item = (swatch: string, label: string) => (
    <span className="inline-flex items-center gap-1.5">
      <i className={cn("inline-block shrink-0", swatch)} />
      {label}
    </span>
  );
  return (
    <div className="flex flex-wrap gap-x-4 gap-y-1.5 text-xs text-muted-foreground">
      {item("size-2.5 rounded-full bg-primary", "Program qubit in use")}
      {item("size-2.5 rounded-full bg-muted ring-1 ring-border", "Unused")}
      {item("h-1 w-3.5 rounded-sm bg-info", "Gate running")}
      {item("h-1 w-3.5 rounded-sm bg-warning", "SWAP added")}
    </div>
  );
}

function Router({ result }: { result: CompileResult }) {
  const { step, setStep } = useCompiler();
  const steps = result.trace.steps;
  const at = Math.max(0, Math.min(step, steps.length));
  const active = at ? steps[at - 1] : null;
  const placement = active ? active.placement : result.trace.start;
  const used = React.useMemo(() => new Set(result.stages[0].gates.flatMap((g) => g.qubits)), [result]);

  // Playback belongs to one compiled circuit, so a new circuit is never "playing".
  const [playingFor, setPlayingFor] = React.useState<CompileResult | null>(null);
  const playing = playingFor === result;
  const setPlaying = React.useCallback((on: boolean) => setPlayingFor(on ? result : null), [result]);
  React.useEffect(() => {
    if (!playing) return;
    const timer = setInterval(() => {
      setStep((current) => {
        if (current >= steps.length) {
          setPlaying(false);
          return current;
        }
        return current + 1;
      });
    }, PLAY_INTERVAL_MS);
    return () => clearInterval(timer);
  }, [playing, steps.length, setStep, setPlaying]);

  const go = (next: number) => {
    setPlaying(false);
    setStep(Math.max(0, Math.min(next, steps.length)));
  };

  // Keep the current step visible in the list without scrolling the whole page.
  const list = React.useRef<HTMLDivElement>(null);
  React.useEffect(() => {
    const box = list.current;
    const row = box?.querySelector<HTMLElement>(`[data-step="${at}"]`);
    if (!box || !row) return;
    if (row.offsetTop < box.scrollTop || row.offsetTop + row.offsetHeight > box.scrollTop + box.clientHeight) {
      box.scrollTop = row.offsetTop - box.clientHeight / 2;
    }
  }, [at]);

  const rowClass = (index: number) =>
    cn(
      "flex w-full items-center gap-3 border-b px-4 py-1.5 text-left text-sm outline-none last:border-b-0 hover:bg-muted/50 focus-visible:bg-muted/50",
      index === at && "bg-muted",
    );

  return (
    <div className="grid items-start gap-4 md:gap-6 xl:grid-cols-[minmax(0,1fr)_21rem]">
      <Card>
        <CardHeader>
          <CardTitle>Chip</CardTitle>
          <CardAction className="text-xs text-muted-foreground">{chipLabel(result.chip)}</CardAction>
        </CardHeader>
        <CardContent className="flex flex-col gap-4">
          <div className="overflow-auto">
            <ChipView chip={result.chip} placement={placement} active={active} used={used} />
          </div>
          <Legend />
          <div className="flex flex-wrap items-center gap-2">
            <Button variant="outline" onClick={() => go(at - 1)}>
              Back
            </Button>
            <Button
              onClick={() => {
                if (!playing && at >= steps.length) setStep(0);
                setPlaying(!playing);
              }}
            >
              {playing ? "Pause" : "Play"}
            </Button>
            <Button variant="outline" onClick={() => go(at + 1)}>
              Next
            </Button>
            <Slider aria-label="Step" min={0} max={Math.max(1, steps.length)} value={[at]} onValueChange={([value]) => go(value)} className="min-w-32 flex-1" />
            <span className="text-xs text-muted-foreground tabular-nums">
              Step {at} of {steps.length}
            </span>
          </div>
          <p aria-live="polite" className="rounded-lg bg-muted/50 px-3 py-2 text-sm">
            <Narration step={active} start={result.trace.start} />
          </p>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Router output</CardTitle>
          <CardAction className="text-xs text-muted-foreground">{fmt(steps.length)} steps</CardAction>
        </CardHeader>
        <CardContent flush>
          <div ref={list} className="relative max-h-[30rem] overflow-y-auto">
            <button type="button" data-step={0} aria-current={at === 0 ? "step" : undefined} onClick={() => go(0)} className={rowClass(0)}>
              <span className="w-8 shrink-0 font-mono text-xs text-muted-foreground tabular-nums">0</span>
              <Badge variant="outline">Start</Badge>
              <span className="truncate text-muted-foreground">Starting placement</span>
            </button>
            {steps.slice(0, STEP_LIST_LIMIT).map((s, i) => (
              <button type="button" key={i} data-step={i + 1} aria-current={at === i + 1 ? "step" : undefined} onClick={() => go(i + 1)} className={rowClass(i + 1)}>
                <span className="w-8 shrink-0 font-mono text-xs text-muted-foreground tabular-nums">{i + 1}</span>
                {s.inserted ? <Badge variant="warning">SWAP</Badge> : <Badge variant="info">Gate</Badge>}
                <span className="flex min-w-0 flex-1 items-baseline justify-between gap-2">
                  <span className="font-mono text-xs">{gateText(s)}</span>
                  {s.inserted ? <span className="truncate text-xs text-muted-foreground">for {s.serves}</span> : null}
                </span>
              </button>
            ))}
            {steps.length > STEP_LIST_LIMIT ? (
              <p className="px-4 py-3 text-xs text-muted-foreground">
                Listing the first {fmt(STEP_LIST_LIMIT)} of {fmt(steps.length)} steps. The slider and Play still cover all of them.
              </p>
            ) : null}
          </div>
        </CardContent>
      </Card>
    </div>
  );
}

export default function RoutingPage() {
  const { result, error, busy } = useCompiler();
  return (
    <PageContainer>
      <PageHeader
        title="Routing"
        description="Step through the router’s decisions. Dark discs are program qubits; the rings they sit on are physical qubits. A SWAP moves two discs along a connection."
      />
      <Card>
        <CardContent className="flex flex-col gap-4">
          <SourceControls className="lg:grid lg:grid-cols-3 lg:items-start" />
          {error ? <ErrorNotice>{error}</ErrorNotice> : null}
          <p className="text-xs text-muted-foreground">
            To change the gates themselves, edit the circuit on the{" "}
            <Link href="/compiler" className="underline underline-offset-2">
              Pipeline
            </Link>{" "}
            page.
          </p>
        </CardContent>
      </Card>
      {result ? (
        <>
          <CompileStats summary={result.summary} />
          <Router result={result} />
        </>
      ) : (
        <Card>
          <Empty>{busy ? "Compiling…" : "Nothing compiled yet."}</Empty>
        </Card>
      )}
    </PageContainer>
  );
}
