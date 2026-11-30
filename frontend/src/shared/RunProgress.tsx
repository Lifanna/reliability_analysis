// Индикатор хода фонового расчёта: название, сообщение сервера, доля выполнения, время или «готовый результат».
import type { Run } from "../api/types";
import { fmt } from "./format";

export function RunProgress({ title, run, busy }: { title: string; run: Run | undefined; busy?: boolean }) {
  if (!run && !busy) return null;
  const pct = Math.round((run?.status === "done" ? 1 : (run?.progress ?? 0)) * 100);
  return (
    <div className="text-xs">
      <div className="flex justify-between gap-2">
        <span className="font-semibold">{title}</span>
        <span className="text-gray-500">
          {run?.status === "done"
            ? run.cached
              ? "готовый результат (без пересчёта)"
              : `готово за ${fmt(run.duration_s ?? 0, 1)} с`
            : run?.status === "error"
              ? "ошибка"
              : `${run?.message ?? "в очереди"}… ${pct} %`}
        </span>
      </div>
      <div className="mt-0.5 h-1.5 overflow-hidden rounded bg-gray-200">
        <div
          className={run?.status === "error" ? "h-full bg-red-500" : "h-full bg-accent transition-all"}
          style={{ width: `${pct}%` }}
        />
      </div>
    </div>
  );
}
