import { render } from "@testing-library/react";
import { HistCurve, Scatter } from "../../shared/charts/more";
import { byGroupOf, obsError, type ObsForm } from "../bayes/types";
import { addProgram, DISSERTATION_PROGRAMS, programName } from "./types";

describe("программы мероприятий", () => {
  it("программа из отмеченных получает следующее имя и не повторяется", () => {
    const a = addProgram(DISSERTATION_PROGRAMS, ["M5", "M1"]);
    expect(a.at(-1)).toEqual({ name: "П4", codes: ["M1", "M5"] });
    expect(addProgram(a, ["M1", "M5"])).toBe(a);
    expect(addProgram(a, ["M4", "M1"])).toBe(a); // такая уже есть — П1
    expect(addProgram(a, [])).toBe(a);
  });
  it("имя программы результата — по составу, порядок кодов не важен", () => {
    expect(programName(DISSERTATION_PROGRAMS, ["M4", "M2", "M1"])).toBe("П2");
    expect(programName(DISSERTATION_PROGRAMS, ["M6"])).toBe("");
  });
});

describe("ввод наблюдений отказов", () => {
  const f: ObsForm = { name: "10 лет", years: 10, total: 3, byGroup: { trafos: 0, lines: null } };
  it("набор главы 3 (3 отказа за 10 лет, трансформаторов 0) — верен", () => {
    expect(obsError(f)).toBeNull();
    expect(byGroupOf(f)).toEqual({ trafos: 0 });
  });
  it("ошибки ввода", () => {
    expect(obsError({ ...f, years: 0 })).toMatch(/лет/);
    expect(obsError({ ...f, total: 2.5 })).toMatch(/общее/);
    expect(obsError({ ...f, byGroup: { lines: 2, breakers: 2 } })).toMatch(/больше, чем всего/);
  });
});

describe("графики раздела", () => {
  it("эффект мероприятий: точки подписаны, выше средней линии — другим цветом", () => {
    const { container } = render(
      <Scatter
        label="эффект"
        xLabel="ΔSAIDI"
        yLabel="ΔR"
        points={[
          { code: "M1", x: 0.1, y: 0.004, title: "" },
          { code: "M5", x: 0.24, y: 0.004, title: "" },
        ]}
      />,
    );
    const fill = (code: string) =>
      container.querySelector(`[data-point="${code}"] circle`)?.getAttribute("fill");
    expect(container.textContent).toContain("M1");
    expect(fill("M1")).not.toBe(fill("M5"));
  });
  it("распределения: столбцы гистограммы и кривая", () => {
    const { container } = render(
      <HistCurve
        title="ВЛ"
        label="ВЛ"
        x={[0.5, 1.5, 2.5]}
        hist={[0.2, 0.5, 0.3]}
        curve={[0.3, 0.4, 0.3]}
        width={1}
        marks={[{ x: 1, label: "λлит", color: "#666" }]}
      />,
    );
    expect(container.querySelectorAll("rect")).toHaveLength(3);
    expect(container.querySelector("path")?.getAttribute("d")).toMatch(/^M.*L.*L/);
  });
});
