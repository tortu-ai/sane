// SPDX-License-Identifier: Apache-2.0
import type { MapLayer } from "@/lib/api/maps";

interface LayerTogglesProps {
  layers: MapLayer[];
  visibility: Record<string, boolean>;
  onToggle: (layerId: string, visible: boolean) => void;
}

/** One checkbox per layer to show or hide it. */
export function LayerToggles({ layers, visibility, onToggle }: LayerTogglesProps) {
  if (layers.length === 0) return null;
  return (
    <fieldset className="space-y-1 rounded-md border border-border bg-background/90 p-3 text-xs">
      <legend className="px-1 font-semibold">Layers</legend>
      {layers.map((layer) => {
        const checked = visibility[layer.id] ?? layer.visible;
        return (
          <label key={layer.id} className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              name={`layer-${layer.id}`}
              checked={checked}
              onChange={(event) => onToggle(layer.id, event.target.checked)}
            />
            <span>{layer.name}</span>
            {layer.error ? (
              <span className="text-muted-foreground" title={layer.error}>
                (may be out of date)
              </span>
            ) : null}
          </label>
        );
      })}
    </fieldset>
  );
}
