// Раздел «Исходные данные»: таблицы сети (правка — новой версией) и загрузка своих CSV/TOML.
import { useState } from "react";
import { api } from "../../api/client";
import type {
  ElementData,
  LoadPoint,
  Network,
  NetworkIn,
  SwitchData,
  TypeReliability,
} from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { type Column, EditableTable } from "../../shared/EditableTable";
import { Button, ErrorBox, Muted, OkBox, Panel, Spinner, Tabs } from "../../shared/ui";
import { NetworkProvider, useNetwork } from "./NetworkContext";

type Tab = "elements" | "switches" | "loads" | "types" | "import";

const ELEMENT_COLS: Column<ElementData>[] = [
  { key: "id", label: "№", kind: "int", width: 50 },
  { key: "name", label: "Название", kind: "text", width: 220 },
  {
    key: "kind",
    label: "Тип",
    kind: "select",
    options: [
      { value: "ext_grid", label: "источник" },
      { value: "bus", label: "шины" },
      { value: "trafo", label: "трансформатор" },
      { value: "line", label: "ВЛ" },
      { value: "load_node", label: "КТП" },
    ],
  },
  { key: "from_vertex", label: "Начало", kind: "int", width: 55 },
  { key: "to_vertex", label: "Конец", kind: "int", width: 55 },
  { key: "normally_closed", label: "Норм. включён", kind: "bool" },
  { key: "length_km", label: "L, км", kind: "num", width: 60 },
  { key: "vn_kv", label: "Uном, кВ", kind: "num", width: 60 },
  {
    key: "bus",
    label: "Шины источника",
    kind: "int",
    width: 55,
    hint: "для источника — к каким шинам присоединён",
  },
  { key: "wire", label: "Провод", kind: "text", width: 90 },
  { key: "r0_ohm_km", label: "r₀, Ом/км", kind: "num", width: 60 },
  { key: "x0_ohm_km", label: "x₀, Ом/км", kind: "num", width: 60 },
  { key: "i_max_a", label: "Iдоп, А", kind: "num", width: 60 },
  { key: "sn_mva", label: "Sном, МВ·А", kind: "num", width: 60 },
  {
    key: "own_lam_per_year",
    label: "λ инд., 1/год",
    kind: "num",
    width: 70,
    hint: "пусто — по типу оборудования",
  },
  { key: "own_t_repair_h", label: "r инд., ч", kind: "num", width: 60, hint: "пусто — по типу оборудования" },
];

const SWITCH_COLS: Column<SwitchData>[] = [
  { key: "id", label: "№", kind: "int", width: 50 },
  { key: "name", label: "Название", kind: "text", width: 170 },
  {
    key: "kind",
    label: "Вид",
    kind: "select",
    options: [
      { value: "breaker", label: "выключатель Q" },
      { value: "recloser", label: "реклоузер" },
      { value: "fuse", label: "предохранитель" },
      { value: "disconnector", label: "разъединитель QS" },
      { value: "tie", label: "перемычка T" },
    ],
  },
  { key: "vertex", label: "У вершины", kind: "int", width: 60 },
  {
    key: "place",
    label: "Место",
    kind: "select",
    options: [
      { value: "branch_end", label: "конец ветви" },
      { value: "bus_coupler", label: "между шинами" },
      { value: "load_tap", label: "перед КТП" },
    ],
  },
  { key: "element", label: "Элемент / шины", kind: "int", width: 60 },
  { key: "normally_closed", label: "Норм. включён", kind: "bool" },
  { key: "abr", label: "АВР", kind: "bool" },
  {
    key: "own_lam_per_year",
    label: "λ инд., 1/год",
    kind: "num",
    width: 70,
    hint: "пусто — по типу (только выключатели)",
  },
  { key: "own_t_repair_h", label: "r инд., ч", kind: "num", width: 60 },
  {
    key: "t_switch_h",
    label: "τ собств., ч",
    kind: "num",
    width: 60,
    hint: "собственное время переключения (пусто — τ из параметров)",
  },
];

const LOAD_COLS: Column<LoadPoint>[] = [
  { key: "element", label: "Узел (№ КТП)", kind: "int", width: 60 },
  { key: "feeder", label: "Фидер", kind: "text", width: 90 },
  {
    key: "group",
    label: "Группа графика",
    kind: "select",
    options: [
      { value: "быт", label: "бытовые" },
      { value: "кб", label: "коммунально-бытовые" },
      { value: "сх", label: "с/х и производств." },
    ],
  },
  { key: "customer_type", label: "Потребители", kind: "text", width: 180 },
  { key: "customers", label: "Число потребителей", kind: "int", width: 70 },
  { key: "p_avg_mw", label: "Pср, МВт", kind: "num", width: 60 },
  { key: "p_peak_mw", label: "Pmax, МВт", kind: "num", width: 60 },
];

