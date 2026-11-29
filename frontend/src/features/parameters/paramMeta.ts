// Описание параметров метода для формы: подпись, единица, пояснение, группа (обозначения — как в диссертации).

export interface ParamMeta {
  key: string;
  label: string;
  unit?: string;
  hint: string;
  kind: "num" | "int" | "bool" | "enum";
  options?: { value: string; label: string }[];
  advanced?: boolean;
}

export interface ParamGroup {
  title: string;
  items: ParamMeta[];
}

export const PARAM_GROUPS: ParamGroup[] = [
  {
    title: "К1 — допустимость перевода на резерв по режиму (2.12)–(2.16)",
    items: [
      {
        key: "check_power_flow",
        label: "Проверять режим при переводе",
        kind: "bool",
        hint: "Расчёт режима (обратный/прямой ход) для каждого часа года; выключено — перевод всегда допустим (π = 1)",
      },
      {
        key: "u_bus_pu",
        label: "Напряжение шин 10 кВ ЦП",
        unit: "о.е.",
        kind: "num",
        hint: "Поддерживается РПН (диссертация: 1,05)",
      },
      {
        key: "u_min_pu",
        label: "Наименьшее допустимое напряжение",
        unit: "о.е.",
        kind: "num",
        hint: "Ограничение (2.12): U ≥ Umin",
      },
      {
        key: "u_max_pu",
        label: "Наибольшее допустимое напряжение",
        unit: "о.е.",
        kind: "num",
        hint: "Ограничение (2.12): U ≤ Umax",
      },
      {
        key: "cos_phi",
        label: "Коэффициент мощности нагрузки cos φ",
        kind: "num",
        hint: "Реактивная мощность Q = P·tg φ",
      },
      {
        key: "pi_weighting",
        label: "Веса часов в π (2.14)",
        kind: "enum",
        hint: "Равные — как в табл. 2.7, 2.8, 3.9; по интенсивности К3 — табл. 2.12",
        options: [
          { value: "uniform", label: "равные" },
          { value: "intensity", label: "по интенсивности отказов λ(h)" },
        ],
      },
      {
        key: "pf_iterations",
        label: "Итерации обратного/прямого хода",
        kind: "int",
        hint: "Число итераций расчёта режима",
        advanced: true,
      },
    ],
  },
  {
    title: "К2 — длительность перерыва (2.8), (2.17)–(2.21)",
    items: [
      {
        key: "t_switch_h",
        label: "Среднее время переключений τ",
        unit: "ч",
        kind: "num",
        hint: "Локализация и перевод на резерв (диссертация: 1 ч)",
      },
      {
        key: "t_switch_cv",
        label: "Коэффициент вариации ν(τ)",
        kind: "num",
        hint: "Логнормальный закон (2.17)",
      },
      {
        key: "line_repair_cv",
        label: "ν времени восстановления ВЛ",
        kind: "num",
        hint: "Логнормальный закон (2.17), ВЛ",
      },
      {
        key: "other_repair_cv",
        label: "ν времени восстановления оборудования",
        kind: "num",
        hint: "ТР, шины, КТП, выключатели",
      },
      {
        key: "deterministic_times",
        label: "Постоянные τ и r (классический расчёт)",
        kind: "bool",
        hint: "Для сверки с RBTS Bus 2",
      },
      {
        key: "count_switching_in_lambda",
        label: "Перерывы на время переключений входят в λ узла",
        kind: "bool",
        hint: "Как в FMEA (Billinton–Allan)",
      },
      {
        key: "ens_horizon_h",
        label: "Горизонт свёртки ENS",
        unit: "ч",
        kind: "int",
        hint: "(2.20): учитываемая длительность перерыва",
        advanced: true,
      },
    ],
  },
  {
    title: "К3 — нестационарная интенсивность отказов (2.24)–(2.28)",
    items: [
      {
        key: "p_bad",
        label: "Доля часов неблагоприятной погоды p",
        kind: "num",
        hint: "Синтетический метеоряд (до загрузки ERA5); диссертация: 0,02",
      },
      {
        key: "q_bad",
        label: "Доля отказов ВЛ в непогоду q",
        kind: "num",
        hint: "(2.25): g = q/p в непогоду; диссертация: 0,5",
      },
      {
        key: "m_bad",
        label: "Удлинение ремонта ВЛ в непогоду m",
        unit: "раз",
        kind: "num",
        hint: "(2.26); диссертация: 2",
      },
      {
        key: "d_bad_h",
        label: "Средняя длительность эпизода непогоды",
        unit: "ч",
        kind: "num",
        hint: "Диссертация: 12 ч",
      },
      {
        key: "alpha",
        label: "Темп старения α",
        unit: "1/год",
        kind: "num",
        hint: "A = 1 + α(y − y₀); диссертация: 0,02",
      },
      {
        key: "base_year",
        label: "Базовый год y₀",
        kind: "int",
        hint: "Год, к которому отнесены литературные λ",
      },
      {
        key: "weather_years",
        label: "Длина метеоряда",
        unit: "лет",
        kind: "int",
        hint: "Число погодных лет в К4",
      },
      {
        key: "weather_seed",
        label: "Начальное число генератора погоды",
        kind: "int",
        hint: "Фиксирует синтетический ряд",
        advanced: true,
      },
      {
        key: "season_amplitude",
        label: "Сезонность непогоды",
        kind: "num",
        hint: "Амплитуда (максимум — зима)",
        advanced: true,
      },
      {
        key: "season_peak_day",
        label: "День года максимума непогоды",
        kind: "int",
        hint: "",
        advanced: true,
      },
    ],
  },
  {
    title: "К4 — распределение годовых показателей (2.35)–(2.42)",
    items: [
      {
        key: "saidi_norm_h",
        label: "Норматив SAIDI Sн",
        unit: "ч",
        kind: "num",
        hint: "R = P(SAIDI > Sн); 3,7 ч — реквизиты приказа уточняются",
      },
      {
        key: "k4_samples",
        label: "Объём выборки на погодный год",
        kind: "int",
        hint: "Выборка «тяжести» одного отказа",
      },
      {
        key: "k4_seed",
        label: "Начальное число генератора",
        kind: "int",
        hint: "Фиксирует случайные выборки",
        advanced: true,
      },
      {
        key: "k4_dx_h",
        label: "Шаг сетки SAIDI",
        unit: "ч",
        kind: "num",
        hint: "БПФ (2.38); диссертация: 0,005",
        advanced: true,
      },
      { key: "k4_grid", label: "Длина сетки", kind: "int", hint: "Степень двойки", advanced: true },
      { key: "k4_saifi_dx", label: "Шаг сетки SAIFI", kind: "num", hint: "", advanced: true },
    ],
  },
  {
    title: "Глава 3 — выключатели как отказывающие элементы (3.4)–(3.5)",
    items: [
      {
        key: "switches_fail",
        label: "Выключатели отказывают",
        kind: "bool",
        hint: "10 кВ: λ = 0,01 1/год, 10 ч; 110 кВ: 0,01 1/год, 20 ч (табл. 3.6)",
      },
    ],
  },
];
