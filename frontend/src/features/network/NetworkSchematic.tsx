// «Умная» схема: берёт сеть и расположение из NetworkContext, показывает подсказку при наведении.
import { useState } from "react";
import { useNetwork } from "./NetworkContext";
import { describe } from "./describe";
import { type Ref, SchematicView, type SchematicProps } from "./schematic/SchematicView";

type Extra = Pick<SchematicProps, "look" | "closed" | "nodeFill" | "nodeNote" | "height">;

export function NetworkSchematic({ editable = false, ...extra }: { editable?: boolean } & Extra) {
  const n = useNetwork();
  const [tip, setTip] = useState<{ ref: Ref; x: number; y: number } | null>(null);
  if (!n.network) return null;
  const d = tip ? describe(n.network, tip.ref) : null;
  return (
    <div className="schematic-wrap">
      <SchematicView
        network={n.network}
        positions={n.positions}
        selected={n.selected}
        editable={editable}
        onSelect={n.select}
        onMove={n.moveVertex}
        onHover={(ref, x, y) => setTip(ref ? { ref, x, y } : null)}
        {...extra}
      />
      {tip && d && (
        <div className="tooltip" style={{ left: tip.x + 14, top: tip.y + 14 }}>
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
    return <p className="muted">Щёлкните по элементу или аппарату на схеме, чтобы увидеть его параметры.</p>;
  const d = describe(n.network, n.selected);
  if (!d) return null;
  return (
    <div className="details">
      <h3>{d.title}</h3>
      <table>
        <tbody>
          {d.rows.map(([k, v]) => (
            <tr key={k}>
              <th>{k}</th>
              <td>{v}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
