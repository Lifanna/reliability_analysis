// Условные обозначения под схемой: аппараты и (при имитации отказа) состояния элементов.
import type { ReactNode } from "react";
import { COLORS, type Look } from "./symbols";

function Item({ icon, children }: { icon: ReactNode; children: ReactNode }) {
  return (
    <span className="inline-flex items-center gap-1">
      {icon} {children}
    </span>
  );
}

const STATE_LABELS: Partial<Record<Look, string>> = {
  on: "под напряжением",
  off: "отключено",
  fault: "повреждено",
  zone: "зона отключения",
  restored: "восстановлено",
  reserve: "питание от резерва",
  repair: "в ремонте",
};

export function Legend({ states }: { states?: Look[] }) {
  return (
    <div className="mt-2 flex flex-wrap gap-4 text-xs text-gray-700">
      <Item
        icon={
          <svg width="26" height="12">
            <rect x="7" y="0" width="12" height="12" fill={COLORS.on} />
          </svg>
        }
      >
        выключатель (Q)
      </Item>
      <Item
        icon={
          <svg width="26" height="12">
            <line x1="2" y1="10" x2="20" y2="3" stroke={COLORS.on} strokeWidth="2" />
          </svg>
        }
      >
        разъединитель (QS)
      </Item>
      <Item
        icon={
          <svg width="26" height="12">
            <rect x="5" y="2" width="16" height="8" fill="#fff" stroke={COLORS.on} />
            <line x1="5" y1="6" x2="21" y2="6" stroke={COLORS.on} />
          </svg>
        }
      >
        предохранитель
      </Item>
      <Item
        icon={
          <svg width="34" height="12">
            <line x1="0" y1="6" x2="34" y2="6" stroke={COLORS.off} strokeWidth="2" strokeDasharray="7 5" />
          </svg>
        }
      >
        нормально разомкнутая связь (T)
      </Item>
      <Item
        icon={
          <svg width="26" height="12">
            <rect x="7" y="0" width="12" height="12" fill="#fff" stroke={COLORS.on} />
          </svg>
        }
      >
        аппарат отключён
      </Item>
      {states?.map((s) => (
        <Item
          key={s}
          icon={
            <svg width="26" height="12">
              <line x1="0" y1="6" x2="26" y2="6" stroke={COLORS[s]} strokeWidth="4" />
            </svg>
          }
        >
          {STATE_LABELS[s]}
        </Item>
      ))}
    </div>
  );
}
