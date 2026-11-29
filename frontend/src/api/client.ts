// Типизированный клиент сервера. Компоненты не вызывают fetch напрямую — только через этот модуль.
import type {
  Measure,
  Network,
  NetworkIn,
  Observation,
  ObservationIn,
  ParamSet,
  ParamSetIn,
  PositionIn,
  Project,
  Run,
  RunIn,
  SimulationIn,
  SimulationOut,
  Version,
} from "./types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

async function request<T>(method: string, path: string, body?: unknown): Promise<T> {
  const init: RequestInit = { method, headers: {} };
  if (body instanceof FormData) {
    init.body = body;
  } else if (body !== undefined) {
    init.body = JSON.stringify(body);
    init.headers = { "Content-Type": "application/json" };
  }
  let resp: Response;
  try {
    resp = await fetch(`/api${path}`, init);
  } catch {
    throw new ApiError(0, "Нет связи с сервером программы. Запущен ли start.bat?");
  }
  if (!resp.ok) {
    let msg = `Ошибка сервера (${resp.status})`;
    try {
      const j = (await resp.json()) as { detail?: unknown };
      if (typeof j.detail === "string") msg = j.detail;
      else if (Array.isArray(j.detail)) msg = j.detail.map((d: { msg?: string }) => d.msg ?? "").join("; ");
    } catch {
      /* ответ не в JSON */
    }
    throw new ApiError(resp.status, msg);
  }
  return (await resp.json()) as T;
}

export const api = {
  projects: () => request<Project[]>("GET", "/projects"),
  network: (versionId: number, autoLayout = false) =>
    request<Network>("GET", `/versions/${versionId}/network${autoLayout ? "?auto_layout=true" : ""}`),
  savePositions: (versionId: number, positions: PositionIn[]) =>
    request<{ saved: number }>("PUT", `/versions/${versionId}/positions`, positions),
  saveNetwork: (versionId: number, data: NetworkIn) =>
    request<Version>("POST", `/versions/${versionId}/network`, data),
  importFiles: (name: string, files: File[], description = "") => {
    const fd = new FormData();
    fd.append("name", name);
    fd.append("description", description);
    for (const f of files) fd.append("files", f, f.name);
    return request<Version>("POST", "/projects/import", fd);
  },
  paramSets: () => request<ParamSet[]>("GET", "/param-sets"),
  dissertation: () => request<ParamSet>("GET", "/param-sets/dissertation"),
  createParamSet: (data: ParamSetIn) => request<ParamSet>("POST", "/param-sets", data),
  updateParamSet: (id: number, data: ParamSetIn) => request<ParamSet>("PUT", `/param-sets/${id}`, data),
  deleteParamSet: (id: number) => request<{ deleted: boolean }>("DELETE", `/param-sets/${id}`),
  simulate: (versionId: number, data: SimulationIn) =>
    request<SimulationOut>("POST", `/versions/${versionId}/simulate`, data),
  startRun: (data: RunIn) => request<Run>("POST", "/runs", data),
  run: (id: number, full = true) => request<Run>("GET", `/runs/${id}?full=${full}`),
  runs: (versionId?: number, kind?: string) => {
    const q = new URLSearchParams();
    if (versionId !== undefined) q.set("version_id", String(versionId));
    if (kind) q.set("kind", kind);
    return request<Run[]>("GET", `/runs?${q.toString()}`);
  },
  measures: (projectId: number) => request<Measure[]>("GET", `/projects/${projectId}/measures`),
  setMeasureCost: (id: number, quantity: number, unitCost: number) =>
    request<Measure>("PUT", `/measures/${id}`, { quantity, unit_cost: unitCost }),
  observations: (projectId: number) => request<Observation[]>("GET", `/projects/${projectId}/observations`),
  addObservation: (projectId: number, data: ObservationIn) =>
    request<Observation>("POST", `/projects/${projectId}/observations`, data),
};
