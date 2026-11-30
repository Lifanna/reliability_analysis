// BayesContext: наблюдения отказов (сохранённые наборы и ввод), байесовское уточнение (3.6)–(3.10), результат.
// Уточнённые θ можно перенести в общий выбор (ProjectContext) — тогда ими пользуются «Расчёт» и «Мероприятия».
import { createContext, useCallback, useContext, useEffect, useReducer, useRef, type ReactNode } from "react";
import { api } from "../../api/client";
import { runError, runToCompletion } from "../../api/runs";
import type { Observation, Run } from "../../api/types";
import { useProject } from "../../app/ProjectContext";
import { type BayesResult, byGroupOf, obsError, type ObsForm } from "./types";

interface State {
  observations: Observation[];
  form: ObsForm;
  touched: boolean; // форму меняли вручную — не подменять её первым сохранённым набором
  aPrior: number | null;
  run: Run | undefined;
  busy: boolean;
  error: string | null;
  info: string | null;
}

type Action =
  | { type: "observations"; list: Observation[] }
  | { type: "form"; form: Partial<ObsForm> }
  | { type: "pick"; obs: Observation }
  | { type: "aPrior"; value: number | null }
  | { type: "run"; run: Run | undefined; busy: boolean }
  | { type: "error"; error: string | null }
  | { type: "info"; info: string | null }
  | { type: "reset" };

const EMPTY: ObsForm = { name: "", years: null, total: null, byGroup: {} };

function fromObs(o: Observation): ObsForm {
  return { name: o.name, years: o.years, total: o.total, byGroup: { ...o.by_group } };
}

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "observations": {
      const first = a.list[0];
      return { ...s, observations: a.list, form: !s.touched && first ? fromObs(first) : s.form };
    }
    case "form":
      return { ...s, form: { ...s.form, ...a.form }, touched: true, info: null };
    case "pick":
      return { ...s, form: fromObs(a.obs), touched: true, info: null };
    case "aPrior":
      return { ...s, aPrior: a.value };
    case "run":
      return { ...s, run: a.run, busy: a.busy };
    case "error":
      return { ...s, error: a.error };
    case "info":
      return { ...s, info: a.info };
    case "reset":
      return { ...s, run: undefined, busy: false, error: null, info: null };
  }
}

interface Ctx extends State {
  result: BayesResult | undefined;
  setForm: (f: Partial<ObsForm>) => void;
  pick: (o: Observation) => void;
  setAPrior: (v: number | null) => void;
  refine: () => Promise<void>;
  saveObservation: () => Promise<void>;
  applyTheta: () => void;
}

const BayesCtx = createContext<Ctx | null>(null);

export function BayesProvider({ children }: { children: ReactNode }) {
  const p = useProject();
  const [s, dispatch] = useReducer(reducer, {
    observations: [],
    form: EMPTY,
    touched: false,
    aPrior: 2,
    run: undefined,
    busy: false,
    error: null,
    info: null,
  });
  const gen = useRef(0);

  // смена проекта или версии: наборы наблюдений проекта и последний готовый результат уточнения для версии
  useEffect(() => {
    gen.current += 1;
    const my = gen.current;
    dispatch({ type: "reset" });
    if (p.projectId === null || p.versionId === null) return;
    void (async () => {
      try {
        const [list, runs] = await Promise.all([
          api.observations(p.projectId ?? 0),
          api.runs(p.versionId ?? 0, "bayes"),
        ]);
        if (my !== gen.current) return;
        dispatch({ type: "observations", list });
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

  const refine = useCallback(async () => {
    if (p.versionId === null) return;
    const err = obsError(s.form);
    if (err) {
      dispatch({ type: "error", error: err });
      return;
    }
    const my = gen.current;
    dispatch({ type: "error", error: null });
    dispatch({ type: "info", info: null });
    try {
      const run = await runToCompletion(
        {
          kind: "bayes",
          version_id: p.versionId,
          param_set_id: p.paramSetId ?? undefined,
          options: {
            years: s.form.years,
            total: s.form.total,
            by_group: byGroupOf(s.form),
            a_prior: s.aPrior ?? 2,
          },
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
  }, [p.versionId, p.paramSetId, s.form, s.aPrior]);

  const saveObservation = useCallback(async () => {
    if (p.projectId === null) return;
    const err = obsError(s.form) ?? (s.form.name.trim() ? null : "Укажите название набора наблюдений");
    if (err) {
      dispatch({ type: "error", error: err });
      return;
    }
    try {
      await api.addObservation(p.projectId, {
        name: s.form.name.trim(),
        years: s.form.years ?? 0,
        total: s.form.total ?? 0,
        by_group: byGroupOf(s.form),
        source: "введено в программе",
      });
      dispatch({ type: "observations", list: await api.observations(p.projectId) });
      dispatch({ type: "error", error: null });
      dispatch({ type: "info", info: `Набор «${s.form.name.trim()}» сохранён` });
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    }
  }, [p.projectId, s.form]);

  const result = s.run?.status === "done" ? (s.run.result as unknown as BayesResult | undefined) : undefined;
  const { setTheta } = p;
  const applyTheta = useCallback(() => {
    if (!result) return;
    setTheta(result.theta);
    dispatch({ type: "info", info: "Уточнённые θ переданы в разделы «Расчёт надёжности» и «Мероприятия»" });
  }, [result, setTheta]);

  const value: Ctx = {
    ...s,
    result,
    setForm: (form) => dispatch({ type: "form", form }),
    pick: (obs) => dispatch({ type: "pick", obs }),
    setAPrior: (v) => dispatch({ type: "aPrior", value: v }),
    refine,
    saveObservation,
    applyTheta,
  };
  return <BayesCtx.Provider value={value}>{children}</BayesCtx.Provider>;
}

export function useBayes(): Ctx {
  const c = useContext(BayesCtx);
  if (!c) throw new Error("useBayes вне BayesProvider");
  return c;
}
