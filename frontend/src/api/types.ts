// Типы данных сервера — из описания API (schema.d.ts генерируется: npm run gen:api).
import type { components } from "./schema";

type S = components["schemas"];

export type Project = S["ProjectOut"];
export type Version = S["VersionOut"];
export type Network = S["NetworkOut"];
export type NetworkIn = S["NetworkIn"];
export type Element = S["ElementOut"];
export type ElementData = S["ElementData"];
export type Switch = S["SwitchOut"];
export type SwitchData = S["SwitchData"];
export type LoadPoint = S["LoadPointData"];
export type TypeReliability = S["TypeReliabilityData"];
export type Vertex = S["VertexOut"];
export type PositionIn = S["PositionIn"];
export type ParamSet = S["ParamSetOut"];
export type ParamSetIn = S["ParamSetIn"];
export type SimulationIn = S["SimulationIn"];
export type SimulationOut = S["SimulationOut"];
export type SimStep = S["StepOut"];
export type SimNode = S["NodeResultOut"];
export type Regime = S["RegimeOut"];
export type RunIn = S["RunIn"];
export type Run = S["RunOut"];
export type Measure = S["MeasureOut"];
export type Observation = S["ObservationOut"];
export type ObservationIn = S["ObservationIn"];

/** Параметры метода: ключ — значение (см. backend/app/domain/params.py). */
export type MethodParams = Record<string, number | boolean | string>;
