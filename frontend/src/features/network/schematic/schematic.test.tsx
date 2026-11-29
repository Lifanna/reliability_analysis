import { fireEvent, render, screen } from "@testing-library/react";
import type { Network } from "../../../api/types";
import fragment from "../../../test/fragment-network.json";
import { buildDrawing, positionsOf } from "./geometry";
import { SchematicView } from "./SchematicView";

const net = fragment as unknown as Network;

describe("геометрия схемы фрагмента", () => {
  const d = buildDrawing(net, positionsOf(net));
  it("секции 10 кВ не перекрываются, СВ-10 — между ними", () => {
    const b5 = d.buses.find((b) => b.id === 5)!;
    const b6 = d.buses.find((b) => b.id === 6)!;
    expect(b5.x1).toBeLessThan(b6.x0);
    const sv = d.couplers.find((c) => c.sw.name === "СВ-10")!;
    expect(sv.a.x).toBe(b5.x1);
    expect(sv.b.x).toBe(b6.x0);
  });
  it("перемычка [15] — нормально разомкнута, у каждой КТП — отвод", () => {
    expect(d.branches.find((b) => b.element.id === 15)!.normallyOpen).toBe(true);
    expect(d.branches.find((b) => b.element.id === 7)!.normallyOpen).toBe(false);
    expect(d.loads.map((l) => l.lp.element).sort()).toEqual([10, 12, 14, 8]);
  });
  it("выключатель фидера стоит у шин, на своей ветви", () => {
    const q = d.switches.find((s) => s.sw.vertex === 5 && s.sw.element === 7)!;
    const line7 = d.branches.find((b) => b.element.id === 7)!;
    expect(Math.hypot(q.at.x - line7.a.x, q.at.y - line7.a.y)).toBeLessThan(30);
  });
});

describe("SchematicView", () => {
  it("рисует аппараты условными обозначениями и показывает положение", () => {
    render(<SchematicView network={net} positions={positionsOf(net)} />);
    const kinds = new Set(net.switches.map((s) => s.kind));
    for (const k of kinds) expect(document.querySelector(`[data-kind="${k}"]`)).not.toBeNull();
    const sv = net.switches.find((s) => s.name === "СВ-10")!;
    expect(screen.getByTestId(`switch-${sv.id}`).getAttribute("data-closed")).toBe("0");
    expect(screen.getByTestId("branch-15").querySelector("line[stroke-dasharray]")).not.toBeNull();
  });
  it("щелчок выбирает элемент; положение аппарата можно задать извне", () => {
    const onSelect = vi.fn();
    const sv = net.switches.find((s) => s.name === "СВ-10")!;
    render(
      <SchematicView
        network={net}
        positions={positionsOf(net)}
        onSelect={onSelect}
        closed={(id) => (id === sv.id ? true : undefined)}
      />,
    );
    fireEvent.click(screen.getByTestId("branch-7"));
    expect(onSelect).toHaveBeenCalledWith({ type: "element", id: 7 });
    expect(screen.getByTestId(`switch-${sv.id}`).getAttribute("data-closed")).toBe("1");
  });
});
