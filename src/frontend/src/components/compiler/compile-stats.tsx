import { StatCard, StatCardGrid } from "@/components/shared/stat-card";
import { Badge } from "@/components/ui/badge";
import { fmt, ratio } from "@/lib/format";
import type { CompileSummary } from "@/lib/types";

/** The four headline numbers for one compiled circuit. */
export function CompileStats({ summary }: { summary: CompileSummary }) {
  return (
    <StatCardGrid>
      <StatCard label="Two-qubit gates" value={fmt(summary.two_qubit_out)} hint={`${fmt(summary.two_qubit_in)} in the original circuit`} />
      <StatCard label="SWAPs added" value={fmt(summary.swaps_added)} hint="Each one costs 3 CX gates" />
      <StatCard label="Two-qubit depth" value={fmt(summary.depth_out)} hint={`${fmt(summary.depth_in)} in the original circuit`} />
      <StatCard label="Overhead" value={ratio(summary.two_qubit_out, summary.two_qubit_in)} hint="Two-qubit gates out ÷ in" />
    </StatCardGrid>
  );
}

/** Whether the compiled circuit fits the chip, and whether simulation agrees with the original. */
export function Checks({ summary }: { summary: CompileSummary }) {
  return (
    <div className="flex flex-wrap gap-2">
      {summary.legal ? <Badge variant="success">Fits the chip</Badge> : <Badge variant="danger">Does not fit the chip</Badge>}
      {summary.verified === true ? (
        <Badge variant="success">Same result as the original (simulated)</Badge>
      ) : summary.verified === false ? (
        <Badge variant="danger">Result differs from the original</Badge>
      ) : (
        <Badge variant="outline">Not simulated: {summary.verified_reason}</Badge>
      )}
    </div>
  );
}
