import { fmt, fmtg, parseNum } from "./format";

describe("десятичная запятая", () => {
  it("форматирует числа с запятой", () => {
    expect(fmt(0.311, 3)).toBe("0,311");
    expect(fmt(2.4821)).toBe("2,48");
    expect(fmtg(0.015)).toBe("0,015");
    expect(fmtg(16)).toBe("16");
    expect(fmt(null)).toBe("—");
  });
  it("принимает при вводе запятую и точку", () => {
    expect(parseNum("0,5")).toBe(0.5);
    expect(parseNum("1.05")).toBe(1.05);
    expect(parseNum(" 3,7 ")).toBe(3.7);
    expect(parseNum("")).toBeNull();
    expect(parseNum("abc")).toBeNull();
  });
});
