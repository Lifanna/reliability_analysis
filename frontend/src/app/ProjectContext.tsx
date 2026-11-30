// Выбор проекта, версии сети, набора параметров и множителей θ — общий для всех разделов (оболочка приложения).
import { createContext, useCallback, useContext, useEffect, useReducer, type ReactNode } from "react";
import { api } from "../api/client";
import type { ParamSet, Project } from "../api/types";

interface State {
  projects: Project[];
  paramSets: ParamSet[];
  projectId: number | null;
  versionId: number | null;
  paramSetId: number | null;
  /** Множители θ по группам (байесовское уточнение, глава 3); пусто — литературные значения. */
  theta: Record<string, number>;
  loading: boolean;
  error: string | null;
}

type Action =
  | { type: "loaded"; projects: Project[]; paramSets: ParamSet[] }
  | { type: "error"; error: string }
  | { type: "selectProject"; projectId: number }
  | { type: "selectVersion"; versionId: number }
  | { type: "selectParamSet"; paramSetId: number }
  | { type: "theta"; theta: Record<string, number> };

const STORE = "rel.selection";

function saved(): Partial<State> {
  try {
    return JSON.parse(localStorage.getItem(STORE) ?? "{}") as Partial<State>;
  } catch {
    return {};
  }
}

function lastVersion(p: Project | undefined): number | null {
  const vs = p?.versions ?? [];
  return vs.length ? (vs[vs.length - 1]?.id ?? null) : null;
}

function reducer(s: State, a: Action): State {
  switch (a.type) {
    case "loaded": {
      const pid = a.projects.find((p) => p.id === s.projectId)?.id ?? a.projects[0]?.id ?? null;
      const proj = a.projects.find((p) => p.id === pid);
      const vid = proj?.versions?.some((v) => v.id === s.versionId) ? s.versionId : lastVersion(proj);
      const psid =
        a.paramSets.find((p) => p.id === s.paramSetId)?.id ??
        a.paramSets.find((p) => p.is_dissertation)?.id ??
        null;
      return {
        ...s,
        projects: a.projects,
        paramSets: a.paramSets,
        projectId: pid,
        versionId: vid,
        paramSetId: psid,
        loading: false,
        error: null,
      };
    }
    case "error":
      return { ...s, loading: false, error: a.error };
    case "selectProject":
      return {
        ...s,
        projectId: a.projectId,
        versionId: lastVersion(s.projects.find((p) => p.id === a.projectId)),
      };
    case "selectVersion":
      return { ...s, versionId: a.versionId };
    case "selectParamSet":
      return { ...s, paramSetId: a.paramSetId };
    case "theta":
      return { ...s, theta: a.theta };
  }
}

interface Ctx extends State {
  project: Project | undefined;
  paramSet: ParamSet | undefined;
  reload: (select?: { projectId?: number; versionId?: number; paramSetId?: number }) => Promise<void>;
  selectProject: (id: number) => void;
  selectVersion: (id: number) => void;
  selectParamSet: (id: number) => void;
  setTheta: (t: Record<string, number>) => void;
}

const ProjectCtx = createContext<Ctx | null>(null);

export function ProjectProvider({ children }: { children: ReactNode }) {
  const init = saved();
  const [s, dispatch] = useReducer(reducer, {
    projects: [],
    paramSets: [],
    projectId: init.projectId ?? null,
    versionId: init.versionId ?? null,
    paramSetId: init.paramSetId ?? null,
    theta: init.theta ?? {},
    loading: true,
    error: null,
  });

  const reload = useCallback(
    async (select?: { projectId?: number; versionId?: number; paramSetId?: number }) => {
      try {
        const [projects, paramSets] = await Promise.all([api.projects(), api.paramSets()]);
        if (select?.projectId !== undefined) dispatch({ type: "selectProject", projectId: select.projectId });
        if (select?.versionId !== undefined) dispatch({ type: "selectVersion", versionId: select.versionId });
        if (select?.paramSetId !== undefined)
          dispatch({ type: "selectParamSet", paramSetId: select.paramSetId });
        dispatch({ type: "loaded", projects, paramSets });
      } catch (e) {
        dispatch({ type: "error", error: (e as Error).message });
      }
    },
    [],
  );

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    localStorage.setItem(
      STORE,
      JSON.stringify({
        projectId: s.projectId,
        versionId: s.versionId,
        paramSetId: s.paramSetId,
        theta: s.theta,
      }),
    );
  }, [s.projectId, s.versionId, s.paramSetId, s.theta]);

  const value: Ctx = {
    ...s,
    project: s.projects.find((p) => p.id === s.projectId),
    paramSet: s.paramSets.find((p) => p.id === s.paramSetId),
    reload,
    selectProject: (id) => dispatch({ type: "selectProject", projectId: id }),
    selectVersion: (id) => dispatch({ type: "selectVersion", versionId: id }),
    selectParamSet: (id) => dispatch({ type: "selectParamSet", paramSetId: id }),
    setTheta: (theta) => dispatch({ type: "theta", theta }),
  };
  return <ProjectCtx.Provider value={value}>{children}</ProjectCtx.Provider>;
}

export function useProject(): Ctx {
  const c = useContext(ProjectCtx);
  if (!c) throw new Error("useProject вне ProjectProvider");
  return c;
}
