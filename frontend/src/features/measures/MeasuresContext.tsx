// MeasuresContext: мероприятия проекта (стоимости редактируются), отмеченные мероприятия, программы для сравнения,
// бюджет, запуск оценки (3.11)–(3.13) и её результат. Множители θ — из общего выбора (ProjectContext).
import { createContext, useCallback, useContext, useEffect, useReducer, useRef, type ReactNode } from "react";
import { api } from "../../api/client";
import { runError, runToCompletion } from "../../api/runs";
import type { Measure, Run } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { addProgram, DISSERTATION_PROGRAMS, type MeasuresResult, type Program } from "./types";

export interface CostEdit {
  quantity: number | null;
  unit_cost: number | null;
}

interface State {
  measures: Measure[];
  edits: Record<number, CostEdit>; // несохранённые изменения количества и цены
  checked: string[];
  programs: Program[];
  budget: number | null;
  run: Run | undefined;
  busy: boolean;
  error: string | null;
}

type Action =
  | { type: "measures"; list: Measure[] }
  | { type: "edit"; id: number; edit: Partial<CostEdit> }
  | { type: "saved"; measure: Measure }
  | { type: "toggle"; code: string }
  | { type: "programs"; list: Program[] }
  | { type: "restore" }
  | { type: "budget"; value: number | null }
  | { type: "run"; run: Run | undefined; busy: boolean }
  | { type: "error"; error: string | null }
  | { type: "reset" };

/** Программы диссертации, все мероприятия которых есть в проекте. */
function dissertationPrograms(measures: Measure[]): Program[] {
  const codes = new Set(measures.map((m) => m.code));
  return DISSERTATION_PROGRAMS.filter((p) => p.codes.every((c) => codes.has(c)));
}

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "measures":
      return { ...s, measures: a.list, edits: {}, checked: [], programs: dissertationPrograms(a.list) };
    case "restore":
      return { ...s, programs: dissertationPrograms(s.measures) };
    case "edit": {
      const m = s.measures.find((x) => x.id === a.id);
      const cur = s.edits[a.id] ?? { quantity: m?.quantity ?? null, unit_cost: m?.unit_cost ?? null };
      return { ...s, edits: { ...s.edits, [a.id]: { ...cur, ...a.edit } } };
    }
    case "saved": {
      const edits = Object.fromEntries(Object.entries(s.edits).filter(([k]) => Number(k) !== a.measure.id));
      return { ...s, measures: s.measures.map((m) => (m.id === a.measure.id ? a.measure : m)), edits };
    }
    case "toggle":
      return {
        ...s,
        checked: s.checked.includes(a.code) ? s.checked.filter((c) => c !== a.code) : [...s.checked, a.code],
      };
    case "programs":
      return { ...s, programs: a.list };
    case "budget":
      return { ...s, budget: a.value };
    case "run":
      return { ...s, run: a.run, busy: a.busy };
    case "error":
      return { ...s, error: a.error };
    case "reset":
      return { ...s, run: undefined, busy: false, error: null };
  }
}

interface Ctx extends State {
  result: MeasuresResult | undefined;
  /** Стоимость мероприятия с учётом несохранённых изменений, у.е. */
  costOf: (m: Measure) => number;
  edit: (id: number, e: Partial<CostEdit>) => void;
  toggle: (code: string) => void;
  programFromChecked: () => void;
  removeProgram: (name: string) => void;
  restorePrograms: () => void;
  setBudget: (v: number | null) => void;
  saveCosts: () => Promise<boolean>;
  evaluate: () => Promise<void>;
}

const MeasuresCtx = createContext<Ctx | null>(null);

