import { fireEvent, render, screen } from "@testing-library/react";
import { toCsv } from "../csv";
import { GroupedBars, Heatmap, HBars, LineChart, Tornado } from "./charts";
import { ticks } from "./core";

describe("выгрузка CSV", () => {
  it("разделитель «;», десятичная запятая, кавычки при необходимости", () => {
    expect(
      toCsv(
        ["Узел", "U, ч/год"],
        [
          ["КТП-101 [8]", 1.914],
          ["a;b", null],
        ],
      ),
    ).toBe('Узел;U, ч/год\r\nКТП-101 [8];1,914\r\n"a;b";');
  });
});

describe("графики", () => {
  it("«круглые» деления шкалы", () => {
    expect(ticks(0, 1, 5)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]);
    expect(ticks(0, 12, 8)).toEqual([0, 2, 4, 6, 8, 10, 12]);
  });

  it("функция превышения: отметки норматива и SAIDI₉₀, подсказка при наведении", () => {
    const { container } = render(
      <LineChart
        label="Функция превышения"
        series={[
          { name: "с учётом погоды", x: [0, 2, 4, 6], y: [0.8, 0.4, 0.2, 0.1] },
          { name: "без учёта погоды", x: [0, 2, 4, 6], y: [0.8, 0.42, 0.21, 0.1], dash: true },
        ]}
        markers={[
          { x: 3.7, label: "норматив 3,7 ч, R = 0,227" },
          { x: 6.1, label: "SAIDI₉₀ = 6,1 ч" },
        ]}
        xLabel="SAIDI за год, ч"
        yLabel="P(SAIDI > s)"
        yMax={1}
      />,
    );
    expect(screen.getByText("норматив 3,7 ч, R = 0,227")).toBeInTheDocument();
    expect(screen.getByText("без учёта погоды")).toBeInTheDocument(); // легенда при двух рядах
    const overlay = container.querySelector("rect[fill='transparent']")!;
    fireEvent.mouseMove(overlay, { clientX: 10, clientY: 10 });
    expect(screen.getByText(/с учётом погоды: 0,800/)).toBeInTheDocument();
  });

  it("тепловая карта месяц × час: 288 ячеек с подсказками", () => {
    const rows = Array.from({ length: 12 }, () => Array.from({ length: 24 }, () => 0.5));
    const { container } = render(
      <Heatmap
        rows={rows}
        rowLabels={["янв", "фев", "мар", "апр", "май", "июн", "июл", "авг", "сен", "окт", "ноя", "дек"]}
        label="Карта"
      />,
    );
    const cells = container.querySelectorAll("[data-cell]");
    expect(cells).toHaveLength(288);
    expect(cells[0]!.querySelector("title")!.textContent).toContain("0,50");
  });

  it("столбцы, рейтинг ΔR и «торнадо» подписаны значениями с запятой", () => {
    render(
      <GroupedBars
        label="U по узлам"
        categories={["КТП-101", "КТП-102"]}
        series={[
          { name: "U⁰", values: [2.44, 4.07] },
          { name: "U", values: [1.91, 3.17] },
        ]}
        notes={["Кр = 0,99", "Кр = 0,52"]}
        yLabel="U, ч/год"
      />,
    );
    expect(screen.getByText("Кр = 0,52")).toBeInTheDocument();
    render(<HBars label="ΔR" items={[{ name: "ВЛ Ф-2, уч. 1", value: 0.0991 }]} xLabel="ΔR" />);
    expect(screen.getByText("0,0991")).toBeInTheDocument();
    render(<Tornado label="Торнадо" base={0.051} rows={[{ name: "θ ВЛ", r_low: 0.0202, r_high: 0.1045 }]} />);
    expect(screen.getByText("базовое R = 0,0510")).toBeInTheDocument();
  });
});
