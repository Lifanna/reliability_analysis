// CalculationContext: запуск расчётов (показатели, К4, чувствительность), ход расчёта, результаты.
import { createContext, useCallback, useContext, useEffect, useReducer, useRef, type ReactNode } from "react";
import { api } from "../../api/client";
import type { Run } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import type { CalcKind } from "./types";

interface State {
  theta: Record<string, number>;
  runs: Partial<Record<CalcKind, Run>>;
  busy: Partial<Record<CalcKind, boolean>>;
  error: string | null;
}

type Action =
  | { type: "theta"; theta: Record<string, number> }
  | { type: "run"; kind: CalcKind; run: Run | undefined; busy: boolean }
  | { type: "error"; error: string | null }
  | { type: "reset" };

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "theta":
      return { ...s, theta: a.theta };
    case "run": {
      const runs = Object.fromEntries(
        Object.entries({ ...s.runs, [a.kind]: a.run }).filter(([, v]) => v !== undefined),
      ) as State["runs"];
      return { ...s, runs, busy: { ...s.busy, [a.kind]: a.busy } };
    }
    case "error":
      return { ...s, error: a.error };
    case "reset":
      return { ...s, runs: {}, busy: {}, error: null };
  }
}

const OPTIONS: Record<CalcKind, Record<string, unknown>> = {
  indices: {},
  k4: { years: [2030, 2035, 2040], delta_r: true, no_weather: true },
  sensitivity: {},
};

interface Ctx extends State {
  setTheta: (t: Record<string, number>) => void;
  calculate: () => Promise<void>;
  start: (kind: CalcKind) => Promise<void>;
}

const CalcCtx = createContext<Ctx | null>(null);
const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

export function CalculationProvider({ children }: { children: ReactNode }) {
  const p = useProject();
  const [s, dispatch] = useReducer(reducer, { theta: {}, runs: {}, busy: {}, error: null });
  const gen = useRef(0);
  const thetaRef = useRef(s.theta);
  useEffect(() => {
    thetaRef.current = s.theta;
  }, [s.theta]);

  const start = useCallback(
    async (kind: CalcKind) => {
      if (p.versionId === null) return;
      const my = gen.current;
      dispatch({ type: "error", error: null });
      try {
        let run = await api.startRun({
          kind,
          version_id: p.versionId,
          param_set_id: p.paramSetId ?? undefined,
          theta: thetaRef.current,
          options: OPTIONS[kind],
        });
        dispatch({ type: "run", kind, run, busy: run.status !== "done" && run.status !== "error" });
        while (run.status !== "done" && run.status !== "error") {
          await sleep(600);
          if (my !== gen.current) return; // другая версия сети или параметры — результат не нужен
          run = await api.run(run.id, false);
          dispatch({ type: "run", kind, run, busy: true });
        }
        if (run.status === "done" && !run.result) run = await api.run(run.id);
        if (my !== gen.current) return;
        dispatch({ type: "run", kind, run, busy: false });
        if (run.status === "error")
          dispatch({ type: "error", error: run.error?.split("\n")[0] ?? "Ошибка расчёта" });
      } catch (e) {
        if (my === gen.current) {
          dispatch({ type: "run", kind, run: undefined, busy: false });
          dispatch({ type: "error", error: (e as Error).message });
        }
      }
    },
    [p.versionId, p.paramSetId],
  );

  const calculate = useCallback(async () => {
    await Promise.all([start("indices"), start("k4")]);
  }, [start]);

  // при смене версии сети или набора параметров — пересчёт (готовые результаты сервер отдаёт сразу)
  useEffect(() => {
    gen.current += 1;
    dispatch({ type: "reset" });
    void calculate();
  }, [calculate]);

  const value: Ctx = {
    ...s,
    setTheta: (t) => dispatch({ type: "theta", theta: t }),
    calculate,
    start,
  };
  return <CalcCtx.Provider value={value}>{children}</CalcCtx.Provider>;
}

export function useCalculation(): Ctx {
  const c = useContext(CalcCtx);
  if (!c) throw new Error("useCalculation вне CalculationProvider");
  return c;
}
