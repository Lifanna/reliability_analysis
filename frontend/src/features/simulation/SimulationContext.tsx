// SimulationContext: имитация отказа — выбранный отказ, время и погода, элементы в ремонте, результат, текущий шаг.
import { createContext, useCallback, useContext, useEffect, useReducer, useRef, type ReactNode } from "react";
import { api } from "../../api/client";
import type { SimulationOut } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import type { Ref } from "../network/schematic/SchematicView";

export type PickMode = "failure" | "outage";

interface State {
  failure: Ref | null;
  outOfService: Ref[];
  month: number;
  day: number;
  hour: number;
  badWeather: boolean;
  pickMode: PickMode;
  result: SimulationOut | null;
  step: number;
  playing: boolean;
  loading: boolean;
  error: string | null;
}

type Action =
  | { type: "pick"; ref: Ref }
  | { type: "time"; month?: number; day?: number; hour?: number; badWeather?: boolean }
  | { type: "mode"; mode: PickMode }
  | { type: "clearOutages" }
  | { type: "loading" }
  | { type: "result"; result: SimulationOut }
  | { type: "error"; error: string }
  | { type: "step"; step: number }
  | { type: "play"; on: boolean };

const initial: State = {
  failure: null,
  outOfService: [],
  month: 1,
  day: 15,
  hour: 18,
  badWeather: false,
  pickMode: "failure",
  result: null,
  step: 0,
  playing: false,
  loading: false,
  error: null,
};

const same = (a: Ref, b: Ref) => a.type === b.type && a.id === b.id;

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "pick":
      if (s.pickMode === "outage") {
        const has = s.outOfService.some((r) => same(r, a.ref));
        return {
          ...s,
          outOfService: has ? s.outOfService.filter((r) => !same(r, a.ref)) : [...s.outOfService, a.ref],
        };
      }
      return { ...s, failure: a.ref };
    case "time":
      return {
        ...s,
        month: a.month ?? s.month,
        day: a.day ?? s.day,
        hour: a.hour ?? s.hour,
        badWeather: a.badWeather ?? s.badWeather,
      };
    case "mode":
      return { ...s, pickMode: a.mode };
    case "clearOutages":
      return { ...s, outOfService: [] };
    case "loading":
      return { ...s, loading: true, error: null };
    case "result":
      // новый результат — показать с шага «Отказ и действие защиты»
      return {
        ...s,
        loading: false,
        result: a.result,
        step: Math.min(1, a.result.steps.length - 1),
        playing: false,
      };
    case "error":
      return { ...s, loading: false, error: a.error, result: null, playing: false };
    case "step":
      return { ...s, step: a.step };
    case "play":
      return { ...s, playing: a.on };
  }
}

interface Ctx extends State {
  pick: (ref: Ref) => void;
  setTime: (t: { month?: number; day?: number; hour?: number; badWeather?: boolean }) => void;
  setMode: (m: PickMode) => void;
  clearOutages: () => void;
  goto: (step: number) => void;
  next: () => void;
  prev: () => void;
  togglePlay: () => void;
}

const SimCtx = createContext<Ctx | null>(null);

export const STEP_MS = 1800;

export function SimulationProvider({ children }: { children: ReactNode }) {
  const p = useProject();
  const [s, dispatch] = useReducer(reducer, initial);
  const seq = useRef(0);

  const run = useCallback(async () => {
    if (p.versionId === null || !s.failure) return;
    const my = ++seq.current;
    dispatch({ type: "loading" });
    try {
      const result = await api.simulate(p.versionId, {
        param_set_id: p.paramSetId ?? undefined,
        failure: { kind: s.failure.type, id: s.failure.id },
        month: s.month,
        day: s.day,
        hour: s.hour,
        bad_weather: s.badWeather,
        out_of_service: s.outOfService.map((r) => ({ kind: r.type, id: r.id })),
      });
      if (my === seq.current) dispatch({ type: "result", result });
    } catch (e) {
      if (my === seq.current) dispatch({ type: "error", error: (e as Error).message });
    }
  }, [p.versionId, p.paramSetId, s.failure, s.month, s.day, s.hour, s.badWeather, s.outOfService]);

  // пересчёт при смене отказа, времени, погоды, элементов в ремонте или набора параметров
  useEffect(() => {
    void run();
  }, [run]);

  // воспроизведение по шагам
  const total = s.result?.steps.length ?? 0;
  useEffect(() => {
    if (!s.playing) return;
    const t = setTimeout(() => {
      if (s.step + 1 < total) dispatch({ type: "step", step: s.step + 1 });
      else dispatch({ type: "play", on: false });
    }, STEP_MS);
    return () => clearTimeout(t);
  }, [s.playing, s.step, total]);

  const value: Ctx = {
    ...s,
    pick: (ref) => dispatch({ type: "pick", ref }),
    setTime: (t) => dispatch({ type: "time", ...t }),
    setMode: (mode) => dispatch({ type: "mode", mode }),
    clearOutages: () => dispatch({ type: "clearOutages" }),
    goto: (step) => dispatch({ type: "step", step: Math.max(0, Math.min(total - 1, step)) }),
    next: () => dispatch({ type: "step", step: Math.min(total - 1, s.step + 1) }),
    prev: () => dispatch({ type: "step", step: Math.max(0, s.step - 1) }),
    togglePlay: () => {
      if (!s.playing && s.step >= total - 1) dispatch({ type: "step", step: 0 });
      dispatch({ type: "play", on: !s.playing });
    },
  };
  return <SimCtx.Provider value={value}>{children}</SimCtx.Provider>;
}

export function useSimulation(): Ctx {
  const c = useContext(SimCtx);
  if (!c) throw new Error("useSimulation вне SimulationProvider");
  return c;
}
