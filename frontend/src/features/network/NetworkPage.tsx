// Раздел «Схема сети»: однолинейная схема, параметры выбранного элемента, сохранение расположения.
import { useProject } from "../../app/ProjectContext";
import { ErrorBox, Panel, Spinner } from "../../shared/ui";
import { NetworkProvider, useNetwork } from "./NetworkContext";
import { ElementDetails, NetworkSchematic } from "./NetworkSchematic";
import { COLORS } from "./schematic/symbols";

function Legend() {
  return (
    <div className="legend">
      <span>
        <svg width="26" height="12">
          <rect x="7" y="0" width="12" height="12" fill={COLORS.on} />
        </svg>{" "}
        выключатель (Q)
      </span>
      <span>
        <svg width="26" height="12">
          <line x1="2" y1="10" x2="20" y2="3" stroke={COLORS.on} strokeWidth="2" />
        </svg>{" "}
        разъединитель (QS)
      </span>
      <span>
        <svg width="26" height="12">
          <rect x="5" y="2" width="16" height="8" fill="#fff" stroke={COLORS.on} />
          <line x1="5" y1="6" x2="21" y2="6" stroke={COLORS.on} />
        </svg>{" "}
        предохранитель
      </span>
      <span>
        <svg width="34" height="12">
          <line x1="0" y1="6" x2="34" y2="6" stroke={COLORS.off} strokeWidth="2" strokeDasharray="7 5" />
        </svg>{" "}
        нормально разомкнутая связь (T)
      </span>
      <span>
        <svg width="26" height="12">
          <rect x="7" y="0" width="12" height="12" fill="#fff" stroke={COLORS.on} />
        </svg>{" "}
        аппарат отключён
      </span>
    </div>
  );
}

function Content() {
  const n = useNetwork();
  if (n.loading && !n.network) return <Spinner />;
  if (!n.network) return <ErrorBox error={n.error} />;
  return (
    <div className="two-col">
      <Panel
        title={`${n.network.name} — версия ${n.network.version.number}`}
        actions={
          <>
            <button
              onClick={() => void n.autoLayout()}
              title="Расставить вершины автоматически (дерево от источника)"
            >
              Автоматическая раскладка
            </button>
            <button
              className="primary"
              disabled={!n.layoutDirty || n.saving}
              onClick={() => void n.saveLayout()}
            >
              Сохранить расположение
            </button>
          </>
        }
      >
        <ErrorBox error={n.error} />
        {n.message && <div className="ok-box">{n.message}</div>}
        <p className="muted small">
          Колесо мыши — масштаб; перетаскивание фона — сдвиг схемы; перетаскивание шин, узлов и КТП —
          изменение расположения. {n.network.layout_saved ? "" : "Расположение пока автоматическое."}
        </p>
        <NetworkSchematic editable />
        <Legend />
      </Panel>
      <Panel title="Параметры элемента">
        <ElementDetails />
      </Panel>
    </div>
  );
}

export function NetworkPage() {
  const p = useProject();
  if (p.loading) return <Spinner />;
  if (p.versionId === null)
    return (
      <Panel title="Схема сети">
        <p>Нет загруженных сетей.</p>
      </Panel>
    );
  return (
    <NetworkProvider versionId={p.versionId}>
      <Content />
    </NetworkProvider>
  );
}
