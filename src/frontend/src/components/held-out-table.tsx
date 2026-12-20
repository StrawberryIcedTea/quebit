import { Dot } from "@/components/charts/chart-kit";
import { Code, Empty } from "@/components/shared/notice";
import { Card, CardAction, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { TOOL_SERIES, type Bench } from "@/lib/bench";
import { fmt, ratio } from "@/lib/format";
import type { HeldOut, HeldOutResult } from "@/lib/types";
import { cn } from "@/lib/utils";

const NUM = "text-right tabular-nums";

type Row = { key: string; name: string; color: string; result: HeldOutResult };

/**
 * Every compiler on the held-out circuits: the suite with its qubit numbers
 * scrambled, and random circuits from seeds the suite does not use. Nothing
 * was tuned on these, so this is the table that says whether a gain is real.
 */
export function HeldOutTable({ bench, heldOut }: { bench: Bench; heldOut: HeldOut | null }) {
  const rows: Row[] = [];
  for (const model of bench.models) {
    const result = heldOut?.models[model.key];
    if (result) rows.push({ key: model.key, name: model.name, color: model.color, result });
  }
  for (const tool of TOOL_SERIES) {
    const result = heldOut?.tools[tool.key];
    if (result) rows.push({ ...tool, result });
  }
  const title = <CardTitle>Circuits nothing was tuned on</CardTitle>;

  if (!rows.length) {
    return (
      <Card>
        <CardHeader>{title}</CardHeader>
        <Empty>
          No held-out results yet. Run <Code>uv run quebit-bench --model mixed --held-out</Code> for a model and{" "}
          <Code>uv run --group baselines quebit-baselines --held-out</Code> for Qiskit and TKET.
        </Empty>
      </Card>
    );
  }

  const input = heldOut?.two_qubit_in?.all;
  const qiskit = heldOut?.tools.qiskit?.totals.all;
  const fewest = Math.min(...rows.map((r) => r.result.totals.all.two_qubit_out));
  const shallowest = Math.min(...rows.map((r) => r.result.totals.all.depth_out));
  const missing = bench.models.filter((m) => !m.missing && !heldOut?.models[m.key]).map((m) => m.key);

  return (
    <Card>
      <CardHeader>
        {title}
        <CardAction className="text-xs text-muted-foreground">Two-qubit gates. The lowest total and the lowest depth are bold</CardAction>
      </CardHeader>
      <CardContent flush>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Compiler</TableHead>
              <TableHead className={NUM}>Scrambled suite</TableHead>
              <TableHead className={NUM}>New random</TableHead>
              <TableHead className={NUM}>Total</TableHead>
              <TableHead className={NUM}>× input</TableHead>
              <TableHead className={NUM}>Against Qiskit</TableHead>
              <TableHead className={cn(NUM, "pr-4")}>Depth</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {rows.map(({ key, name, color, result }) => {
              const all = result.totals.all;
              return (
                <TableRow key={key}>
                  <TableCell className="pl-4">
                    <span className="flex items-center gap-2">
                      <Dot color={color} />
                      {name}
                    </span>
                  </TableCell>
                  <TableCell className={NUM}>{fmt(result.totals.scrambled.two_qubit_out)}</TableCell>
                  <TableCell className={NUM}>{fmt(result.totals.new_random.two_qubit_out)}</TableCell>
                  <TableCell className={cn(NUM, all.two_qubit_out === fewest && "font-semibold")}>{fmt(all.two_qubit_out)}</TableCell>
                  <TableCell className={NUM}>{ratio(all.two_qubit_out, input)}</TableCell>
                  <TableCell className={NUM}>{key === "qiskit" ? "–" : ratio(all.two_qubit_out, qiskit?.two_qubit_out)}</TableCell>
                  <TableCell className={cn(NUM, "pr-4", all.depth_out === shallowest && "font-semibold")}>{fmt(all.depth_out)}</TableCell>
                </TableRow>
              );
            })}
          </TableBody>
        </Table>
      </CardContent>
      <CardFooter className="flex-col items-start gap-1 text-xs text-muted-foreground">
        <p>
          The models’ settings were chosen by looking at the main suite, which can flatter them. These 121 circuits were never used for that: the 66 suite circuits
          with their qubit numbers scrambled, and 55 random circuits from new seeds. Lower is better.
        </p>
        {missing.length ? (
          <p>
            Not run here yet: {missing.join(", ")}. Use <Code>uv run quebit-bench --model {missing[0]} --held-out</Code>.
          </p>
        ) : null}
      </CardFooter>
    </Card>
  );
}
