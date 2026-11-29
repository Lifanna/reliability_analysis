// «Умная» схема: берёт сеть и расположение из NetworkContext, показывает подсказку при наведении.
import { useState } from "react";
import { KeyValue, Muted } from "../../shared/ui";
import { useNetwork } from "./NetworkContext";
import { describe } from "./describe";
import { type Ref, SchematicView, type SchematicProps } from "./schematic/SchematicView";

type Extra = Pick<SchematicProps, "look" | "closed" | "nodeFill" | "nodeNote" | "branchNote" | "height">;

export function NetworkSchematic({
  editable = false,
  onSelect,
  ...extra
}: { editable?: boolean; onSelect?: (ref: Ref | null) => void } & Extra) {
  const n = useNetwork();
  const [tip, setTip] = useState<{ ref: Ref; x: number; y: number } | null>(null);
  if (!n.network) return null;
  const d = tip ? describe(n.network, tip.ref) : null;
  return (
    <div className="relative">
      <SchematicView
        network={n.network}
        positions={n.positions}
        selected={n.selected}
        editable={editable}
        onSelect={(r) => {
          n.select(r);
          onSelect?.(r);
        }}
        onMove={n.moveVertex}
        onHover={(ref, x, y) => setTip(ref ? { ref, x, y } : null)}
        {...extra}
      />
      {tip && d && (
        <div
          className="pointer-events-none fixed z-50 max-w-[380px] rounded border border-gray-300 bg-white px-2.5 py-1.5 text-xs shadow-lg"
          style={{ left: tip.x + 14, top: tip.y + 14 }}
        >
          <b>{d.title}</b>
          {d.rows.slice(0, 6).map(([k, v]) => (
            <div key={k}>
              {k}: {v}
            </div>
          ))}
        </div>
      )}
    </div>
  );
}

export function ElementDetails() {
  const n = useNetwork();
  if (!n.network) return null;
  if (!n.selected)
    return <Muted>Щёлкните по элементу или аппарату на схеме, чтобы увидеть его параметры.</Muted>;
  const d = describe(n.network, n.selected);
  if (!d) return null;
  return (
    <div>
      <h3 className="mb-2 text-[15px] font-semibold">{d.title}</h3>
      <KeyValue rows={d.rows} />
    </div>
  );
}
