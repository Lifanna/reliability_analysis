// Фоновый расчёт: запуск, опрос хода до завершения, получение полного результата.
import { api } from "./client";
import type { Run, RunIn } from "./types";

const sleep = (ms: number) => new Promise((r) => setTimeout(r, ms));

/** Запустить расчёт и дождаться результата; ``onUpdate`` — каждое обновление хода; ``cancelled`` — прекратить. */
export async function runToCompletion(
  req: RunIn,
  onUpdate: (r: Run) => void,
  cancelled: () => boolean = () => false,
): Promise<Run | null> {
  let run = await api.startRun(req);
  onUpdate(run);
  while (run.status !== "done" && run.status !== "error") {
    await sleep(600);
    if (cancelled()) return null;
    run = await api.run(run.id, false);
    onUpdate(run);
  }
  if (run.status === "done" && !run.result) run = await api.run(run.id);
  if (cancelled()) return null;
  onUpdate(run);
  return run;
}

export const runError = (r: Run) => r.error?.split("\n")[0] ?? "Ошибка расчёта";
