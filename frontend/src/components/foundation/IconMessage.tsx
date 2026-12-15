import { useId } from "react";
import type { IconProps } from "./iconProps";

export const IconMessage = ({ filled = false, size = 24, ...p }: IconProps) => {
  const gradientId = `msg-${useId().replace(/:/g, "")}`;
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
        <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
          <stop offset="0" stopColor="#B79CFF" />
          <stop offset=".55" stopColor="#8B5CF6" />
          <stop offset="1" stopColor="#6D28D9" />
        </linearGradient>
      </defs>
      <path
        d="M7 3.5h10A3.5 3.5 0 0 1 20.5 7v6A3.5 3.5 0 0 1 17 16.5h-6l-4.5 3v-3H7A3.5 3.5 0 0 1 3.5 13V7A3.5 3.5 0 0 1 7 3.5Z"
        fill={filled ? `url(#${gradientId})` : "none"}
        stroke={filled ? "none" : "currentColor"}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M13.3 6.6 9 11.5h2.8l-1.4 3.1 4.3-4.9h-2.8l1.4-3.1Z"
        fill={filled ? "#fff" : "currentColor"}
        stroke="none"
      />
    </svg>
  );
};
