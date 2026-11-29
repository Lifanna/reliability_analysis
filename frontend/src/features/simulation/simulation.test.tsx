import { render, screen } from "@testing-library/react";
import type { Network, SimulationOut } from "../../api/types";
import fragment from "../../test/fragment-network.json";
import bus5 from "../../test/sim-bus5-summer.json";
import line7 from "../../test/sim-line7-winter.json";
import tr1 from "../../test/sim-tr1.json";
import { positionsOf } from "../network/schematic/geometry";
import { SchematicView } from "../network/schematic/SchematicView";
import { stepView, timeline } from "./stepView";
import { Timeline } from "./Timeline";

const net = fragment as unknown as Network;
const winter = line7 as unknown as SimulationOut;
const summer = bus5 as unknown as SimulationOut;
const abr = tr1 as unknown as SimulationOut;
const limits = { uMin: 0.9, uMax: 1.1 };
const step = (r: SimulationOut, key: string) => r.steps.find((s) => s.key === key)!;

describe("шаги имитации на схеме", () => {
  it("защита: отказавший участок отмечен, выключатель фидера отключён и мигает", () => {
    const st = step(winter, "protection");
    render(<SchematicView network={net} positions={positionsOf(net)} {...stepView(st, limits)} />);
    expect(screen.getByTestId("branch-7").getAttribute("data-look")).toBe("fault");
    const q = net.switches.find((s) => s.name === "Q 5–7")!;
    const sym = screen.getByTestId(`switch-${q.id}`);
    expect(sym.getAttribute("data-closed")).toBe("0");
    expect(sym.querySelector("[data-pulse]")).not.toBeNull();
    expect(screen.getByTestId("ktp-8").getAttribute("data-look")).toBe("off");
  });

  it("перевод зимним вечером недопустим: напряжение ниже 0,9 о.е. показано красным", () => {
    const st = step(winter, "transfer");
    const v = stepView(st, limits);
    expect(st.regime?.admissible).toBe(false);
    expect(v.nodeNote?.(10)).toEqual({ text: "0,779 о.е.", color: "#dc2626" });
  });

  it("частичный перевод летом: узел 10 от резерва, узел 8 ждёт ремонта, перемычка включена", () => {
    const st = step(summer, "transfer");
    const v = stepView(st, limits);
    expect(v.nodeFill?.(10)).toBe("#bfdbfe");
    expect(v.nodeFill?.(8)).toBe("#fca5a5");
    expect(v.look?.({ type: "element", id: 15 })).toBe("reserve");
    expect(st.regime_full).not.toBeNull();
  });

  it("АВР: узлы секции №1 — кратковременный перерыв", () => {
    const st = step(abr, "abr");
    expect(stepView(st, limits).nodeFill?.(8)).toBe("#e9d5ff");
    expect(abr.totals.momentary_nodes).toEqual([8, 10]);
  });
});

describe("шкала времени перерыва", () => {
  it("C2 с переводом: перерыв на время переключений, затем питание от резерва до конца ремонта", () => {
    const n = summer.nodes.find((x) => x.node === 10)!;
    const segs = timeline(n, summer.repair_h);
    expect(segs.map((s) => s.kind)).toEqual(["interrupt", "reserve"]);
    expect(segs[1]!.to).toBe(summer.repair_h);
  });
  it("рисует строку для каждого затронутого узла", () => {
    render(<Timeline nodes={winter.nodes} repairH={winter.repair_h} switchH={winter.switch_h} />);
    expect(screen.getByTestId("tl-8")).toBeInTheDocument();
    expect(screen.getByTestId("tl-10")).toBeInTheDocument();
    expect(screen.queryByTestId("tl-12")).toBeNull();
  });
});
