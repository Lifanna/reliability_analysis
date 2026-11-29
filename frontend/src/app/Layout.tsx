// Разметка страниц: заголовок с выбором проекта, версии и набора параметров, меню разделов, ограничения данных.
import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { Button, cx, ErrorBox } from "../shared/ui";
import { useProject } from "./ProjectContext";

const SECTIONS: { to: string; label: string; hint: string }[] = [
  { to: "/network", label: "Схема сети", hint: "Однолинейная схема, параметры элементов" },
  { to: "/data", label: "Исходные данные", hint: "Таблицы элементов, аппаратов, узлов; загрузка CSV" },
  { to: "/parameters", label: "Параметры метода", hint: "К1–К4: τ, ν, погода, норматив SAIDI" },
  {
    to: "/simulation",
    label: "Имитация отказа",
    hint: "«Что, если»: защита → локализация → резерв → ремонт",
  },
  { to: "/reliability", label: "Расчёт надёжности", hint: "Показатели узлов и сети, К4, ΔR, прогноз" },
  { to: "/bayes", label: "Уточнение по наблюдениям", hint: "Байесовское уточнение интенсивностей отказов" },
  { to: "/measures", label: "Мероприятия", hint: "ΔSAIDI, ΔR, программы мероприятий" },
];

const LIMITS = [
  "Метеоряд и графики нагрузки синтетические: ряд ERA5 и данные АСКУЭ пока не загружены.",
  "Параметры выключателей, коэффициенты вариации, эффекты ВЛЗ и вакуумных выключателей — литературные допущения.",
  "Норматив SAIDI 3,7 ч — реквизиты приказа уточняются.",
  "Расположение отпаек фидеров F3, F4 RBTS Bus 2 восстановлено подбором (реконструкция data/rbts_bus2).",
];

export function Layout({ children }: { children: ReactNode }) {
  const p = useProject();
  const [limitsOpen, setLimitsOpen] = useState(false);
  return (
    <div className="grid min-h-screen grid-cols-[210px_1fr] grid-rows-[auto_1fr_auto]">
      <header className="col-span-2 flex flex-wrap items-center gap-4 bg-head px-4 py-2 text-white">
        <div className="mr-auto text-[15px] font-semibold">Надёжность распределительных сетей до 110 кВ</div>
        <label>
          Проект{" "}
          <select
            className="max-w-[330px]"
            value={p.projectId ?? ""}
            onChange={(e) => p.selectProject(Number(e.target.value))}
            aria-label="Проект"
          >
            {p.projects.map((x) => (
              <option key={x.id} value={x.id}>
                {x.name}
              </option>
            ))}
          </select>
        </label>
        <label>
          Версия{" "}
          <select
            className="max-w-[330px]"
            value={p.versionId ?? ""}
            onChange={(e) => p.selectVersion(Number(e.target.value))}
            aria-label="Версия сети"
          >
            {(p.project?.versions ?? []).map((v) => (
              <option key={v.id} value={v.id}>
                {v.number}: {v.label}
                {v.frozen ? " (есть расчёты)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label>
          Параметры{" "}
          <select
            className="max-w-[330px]"
            value={p.paramSetId ?? ""}
            onChange={(e) => p.selectParamSet(Number(e.target.value))}
            aria-label="Набор параметров"
          >
            {p.paramSets.map((x) => (
              <option key={x.id} value={x.id}>
                {x.name}
              </option>
            ))}
          </select>
        </label>
      </header>
      <nav className="flex flex-col border-r border-gray-300 bg-white py-2.5">
        {SECTIONS.map((s) => (
          <NavLink
            key={s.to}
            to={s.to}
            title={s.hint}
            className={({ isActive }) =>
              cx(
                "border-l-[3px] px-4 py-2 hover:bg-indigo-50",
                isActive ? "border-accent bg-indigo-50 font-semibold" : "border-transparent",
              )
            }
          >
            {s.label}
          </NavLink>
        ))}
      </nav>
      <main className="min-w-0 p-3.5">
        <ErrorBox error={p.error} />
        {children}
      </main>
      <footer className="col-span-2 border-t border-gray-300 bg-white px-4 py-1.5 text-xs text-gray-500">
        <Button variant="link" onClick={() => setLimitsOpen(!limitsOpen)}>
          Известные ограничения данных {limitsOpen ? "▲" : "▼"}
        </Button>
        {limitsOpen && (
          <ul className="mt-1 mb-0.5 list-disc pl-5">
            {LIMITS.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        )}
      </footer>
    </div>
  );
}
