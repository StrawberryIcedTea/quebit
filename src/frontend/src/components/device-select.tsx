"use client";

import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import type { Device } from "@/lib/types";

/** Chooses which real chip the accuracy estimates are for. */
export function DeviceSelect({ devices, device, onChoose }: { devices: Device[]; device: Device; onChoose: (key: string) => void }) {
  return (
    <Select value={device.key} onValueChange={onChoose}>
      <SelectTrigger size="sm" className="text-foreground" aria-label="Chip to estimate for">
        <SelectValue />
      </SelectTrigger>
      <SelectContent>
        {devices.map((d) => (
          <SelectItem key={d.key} value={d.key}>
            {d.name}
          </SelectItem>
        ))}
      </SelectContent>
    </Select>
  );
}

/** The chosen chip's figures in one line, and where they come from. */
export function DeviceNote({ device }: { device: Device }) {
  const percent = (value: number, digits: number) => `${(value * 100).toFixed(digits)}%`;
  return (
    <p>
      <b className="font-medium text-foreground">{device.name}:</b> a two-qubit gate fails {percent(device.two_qubit_error, 2)} of the time, and a qubit left waiting
      for one layer ({device.layer_ns} ns) is disturbed {percent(device.idle_error_per_layer, 3)} of the time. {device.source}
    </p>
  );
}
