// Описание элемента или аппарата для подсказки и панели свойств — подписи на русском, единицы измерения.
import type { Network } from "../../api/types";
import { fmtg } from "../../shared/format";
import type { Ref } from "./schematic/SchematicView";
import { ELEMENT_NAMES, SWITCH_NAMES } from "./schematic/symbols";

export interface Described {
  title: string;
  rows: [string, string][];
}

const GROUPS: Record<string, string> = {
  быт: "бытовые",
  кб: "коммунально-бытовые и социальные",
  сх: "с/х и производственные",
};
const PLACES: Record<string, string> = {
  branch_end: "на конце ветви",
  bus_coupler: "между шинами",
  load_tap: "перед КТП",
};

export function describe(net: Network, ref: Ref): Described | null {
  if (ref.type === "switch") {
    const s = net.switches.find((x) => x.id === ref.id);
    if (!s) return null;
    const rows: [string, string][] = [
      ["Вид", SWITCH_NAMES[s.kind] ?? s.kind],
      [
        "Место",
        `${PLACES[s.place] ?? s.place}: у [${s.vertex}], ${s.place === "bus_coupler" ? "шины" : "элемент"} [${s.element}]`,
      ],
      ["Нормальное положение", s.normally_closed ? "включён" : "отключён"],
    ];
    if (s.abr) rows.push(["АВР", "есть (блокируется при отказе секции шин)"]);
    if (s.lam_per_year != null)
      rows.push(["λ (как отказывающий элемент, глава 3)", `${fmtg(s.lam_per_year)} 1/год`]);
    if (s.t_repair_h != null) rows.push(["Время восстановления", `${fmtg(s.t_repair_h)} ч`]);
    if (s.t_switch_h != null) rows.push(["Собственное время переключения", `${fmtg(s.t_switch_h)} ч`]);
    return { title: s.name, rows };
  }
  const e = net.elements.find((x) => x.id === ref.id);
  if (!e) return null;
  const rows: [string, string][] = [
    ["Тип", ELEMENT_NAMES[e.kind] ?? e.kind],
    ["Номер", String(e.id)],
  ];
  if (e.from_vertex != null) rows.push(["Начало — конец", `[${e.from_vertex}] — [${e.to_vertex}]`]);
  if (e.vn_kv) rows.push(["Номинальное напряжение", `${fmtg(e.vn_kv)} кВ`]);
  if (e.length_km) rows.push(["Длина", `${fmtg(e.length_km)} км`]);
  if (e.wire)
    rows.push([
      "Провод",
      `${e.wire}: r₀ = ${fmtg(e.r0_ohm_km)} Ом/км, x₀ = ${fmtg(e.x0_ohm_km)} Ом/км, Iдоп = ${fmtg(e.i_max_a)} А`,
    ]);
  if (e.sn_mva)
    rows.push([
      "Трансформатор",
      `${e.trafo_type ?? ""} Sном = ${fmtg(e.sn_mva)} МВ·А, uк = ${fmtg(e.uk_percent)} %`,
    ]);
  if (!e.normally_closed) rows.push(["Нормальное состояние", "отключён (резерв)"]);
  if (e.lam_per_year != null)
    rows.push([
      "λ",
      `${fmtg(e.lam_per_year)} 1/год${e.own_lam_per_year != null ? " (индивидуальная)" : " (по типу)"}`,
    ]);
  if (e.t_repair_h != null) rows.push(["Среднее время восстановления", `${fmtg(e.t_repair_h)} ч`]);
  if (e.voltage_boost_pu) rows.push(["Вольтодобавка", `${fmtg(e.voltage_boost_pu * 100)} %`]);
  const lp = net.load_points.find((x) => x.element === e.id);
  if (lp) {
    rows.push(["Фидер", lp.feeder], ["Потребители", `${lp.customers} (${lp.customer_type})`]);
    rows.push(["Группа графика нагрузки", GROUPS[lp.group] ?? lp.group]);
    rows.push(["Pср / Pmax", `${fmtg(lp.p_avg_mw)} / ${fmtg(lp.p_peak_mw)} МВт`]);
  }
  return { title: e.name, rows };
}
