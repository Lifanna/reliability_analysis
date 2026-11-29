// Проверки Testing Library (toBeInTheDocument и др.) — и для expect из модуля vitest, и для глобального expect
// (globals: true): в vitest 5 это могут быть разные объекты.
import * as matchers from "@testing-library/jest-dom/matchers";
import { expect } from "vitest";

expect.extend(matchers);
const g = globalThis as { expect?: { extend?: (m: typeof matchers) => void } };
if (g.expect && g.expect !== (expect as unknown)) g.expect.extend?.(matchers);