export function MeasuresProvider({ children }: { children: ReactNode }) {
  const p = useProject();
  const [s, dispatch] = useReducer(reducer, {
    measures: [],
    edits: {},
    checked: [],
    programs: DISSERTATION_PROGRAMS,
    budget: null,
    run: undefined,
    busy: false,
    error: null,
  });
  const gen = useRef(0);
  const thetaRef = useRef(p.theta);
  useEffect(() => {
    thetaRef.current = p.theta;
  }, [p.theta]);

  // смена проекта или версии: мероприятия проекта и последний готовый результат оценки для версии
  useEffect(() => {
    gen.current += 1;
    const my = gen.current;
    dispatch({ type: "reset" });
    if (p.projectId === null || p.versionId === null) return;
    void (async () => {
      try {
        const [list, runs] = await Promise.all([
          api.measures(p.projectId ?? 0),
          api.runs(p.versionId ?? 0, "measures"),
        ]);
        if (my !== gen.current) return;
        dispatch({ type: "measures", list });
        const last = runs.find((r) => r.status === "done");
        if (last) {
          const full = await api.run(last.id);
          if (my === gen.current) dispatch({ type: "run", run: full, busy: false });
        }
      } catch (e) {
        if (my === gen.current) dispatch({ type: "error", error: (e as Error).message });
      }
    })();
  }, [p.projectId, p.versionId]);

  const costOf = useCallback(
    (m: Measure) => {
      const e = s.edits[m.id];
      return e ? (e.quantity ?? 0) * (e.unit_cost ?? 0) : m.cost;
    },
    [s.edits],
  );

  const saveCosts = useCallback(async () => {
    try {
      for (const [id, e] of Object.entries(s.edits)) {
        if (e.quantity === null || e.unit_cost === null || e.quantity < 0 || e.unit_cost < 0) {
          dispatch({ type: "error", error: "Количество и цена мероприятия — числа не меньше нуля" });
          return false;
        }
        dispatch({ type: "saved", measure: await api.setMeasureCost(Number(id), e.quantity, e.unit_cost) });
      }
      return true;
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
      return false;
    }
  }, [s.edits]);

  const evaluate = useCallback(async () => {
    if (p.versionId === null) return;
    const my = gen.current;
    dispatch({ type: "error", error: null });
    if (!(await saveCosts())) return;
    try {
      const options: Record<string, unknown> = { programs: s.programs.map((x) => x.codes) };
      if (s.budget !== null) options.budget = s.budget;
      const run = await runToCompletion(
        {
          kind: "measures",
          version_id: p.versionId,
          param_set_id: p.paramSetId ?? undefined,
          theta: thetaRef.current,
          options,
        },
        (r) => {
          if (my === gen.current)
            dispatch({ type: "run", run: r, busy: r.status !== "done" && r.status !== "error" });
        },
        () => my !== gen.current,
      );
      if (run?.status === "error" && my === gen.current) dispatch({ type: "error", error: runError(run) });
    } catch (e) {
      if (my === gen.current) {
        dispatch({ type: "run", run: undefined, busy: false });
        dispatch({ type: "error", error: (e as Error).message });
      }
    }
  }, [p.versionId, p.paramSetId, s.programs, s.budget, saveCosts]);

  const result =
    s.run?.status === "done" ? (s.run.result as unknown as MeasuresResult | undefined) : undefined;
  const value: Ctx = {
    ...s,
    result,
    costOf,
    edit: (id, e) => dispatch({ type: "edit", id, edit: e }),
    toggle: (code) => dispatch({ type: "toggle", code }),
    programFromChecked: () => dispatch({ type: "programs", list: addProgram(s.programs, s.checked) }),
    removeProgram: (name) => dispatch({ type: "programs", list: s.programs.filter((x) => x.name !== name) }),
    restorePrograms: () => dispatch({ type: "restore" }),
    setBudget: (v) => dispatch({ type: "budget", value: v }),
    saveCosts,
    evaluate,
  };
  return <MeasuresCtx.Provider value={value}>{children}</MeasuresCtx.Provider>;
}

export function useMeasures(): Ctx {
  const c = useContext(MeasuresCtx);
  if (!c) throw new Error("useMeasures вне MeasuresProvider");
  return c;
}
