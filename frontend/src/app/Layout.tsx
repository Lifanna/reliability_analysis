// Разметка страниц: заголовок с выбором проекта, версии и набора параметров, меню разделов, ограничения данных.
import { useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { ErrorBox } from "../shared/ui";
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
    <div className="app">
      <header className="app-head">
        <div className="app-title">Надёжность распределительных сетей до 110 кВ</div>
        <label>
          Проект{" "}
          <select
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
      <nav className="app-nav">
        {SECTIONS.map((s) => (
          <NavLink
            key={s.to}
            to={s.to}
            title={s.hint}
            className={({ isActive }) => (isActive ? "active" : "")}
          >
            {s.label}
          </NavLink>
        ))}
      </nav>
      <main className="app-main">
        <ErrorBox error={p.error} />
        {children}
      </main>
      <footer className="app-foot">
        <button className="link" onClick={() => setLimitsOpen(!limitsOpen)}>
          Известные ограничения данных {limitsOpen ? "▲" : "▼"}
        </button>
        {limitsOpen && (
          <ul>
            {LIMITS.map((t) => (
              <li key={t}>{t}</li>
            ))}
          </ul>
        )}
      </footer>
    </div>
  );
}
