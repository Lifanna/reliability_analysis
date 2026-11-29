// ParametersContext: наборы параметров метода, черновик выбранного набора, сохранение.
import { createContext, useCallback, useContext, useEffect, useReducer, type ReactNode } from "react";
import { api } from "../../api/client";
import type { MethodParams, ParamSet } from "../../api/types";
import { useProject } from "../../app/ProjectContext";

interface State {
  dissertation: ParamSet | null;
  draft: MethodParams;
  name: string;
  dirty: boolean;
  saving: boolean;
  error: string | null;
  message: string | null;
}

type Action =
  | { type: "load"; set: ParamSet; dissertation: ParamSet }
  | { type: "set"; key: string; value: number | boolean | string }
  | { type: "restore" }
  | { type: "name"; name: string }
  | { type: "saving"; on: boolean }
  | { type: "error"; error: string }
  | { type: "saved"; message: string };

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "load":
      return {
        ...s,
        dissertation: a.dissertation,
        draft: { ...(a.set.params as MethodParams) },
        name: a.set.name,
        dirty: false,
        error: null,
        message: null,
      };
    case "set":
      return { ...s, draft: { ...s.draft, [a.key]: a.value }, dirty: true, message: null };
    case "restore":
      return s.dissertation
        ? {
            ...s,
            draft: { ...(s.dissertation.params as MethodParams) },
            dirty: true,
            message: "Восстановлены значения диссертации (не сохранено)",
          }
        : s;
    case "name":
      return { ...s, name: a.name, dirty: true };
    case "saving":
      return { ...s, saving: a.on };
    case "error":
      return { ...s, error: a.error, saving: false };
    case "saved":
      return { ...s, dirty: false, saving: false, message: a.message, error: null };
  }
}

interface Ctx extends State {
  current: ParamSet | undefined;
  set: (key: string, value: number | boolean | string) => void;
  restore: () => void;
  rename: (name: string) => void;
  /** Сохранить: в текущий набор (если он не «значения диссертации») или новым набором. */
  save: (asNew: boolean) => Promise<void>;
  remove: () => Promise<void>;
}

const ParamsCtx = createContext<Ctx | null>(null);

export function ParametersProvider({ children }: { children: ReactNode }) {
  const p = useProject();
  const [s, dispatch] = useReducer(reducer, {
    dissertation: null,
    draft: {},
    name: "",
    dirty: false,
    saving: false,
    error: null,
    message: null,
  });
  const current = p.paramSet;

  const load = useCallback(async () => {
    if (!current) return;
    try {
      dispatch({ type: "load", set: current, dissertation: await api.dissertation() });
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    }
  }, [current]);
  useEffect(() => {
    void load();
  }, [load]);

  const save = async (asNew: boolean) => {
    if (!current) return;
    dispatch({ type: "saving", on: true });
    try {
      const body = { name: s.name, params: s.draft };
      const out =
        asNew || current.is_dissertation
          ? await api.createParamSet(body)
          : await api.updateParamSet(current.id, body);
      await p.reload({ paramSetId: out.id });
      dispatch({ type: "saved", message: `Набор «${out.name}» сохранён и выбран для расчётов` });
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    }
  };

  const remove = async () => {
    if (!current || current.is_dissertation) return;
    try {
      await api.deleteParamSet(current.id);
      const diss = p.paramSets.find((x) => x.is_dissertation);
      await p.reload(diss ? { paramSetId: diss.id } : undefined);
    } catch (e) {
      dispatch({ type: "error", error: (e as Error).message });
    }
  };

  const value: Ctx = {
    ...s,
    current,
    set: (key, value) => dispatch({ type: "set", key, value }),
    restore: () => dispatch({ type: "restore" }),
    rename: (name) => dispatch({ type: "name", name }),
    save,
    remove,
  };
  return <ParamsCtx.Provider value={value}>{children}</ParamsCtx.Provider>;
}

export function useParameters(): Ctx {
  const c = useContext(ParamsCtx);
  if (!c) throw new Error("useParameters вне ParametersProvider");
  return c;
}
