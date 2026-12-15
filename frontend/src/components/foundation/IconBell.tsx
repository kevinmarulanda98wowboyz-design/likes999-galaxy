import { useId } from "react";
import type { IconProps } from "./iconProps";

export const IconBell = ({ filled = false, size = 24, ...p }: IconProps) => {
  const gradientId = `bell-${useId().replace(/:/g, "")}`;
  return (
    <svg
      viewBox="0 0 24 24"
      width={size}
      height={size}
      focusable="false"
      aria-hidden="true"
      data-filled={filled ? "true" : undefined}
      {...p}
    >
      <defs>
        <linearGradient id={gradientId} x1="0" y1="0" x2=".4" y2="1">
          <stop offset="0" stopColor="#F6C86B" />
          <stop offset="1" stopColor="#B07A1F" />
        </linearGradient>
      </defs>
      <path
        d="M10.9 2.9a1.1 1.1 0 0 1 2.2 0"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
      <path
        d="M12 4.1c-2.9 0-5.1 2.2-5.1 4.9v3.2c0 .8-.3 1.5-.9 2.1l-1.1 1.1c-.5.5-.2 1.4.5 1.4h13.2c.7 0 1-.9.5-1.4l-1.1-1.1c-.6-.6-.9-1.3-.9-2.1V9c0-2.7-2.2-4.9-5.1-4.9Z"
        fill={filled ? `url(#${gradientId})` : "none"}
        stroke={filled ? "none" : "currentColor"}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M9.9 18.5a2.2 2.2 0 0 0 4.2 0"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
};
