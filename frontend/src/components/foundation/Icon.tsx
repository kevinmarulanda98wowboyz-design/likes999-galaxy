import type { CSSProperties } from "react";

export type IconName = string;

export function Icon({
  name,
  size = 24,
  filled = false,
  className = "",
  label,
  style
}: {
  name: IconName;
  size?: number;
  filled?: boolean;
  className?: string;
  label?: string;
  style?: CSSProperties;
}) {
  const accessibility = label
    ? ({ role: "img", "aria-label": label } as const)
    : ({ "aria-hidden": true } as const);

  return (
    <span
      className={`material-symbols-outlined ${className}`.trim()}
      data-filled={filled ? "true" : undefined}
      style={{ fontSize: size, ...style }}
      {...accessibility}
    >
      {name}
    </span>
  );
}
