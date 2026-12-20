"use client";

import { Dot } from "@/components/charts/chart-kit";
import { DeviceNote, DeviceSelect } from "@/components/device-select";
import { Card, CardAction, CardContent, CardFooter, CardHeader, CardTitle } from "@/components/ui/card";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import type { Contender } from "@/lib/bench";
import { chance, expectedErrors, qubitsOf, useDevice } from "@/lib/fidelity";
import { fmt } from "@/lib/format";
import { cn } from "@/lib/utils";

const NUM = "text-right tabular-nums";

/**
 * What the gate counts and depths would mean on a real chip: for each
 * compiler, how many errors to expect over the whole suite, how much of that
 * comes from qubits waiting, and how many of the circuits would usually run
 * without any error.
 */
export function AccuracyTable({ contenders, caseIds }: { contenders: Contender[]; caseIds: string[] }) {
  const { devices, device, choose } = useDevice();
  if (!device) return null;

  const rows = contenders.flatMap((c) => {
    const each = caseIds.map((id) => {
      const gates = c.value(id, "two_qubit_out");
      const depth = c.value(id, "depth_out");
      return gates === null || depth === null ? null : expectedErrors(gates, depth, qubitsOf(id), device);
    });
    if (each.some((e) => e === null)) return [];
    const errors = each as NonNullable<(typeof each)[number]>[];
    const total = errors.reduce((sum, e) => sum + e.total, 0);
    const waiting = errors.reduce((sum, e) => sum + e.waiting, 0);
    const chances = errors.map((e) => Math.exp(-e.total)).sort((a, b) => a - b);
    return [
      {
        ...c,
        total,
        waitingShare: total ? waiting / total : 0,
        likely: chances.filter((p) => p >= 0.5).length,
        possible: chances.filter((p) => p >= 0.1).length,
        median: chances[Math.floor(chances.length / 2)],
      },
    ];
  });
  if (!rows.length) return null;
  const best = {
    total: Math.min(...rows.map((r) => r.total)),
    likely: Math.max(...rows.map((r) => r.likely)),
    possible: Math.max(...rows.map((r) => r.possible)),
    median: Math.max(...rows.map((r) => r.median)),
  };

  return (
    <Card>
      <CardHeader>
        <CardTitle>Estimated accuracy on a real chip</CardTitle>
        <CardAction>
          <DeviceSelect devices={devices} device={device} onChoose={choose} />
        </CardAction>
      </CardHeader>
      <CardContent flush>
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead className="pl-4">Compiler</TableHead>
              <TableHead className={NUM}>Expected errors, all circuits</TableHead>
              <TableHead className={NUM}>From waiting</TableHead>
              <TableHead className={NUM}>Usually correct</TableHead>
              <TableHead className={NUM}>Correct 1 time in 10</TableHead>
              <TableHead className={cn(NUM, "pr-4")}>Middle circuit</TableHead>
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
                <TableCell className={cn(NUM, row.total === best.total && "font-semibold")}>{fmt(Math.round(row.total))}</TableCell>
                <TableCell className={NUM}>{(row.waitingShare * 100).toFixed(0)}%</TableCell>
                <TableCell className={cn(NUM, row.likely === best.likely && "font-semibold")}>
                  {row.likely} of {caseIds.length}
                </TableCell>
                <TableCell className={cn(NUM, row.possible === best.possible && "font-semibold")}>
                  {row.possible} of {caseIds.length}
                </TableCell>
                <TableCell className={cn(NUM, "pr-4", row.median === best.median && "font-semibold")}>{chance(row.median)}</TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </CardContent>
      <CardFooter className="flex-col items-start gap-1.5 text-xs text-muted-foreground">
        <p>
          An estimate, not a measurement. Each two-qubit gate and each layer a qubit spends waiting has a small chance of an error; a circuit is counted as correct when a
          run has none. “Usually correct” is the number of circuits with a better than even chance, “Middle circuit” is the chance for the circuit in the middle of the
          range. The best figure in each column is bold.
        </p>
        <DeviceNote device={device} />
        <p>Left out: single-qubit gates, measurement errors, differences between one qubit and the next, and crosstalk.</p>
      </CardFooter>
    </Card>
  );
}