const TYPE_COLS: Column<TypeReliability>[] = [
  {
    key: "kind",
    label: "Тип оборудования",
    kind: "text",
    width: 160,
    hint: "line — λ на 1 км; breaker_10kv, breaker_110kv — выключатели",
  },
  { key: "lam_per_year", label: "λ, 1/год (ВЛ — на 1 км)", kind: "num", width: 80 },
  { key: "t_repair_h", label: "Среднее время восстановления, ч", kind: "num", width: 80 },
];

function toInput(net: Network): NetworkIn {
  const strip = <T extends object>(o: T, keys: string[]) =>
    Object.fromEntries(Object.entries(o).filter(([k]) => !keys.includes(k))) as never;
  return {
    label: "изменено в интерфейсе",
    name: net.name,
    source_vertex: net.source_vertex,
    elements: net.elements.map((e) => strip(e, ["lam_per_year", "t_repair_h"])),
    switches: net.switches.map((s) => strip(s, ["lam_per_year", "t_repair_h"])),
    load_points: net.load_points.map((x) => ({ ...x })),
    type_reliability: net.type_reliability.map((x) => ({ ...x })),
  };
}

function Tables() {
  const n = useNetwork();
  if (!n.network) return n.loading ? <Spinner /> : <ErrorBox error={n.error} />;
  // при загрузке другой версии черновик создаётся заново (новый ключ)
  return <TablesEditor key={n.network.version.id} network={n.network} />;
}

function TablesEditor({ network }: { network: Network }) {
  const n = useNetwork();
  const p = useProject();
  const [tab, setTab] = useState<Tab>("elements");
  const [draft, setDraft] = useState<NetworkIn>(() => toInput(network));
  const [dirty, setDirty] = useState(false);

  const upd = <K extends "elements" | "switches" | "load_points" | "type_reliability">(
    key: K,
    rows: NetworkIn[K],
  ) => {
    setDraft({ ...draft, [key]: rows });
    setDirty(true);
  };
  const save = async () => {
    const id = await n.saveNetwork(draft);
    if (id !== null) await p.reload({ versionId: id });
  };
  const nextId = (xs: { id: number }[]) => Math.max(0, ...xs.map((x) => x.id)) + 1;

  return (
    <Panel
      title={`Исходные данные: ${network.name}, версия ${network.version.number}`}
      actions={
        <>
          <label>
            Подпись версии{" "}
            <input
              value={draft.label}
              onChange={(e) => setDraft({ ...draft, label: e.target.value })}
              style={{ width: 200 }}
            />
          </label>
          <Button variant="primary" disabled={!dirty || n.saving} onClick={() => void save()}>
            Сохранить как новую версию
          </Button>
        </>
      }
    >
      <ErrorBox error={n.error} />
      <OkBox text={n.message} />
      <Muted small>
        Исходная версия не меняется: правка сохраняется новой версией сети, расчёты по старой версии остаются.
        Источник питания — вершина {draft.source_vertex}.
      </Muted>
      <Tabs
        tabs={[
          { id: "elements", label: `Элементы (${draft.elements.length})` },
          { id: "switches", label: `Коммутационные аппараты (${draft.switches.length})` },
          { id: "loads", label: `Узлы нагрузки (${draft.load_points.length})` },
          { id: "types", label: "Надёжность по типам" },
          { id: "import", label: "Загрузка из файлов" },
        ]}
        value={tab}
        onChange={setTab}
      />
      {tab === "elements" && (
        <>
          <EditableTable
            rows={draft.elements}
            columns={ELEMENT_COLS}
            rowKey={(r, i) => `${r.id}-${i}`}
            onChange={(i, r) =>
              upd(
                "elements",
                draft.elements.map((x, j) => (j === i ? r : x)),
              )
            }
            onDelete={(i) =>
              upd(
                "elements",
                draft.elements.filter((_, j) => j !== i),
              )
            }
          />
          <Button
            onClick={() =>
              upd("elements", [
                ...draft.elements,
                {
                  id: nextId(draft.elements),
                  name: "Новая ВЛ",
                  kind: "line",
                  normally_closed: true,
                  voltage_boost_pu: 0,
                },
              ])
            }
          >
            Добавить элемент
          </Button>
        </>
      )}
      {tab === "switches" && (
        <>
          <EditableTable
            rows={draft.switches}
            columns={SWITCH_COLS}
            rowKey={(r, i) => `${r.id}-${i}`}
            onChange={(i, r) =>
              upd(
                "switches",
                draft.switches.map((x, j) => (j === i ? r : x)),
              )
            }
            onDelete={(i) =>
              upd(
                "switches",
                draft.switches.filter((_, j) => j !== i),
              )
            }
          />
          <Button
            onClick={() =>
              upd("switches", [
                ...draft.switches,
                {
                  id: nextId(draft.switches),
                  name: "Новый аппарат",
                  kind: "disconnector",
                  vertex: 0,
                  place: "branch_end",
                  element: 0,
                  normally_closed: true,
                  abr: false,
                  q_stuck: 0,
                },
              ])
            }
          >
            Добавить аппарат
          </Button>
        </>
      )}
      {tab === "loads" && (
        <EditableTable
          rows={draft.load_points}
          columns={LOAD_COLS}
          rowKey={(r, i) => `${r.element}-${i}`}
          onChange={(i, r) =>
            upd(
              "load_points",
              draft.load_points.map((x, j) => (j === i ? r : x)),
            )
          }
        />
      )}
      {tab === "types" && (
        <>
          <EditableTable
            rows={draft.type_reliability}
            columns={TYPE_COLS}
            rowKey={(r, i) => `${r.kind}-${i}`}
            onChange={(i, r) =>
              upd(
                "type_reliability",
                draft.type_reliability.map((x, j) => (j === i ? r : x)),
              )
            }
            onDelete={(i) =>
              upd(
                "type_reliability",
                draft.type_reliability.filter((_, j) => j !== i),
              )
            }
          />
          <Button
            onClick={() =>
              upd("type_reliability", [
                ...draft.type_reliability,
                { kind: "новый_тип", lam_per_year: 0, t_repair_h: 1 },
              ])
            }
          >
            Добавить тип
          </Button>
        </>
      )}
      {tab === "import" && <ImportPanel />}
    </Panel>
  );
}

