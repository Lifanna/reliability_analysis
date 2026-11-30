// CalculationContext: запуск расчётов (показатели, К4, чувствительность), ход расчёта, результаты.
// Множители θ — из общего выбора (ProjectContext): их задают здесь или переносят из раздела «Уточнение».
import { createContext, useCallback, useContext, useEffect, useReducer, useRef, type ReactNode } from "react";
import { runError, runToCompletion } from "../../api/runs";
import type { Run } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import type { CalcKind } from "./types";

interface State {
  runs: Partial<Record<CalcKind, Run>>;
  busy: Partial<Record<CalcKind, boolean>>;
  error: string | null;
}

type Action =
  | { type: "run"; kind: CalcKind; run: Run | undefined; busy: boolean }
  | { type: "error"; error: string | null }
  | { type: "reset" };

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "run": {
      const runs = Object.fromEntries(
        Object.entries({ ...s.runs, [a.kind]: a.run }).filter(([, v]) => v !== undefined),
      ) as State["runs"];
      return { ...s, runs, busy: { ...s.busy, [a.kind]: a.busy } };
    }
    case "error":
      return { ...s, error: a.error };
    case "reset":
      return { runs: {}, busy: {}, error: null };
  }
}

const OPTIONS: Record<CalcKind, Record<string, unknown>> = {
  indices: {},
  k4: { years: [2030, 2035, 2040], delta_r: true, no_weather: true },
  sensitivity: {},
};

interface Ctx extends State {
  theta: Record<string, number>;
  setTheta: (t: Record<string, number>) => void;
  calculate: () => Promise<void>;
  start: (kind: CalcKind) => Promise<void>;
}

const CalcCtx = createContext<Ctx | null>(null);

export function CalculationProvider({ children }: { children: ReactNode }) {
  const p = useProject();
  const [s, dispatch] = useReducer(reducer, { runs: {}, busy: {}, error: null });
  const gen = useRef(0);
  const thetaRef = useRef(p.theta);
  useEffect(() => {
    thetaRef.current = p.theta;
  }, [p.theta]);

  const start = useCallback(
    async (kind: CalcKind) => {
      if (p.versionId === null) return;
      const my = gen.current;
      dispatch({ type: "error", error: null });
      try {
        const run = await runToCompletion(
          {
            kind,
            version_id: p.versionId,
            param_set_id: p.paramSetId ?? undefined,
            theta: thetaRef.current,
            options: OPTIONS[kind],
          },
          (r) => {
            if (my === gen.current)
              dispatch({ type: "run", kind, run: r, busy: r.status !== "done" && r.status !== "error" });
          },
          () => my !== gen.current, // другая версия сети или параметры — результат не нужен
        );
        if (run?.status === "error" && my === gen.current) dispatch({ type: "error", error: runError(run) });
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

  const value: Ctx = { ...s, theta: p.theta, setTheta: p.setTheta, calculate, start };
  return <CalcCtx.Provider value={value}>{children}</CalcCtx.Provider>;
}

export function useCalculation(): Ctx {
  const c = useContext(CalcCtx);
  if (!c) throw new Error("useCalculation вне CalculationProvider");
  return c;
}
