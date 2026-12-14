"use client";

import * as React from "react";

import { useCompiler } from "@/components/compiler-provider";
import { Input } from "@/components/ui/input";
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { SHAPES } from "@/lib/format";
import { PRESETS } from "@/lib/presets";
import type { ChipShape } from "@/lib/types";
import { cn } from "@/lib/utils";

export function Field({ label, className, children }: { label: string; className?: string; children: React.ReactNode }) {
  return (
    <label className={cn("flex min-w-0 flex-col gap-1.5 text-xs font-medium text-muted-foreground", className)}>
      {label}
      {children}
    </label>
  );
}

/** A number box that only reports its value when the user is done typing (Enter or leaving the box).
 * Give it `key={value}` so a value changed from outside replaces what was typed. */
function NumberField({ label, value, min, max, onCommit }: { label: string; value: number; min: number; max: number; onCommit: (value: number) => void }) {
  const [draft, setDraft] = React.useState(String(value));
  const commit = () => {
    const number = Math.round(Number(draft));
    if (Number.isFinite(number) && number >= min && number !== value) onCommit(number);
    else setDraft(String(value));
  };
  return (
    <Field label={label} className="w-28">
      <Input
        type="number"
        min={min}
        max={max}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
        onBlur={commit}
        onKeyDown={(event) => {
          if (event.key === "Enter") commit();
        }}
        className="text-foreground"
      />
    </Field>
  );
}

/** Model, example and chip pickers. Shared by the Pipeline and Routing pages. */
export function SourceControls({ className }: { className?: string }) {
  const { model, models, preset, chip, setModel, setPreset, setShape, setChipSize } = useCompiler();
  const list = models ?? [{ key: model, name: model, description: "" }];
  const current = list.find((m) => m.key === model);

  return (
    <div className={cn("flex flex-col gap-4", className)}>
      <Field label="Model">
        <Select value={model} onValueChange={setModel}>
          <SelectTrigger className="w-full text-foreground" aria-label="Model">
            <SelectValue />
          </SelectTrigger>
          <SelectContent>
            {list.map((m) => (
              <SelectItem key={m.key} value={m.key}>
                {m.name}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
        {current?.description ? <span className="font-normal">{current.description}</span> : null}
      </Field>
      <Field label="Example">
        <Select value={preset} onValueChange={setPreset}>
          <SelectTrigger className="w-full text-foreground" aria-label="Example">
            <SelectValue placeholder="Custom circuit" />
          </SelectTrigger>
          <SelectContent>
            {PRESETS.map((p) => (
              <SelectItem key={p.key} value={p.key}>
                {p.label}
              </SelectItem>
            ))}
          </SelectContent>
        </Select>
      </Field>
      <div className="flex flex-wrap items-end gap-3">
        <Field label="Chip shape" className="min-w-40 flex-1">
          <Select value={chip.shape} onValueChange={(value) => setShape(value as ChipShape)}>
            <SelectTrigger className="w-full text-foreground" aria-label="Chip shape">
              <SelectValue />
            </SelectTrigger>
            <SelectContent>
              {(Object.keys(SHAPES) as ChipShape[]).map((shape) => (
                <SelectItem key={shape} value={shape}>
                  {SHAPES[shape]}
                </SelectItem>
              ))}
            </SelectContent>
          </Select>
        </Field>
        {"n" in chip ? (
          <NumberField key={chip.n} label="Qubits" value={chip.n} min={2} max={128} onCommit={(value) => setChipSize("n", value)} />
        ) : (
          <>
            <NumberField key={`rows-${chip.rows}`} label="Rows" value={chip.rows} min={1} max={16} onCommit={(value) => setChipSize("rows", value)} />
            <NumberField
              key={`cols-${chip.cols}`}
              label={chip.shape === "grid" ? "Columns" : "Qubits per row"}
              value={chip.cols}
              min={chip.shape === "grid" ? 1 : 2}
              max={32}
              onCommit={(value) => setChipSize("cols", value)}
            />
          </>
        )}
      </div>
    </div>
  );
}
