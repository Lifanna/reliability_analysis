// Раздел «Схема сети»: однолинейная схема, параметры выбранного элемента, сохранение расположения.
import { useProject } from "../../app/ProjectContext";
import { Button, ErrorBox, Muted, OkBox, Panel, Spinner } from "../../shared/ui";
import { NetworkProvider, useNetwork } from "./NetworkContext";
import { ElementDetails, NetworkSchematic } from "./NetworkSchematic";
import { Legend } from "./schematic/Legend";

function Content() {
  const n = useNetwork();
  if (n.loading && !n.network) return <Spinner />;
  if (!n.network) return <ErrorBox error={n.error} />;
  return (
    <div className="grid grid-cols-[minmax(0,1fr)_330px] items-start gap-3.5">
      <Panel
        title={`${n.network.name} — версия ${n.network.version.number}`}
        actions={
          <>
            <Button
              onClick={() => void n.autoLayout()}
              title="Расставить вершины автоматически (дерево от источника)"
            >
              Автоматическая раскладка
            </Button>
            <Button
              variant="primary"
              disabled={!n.layoutDirty || n.saving}
              onClick={() => void n.saveLayout()}
            >
              Сохранить расположение
            </Button>
          </>
        }
      >
        <ErrorBox error={n.error} />
        <OkBox text={n.message} />
        <Muted small>
          Колесо мыши — масштаб; перетаскивание фона — сдвиг схемы; перетаскивание шин, узлов и КТП —
          изменение расположения. {n.network.layout_saved ? "" : "Расположение пока автоматическое."}
        </Muted>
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
