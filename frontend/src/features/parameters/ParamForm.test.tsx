import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import type { MethodParams } from "../../api/types";
import diss from "../../test/dissertation-params.json";
import { ParamForm } from "./ParametersPage";

const reference = diss.params as MethodParams;

describe("ParamForm", () => {
  it("показывает значения с запятой и значения диссертации", () => {
    render(<ParamForm values={reference} reference={reference} onChange={() => {}} showAdvanced={false} />);
    expect((screen.getByLabelText("Напряжение шин 10 кВ ЦП") as HTMLInputElement).value).toBe("1,05");
    expect(screen.getAllByText(/диссертация: 3,7/).length).toBeGreaterThan(0);
  });
  it("ввод с запятой передаёт число; изменённый параметр выделяется", async () => {
    const onChange = vi.fn();
    const values = { ...reference, q_bad: 0.7 };
    render(<ParamForm values={values} reference={reference} onChange={onChange} showAdvanced={false} />);
    const tau = screen.getByLabelText("Среднее время переключений τ");
    await userEvent.clear(tau);
    await userEvent.type(tau, "0,5");
    expect(onChange).toHaveBeenLastCalledWith("t_switch_h", 0.5);
    const row = screen.getByLabelText("Доля отказов ВЛ в непогоду q").closest("tr")!;
    expect(row.getAttribute("data-changed")).toBe("1");
  });
});