function ImportPanel() {
  const p = useProject();
  const [name, setName] = useState("");
  const [files, setFiles] = useState<File[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  const go = async () => {
    setBusy(true);
    setError(null);
    try {
      const v = await api.importFiles(name.trim(), files);
      setDone(`Загружено: «${name}», версия ${v.number}`);
      await p.reload({ projectId: v.project_id, versionId: v.id });
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <div className="space-y-2">
      <p>
        Файлы в формате исходных данных диссертации (разделитель «;»):{" "}
        <code className="rounded-sm bg-gray-100 px-1">elements.csv</code> (обязательно),{" "}
        <code className="rounded-sm bg-gray-100 px-1">switches.csv</code>,{" "}
        <code className="rounded-sm bg-gray-100 px-1">load_points.csv</code>,{" "}
        <code className="rounded-sm bg-gray-100 px-1">component_reliability.csv</code>,{" "}
        <code className="rounded-sm bg-gray-100 px-1">method_params.toml</code> и дополнения{" "}
        <code className="rounded-sm bg-gray-100 px-1">*_dop.csv</code>,{" "}
        <code className="rounded-sm bg-gray-100 px-1">line_params.csv</code>,{" "}
        <code className="rounded-sm bg-gray-100 px-1">trafo_params.csv</code>. Если проект с таким названием
        уже есть — добавится новая версия.
      </p>
      <label>
        Название проекта{" "}
        <input value={name} onChange={(e) => setName(e.target.value)} style={{ width: 320 }} />
      </label>
      <div>
        <input
          type="file"
          multiple
          accept=".csv,.toml"
          aria-label="Файлы сети"
          onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
        />
      </div>
      {files.length > 0 && <p className="text-xs">Выбрано: {files.map((f) => f.name).join(", ")}</p>}
      <Button
        variant="primary"
        disabled={busy || !name.trim() || files.length === 0}
        onClick={() => void go()}
      >
        Загрузить
      </Button>
      <ErrorBox error={error} />
      <OkBox text={done} />
    </div>
  );
}

export function DataPage() {
  const p = useProject();
  if (p.loading) return <Spinner />;
  return (
    <NetworkProvider versionId={p.versionId}>
      <Tables />
    </NetworkProvider>
  );
}
