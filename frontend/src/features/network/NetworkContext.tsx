// NetworkContext: сеть выбранной версии, черновик расположения на схеме, выбранный элемент.
import { createContext, useCallback, useContext, useEffect, useReducer, type ReactNode } from "react";
import { api } from "../../api/client";
import type { Network, NetworkIn } from "../../api/types";
import { positionsOf, type Positions, type Pt } from "./schematic/geometry";
import type { Ref } from "./schematic/SchematicView";

interface State {
  network: Network | null;
  positions: Positions;
  layoutDirty: boolean;
  selected: Ref | null;
  loading: boolean;
  saving: boolean;
  error: string | null;
  message: string | null;
}

type Action =
  | { type: "loading" }
  | { type: "loaded"; network: Network; keepSelection?: boolean }
  | { type: "error"; error: string }
  | { type: "move"; vertex: number; p: Pt }
  | { type: "positions"; positions: Positions; dirty: boolean }
  | { type: "select"; ref: Ref | null }
  | { type: "saving"; on: boolean }
  | { type: "message"; text: string | null };

const initial: State = {
  network: null,
  positions: {},
  layoutDirty: false,
  selected: null,
  loading: false,
  saving: false,
  error: null,
  message: null,
};

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "loading":
      return { ...s, loading: true, error: null };
    case "loaded":
      return {
        ...s,
        loading: false,
        network: a.network,
        positions: positionsOf(a.network),
        layoutDirty: false,
        selected: a.keepSelection ? s.selected : null,
      };
    case "error":
      return { ...s, loading: false, saving: false, error: a.error };
    case "move":
      return { ...s, positions: { ...s.positions, [a.vertex]: a.p }, layoutDirty: true };
    case "positions":
      return { ...s, positions: a.positions, layoutDirty: a.dirty };
    case "select":
      return { ...s, selected: a.ref };
    case "saving":
      return { ...s, saving: a.on, error: a.on ? null : s.error };
    case "message":
      return { ...s, message: a.text };
  }
}

interface Ctx extends State {
  reload: () => Promise<void>;
  moveVertex: (vertex: number, p: Pt) => void;
  select: (ref: Ref | null) => void;
  saveLayout: () => Promise<void>;
  autoLayout: () => Promise<void>;
  /** Сохранить исправленные данные сети новой версией; возвращает её id. */
  saveNetwork: (data: NetworkIn) => Promise<number | null>;
}

const NetworkCtx = createContext<Ctx | null>(null);

export function NetworkProvider({ versionId, children }: { versionId: number | null; children: ReactNode }) {
  const [s, dispatch] = useReducer(reducer, initial);

  const reload = useCallback(async () => {
    if (versionId === null) return;
    dispatch({ type: "loading" });
    try {
      dispatch({ type: "loaded", network: await api.network(versionId) });
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    }
  }, [versionId]);

  useEffect(() => {
    void reload();
  }, [reload]);

  const saveLayout = async () => {
    if (versionId === null) return;
    dispatch({ type: "saving", on: true });
    try {
      const list = Object.entries(s.positions).map(([v, p]) => ({ vertex: Number(v), x: p.x, y: p.y }));
      await api.savePositions(versionId, list);
      dispatch({ type: "positions", positions: s.positions, dirty: false });
      dispatch({ type: "message", text: "Расположение элементов сохранено" });
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    } finally {
      dispatch({ type: "saving", on: false });
    }
  };

  const autoLayout = async () => {
    if (versionId === null) return;
    try {
      const auto = await api.network(versionId, true);
      dispatch({ type: "positions", positions: positionsOf(auto), dirty: true });
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    }
  };

  const saveNetwork = async (data: NetworkIn) => {
    if (versionId === null) return null;
    dispatch({ type: "saving", on: true });
    try {
      const v = await api.saveNetwork(versionId, data);
      dispatch({ type: "message", text: `Сохранено как версия ${v.number}` });
      return v.id;
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
      return null;
    } finally {
      dispatch({ type: "saving", on: false });
    }
  };

  const value: Ctx = {
    ...s,
    reload,
    moveVertex: (vertex, p) => dispatch({ type: "move", vertex, p }),
    select: (ref) => dispatch({ type: "select", ref }),
    saveLayout,
    autoLayout,
    saveNetwork,
  };
  return <NetworkCtx.Provider value={value}>{children}</NetworkCtx.Provider>;
}

export function useNetwork(): Ctx {
  const c = useContext(NetworkCtx);
  if (!c) throw new Error("useNetwork вне NetworkProvider");
  return c;
}
