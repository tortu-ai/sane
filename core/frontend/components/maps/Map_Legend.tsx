// SPDX-License-Identifier: Apache-2.0
import type { LegendSection } from "@/lib/maps/style";

/** Legend for the layers that are switched on. Renders nothing when empty. */
export function MapLegend({ sections }: { sections: LegendSection[] }) {
  if (sections.length === 0) return null;
  return (
    <div
      aria-label="Map legend"
      className="space-y-2 rounded-md border border-border bg-background/90 p-3 text-xs"
    >
      {sections.map((section) => (
        <section key={section.layerId}>
          <h4 className="mb-1 font-semibold">{section.layerName}</h4>
          <ul className="space-y-0.5">
            {section.entries.map((entry) => (
              <li key={`${entry.label}-${entry.value ?? ""}`} className="flex items-center gap-2">
                <span
                  aria-hidden="true"
                  className="inline-block size-3 shrink-0 rounded-sm border border-black/20"
                  style={{ backgroundColor: entry.color }}
                />
                <span>{entry.label}</span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}
