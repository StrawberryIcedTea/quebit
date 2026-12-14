"use client";

import { Checks, CompileStats } from "@/components/compiler/compile-stats";
import { CircuitDiagram, DIAGRAM_LIMIT } from "@/components/compiler/circuit-diagram";
import { Field, SourceControls } from "@/components/compiler/source-controls";
import { useCompiler } from "@/components/compiler-provider";
import { PageContainer } from "@/components/layout/page-container";
import { PageHeader } from "@/components/layout/page-header";
import { Code, Empty, ErrorNotice } from "@/components/shared/notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardFooter, CardHeader, CardTab, CardTabs, CardTitle } from "@/components/ui/card";
import { Tabs } from "@/components/ui/tabs";
import { Textarea } from "@/components/ui/textarea";
import { fmt, gateText } from "@/lib/format";
import { cn } from "@/lib/utils";

export default function CompilerPage() {
  const { text, setText, compile, busy, error, result, stage, setStage } = useCompiler();
  const current = result?.stages[Math.min(stage, (result?.stages.length ?? 1) - 1)];
  const added = result && stage === result.routed_stage ? result.trace.steps.map((s) => s.inserted) : null;

  return (
    <PageContainer>
      <PageHeader
        title="Compiler pipeline"
        description="Pick a model, write a circuit, choose a chip, and see what each pass of that model does to it. The numbers on the tabs are two-qubit gate counts."
      />
      <div className="grid items-start gap-4 md:gap-6 xl:grid-cols-[22rem_minmax(0,1fr)]">
        <Card>
          <CardHeader>
            <CardTitle>Circuit and chip</CardTitle>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <SourceControls />
            <Field label="Circuit, one gate per line">
              <Textarea
                rows={12}
                spellCheck={false}
                value={text}
                onChange={(event) => setText(event.target.value)}
                onKeyDown={(event) => {
                  if (event.key === "Enter" && (event.ctrlKey || event.metaKey)) compile();
                }}
                className="min-h-56 font-mono text-[0.8125rem] leading-relaxed text-foreground"
              />
            </Field>
            {error ? <ErrorNotice>{error}</ErrorNotice> : null}
            <Button onClick={compile} disabled={busy}>
              {busy ? "Compiling…" : "Compile"}
            </Button>
          </CardContent>
          <CardFooter className="block text-xs text-muted-foreground">
            Gates: <Code>h x y z s t</Code> on one qubit, <Code>cx cz swap</Code> on two. Lines starting with <Code>#</Code> are comments.
          </CardFooter>
        </Card>

        <div className="flex min-w-0 flex-col gap-4 md:gap-6">
          {!result || !current ? (
            <Card>
              <Empty>{busy ? "Compiling…" : "Compile a circuit to see each stage of the pipeline."}</Empty>
            </Card>
          ) : (
            <>
              <CompileStats summary={result.summary} />
              <Tabs value={String(stage)} onValueChange={(value) => setStage(Number(value))} className="gap-0">
                <Card>
                  <CardHeader className="overflow-x-auto">
                    <CardTabs>
                      {result.stages.map((s, i) => (
                        <CardTab key={i} value={String(i)}>
                          {i + 1}. {s.name}
                          <span className="rounded-full bg-muted px-1.5 font-mono text-[0.6875rem] font-medium text-muted-foreground tabular-nums">{s.two_qubit}</span>
                        </CardTab>
                      ))}
                    </CardTabs>
                  </CardHeader>
                  <CardContent className="flex flex-col gap-4">
                    <p className="text-sm text-muted-foreground">
                      {current.note} {current.space === "program" ? "Wires are program qubits." : "Wires are physical qubits."} {fmt(current.gates.length)} gates,{" "}
                      {fmt(current.two_qubit)} of them two-qubit.
                    </p>
                    <div className="overflow-x-auto pb-1">
                      <CircuitDiagram gates={current.gates} wires={result.chip.n} prefix={current.space === "program" ? "q" : "p"} added={added} />
                    </div>
                    <div className="flex max-h-40 flex-wrap gap-1.5 overflow-y-auto">
                      {current.gates.slice(0, DIAGRAM_LIMIT).map((gate, i) => (
                        <span
                          key={i}
                          className={cn(
                            "rounded-md border px-1.5 py-0.5 font-mono text-[0.6875rem]",
                            added?.[i] ? "border-warning/40 bg-warning/10" : "bg-muted/50 text-muted-foreground",
                          )}
                        >
                          {gateText(gate)}
                        </span>
                      ))}
                    </div>
                  </CardContent>
                  <CardFooter>
                    <Checks summary={result.summary} />
                  </CardFooter>
                </Card>
              </Tabs>
            </>
          )}
        </div>
      </div>
    </PageContainer>
  );
}
