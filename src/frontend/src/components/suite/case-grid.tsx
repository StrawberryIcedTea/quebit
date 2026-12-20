import { chipName, fmt } from "@/lib/format";
import type { SuiteCase, SuiteFamily, SuitePart } from "@/lib/types";
import { cn } from "@/lib/utils";

const SIZES = [8, 16, 32, 64];
const CHIPS = ["line", "grid", "heavyhex"];

/**
 * Every circuit of one set, as a grid: a row per circuit family (or per seed,
 * for the new random circuits) and a column per size and chip. The number in
 * a cell is how many two-qubit gates the circuit has before compiling.
 */
export function CaseGrid({
  cases,
  families,
  part,
  selected,
  onSelect,
}: {
  cases: SuiteCase[];
  families: SuiteFamily[];
  part: SuitePart;
  selected: string;
  onSelect: (id: string) => void;
}) {
  const mine = cases.filter((c) => c.part === part);
  const columns = SIZES.flatMap((qubits) => CHIPS.filter((chip) => mine.some((c) => c.qubits === qubits && c.chip === chip)).map((chip) => ({ qubits, chip })));
  const seedOf = (c: SuiteCase) => c.id.match(/seed(\d+)$/)?.[1] ?? "";
  const rows =
    part === "new_random"
      ? [...new Set(mine.map(seedOf))].map((seed) => ({ key: seed, label: `Seed ${seed}`, hint: "", match: (c: SuiteCase) => seedOf(c) === seed }))
      : families.map((f) => ({ key: f.key, label: f.label, hint: f.description, match: (c: SuiteCase) => c.family === f.key }));

  return (
    <div className="overflow-x-auto">
      <table className="w-full border-separate border-spacing-1 text-sm">
        <thead>
          <tr>
            <th />
            {SIZES.map((qubits) => {
              const span = columns.filter((c) => c.qubits === qubits).length;
              return span ? (
                <th key={qubits} colSpan={span} className="px-1 pb-0.5 text-center text-xs font-medium text-muted-foreground">
                  {qubits} qubits
                </th>
              ) : null;
            })}
          </tr>
          <tr>
            <th className="min-w-44" />
            {columns.map((c) => (
              <th key={`${c.qubits}-${c.chip}`} className="px-1 pb-1 text-center text-[0.6875rem] font-normal whitespace-nowrap text-muted-foreground">
                {chipName(c.chip)}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.key}>
              <th scope="row" className="pr-3 text-left align-middle font-medium">
                {row.label}
                {row.hint ? <span className="block max-w-64 text-xs font-normal text-muted-foreground">{row.hint}</span> : null}
              </th>
              {columns.map((column) => {
                const found = mine.find((c) => row.match(c) && c.qubits === column.qubits && c.chip === column.chip);
                if (!found) return <td key={`${column.qubits}-${column.chip}`} />;
                const active = found.id === selected;
                return (
                  <td key={found.id} className="p-0">
                    <button
                      type="button"
                      onClick={() => onSelect(found.id)}
                      aria-pressed={active}
                      title={`${found.family_label}, ${found.qubits} qubits, ${chipName(found.chip)} chip: ${fmt(found.two_qubit_in)} two-qubit gates`}
                      className={cn(
                        "h-9 w-full min-w-12 rounded-md border px-1.5 font-mono text-xs tabular-nums transition-colors outline-none focus-visible:ring-3 focus-visible:ring-ring/50",
                        active ? "border-foreground bg-foreground text-background" : "bg-muted/40 text-muted-foreground hover:bg-muted hover:text-foreground",
                      )}
                    >
                      {fmt(found.two_qubit_in)}
                    </button>
                  </td>
                );
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
