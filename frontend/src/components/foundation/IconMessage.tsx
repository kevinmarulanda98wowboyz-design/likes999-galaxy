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
        d="M12 3.2c-4.9 0-8.8 3.6-8.8 8.1 0 2.5 1.2 4.7 3.1 6.1v3.4l3-1.7c.9.2 1.8.3 2.7.3 4.9 0 8.8-3.6 8.8-8.1S16.9 3.2 12 3.2Z"
        fill={filled ? `url(#${gradientId})` : "none"}
        stroke={filled ? "none" : "currentColor"}
        strokeWidth="1.5"
        strokeLinejoin="round"
      />
      <path
        d="M13.5 8.4 9.2 13.3h2.8l-1.5 3.1 4.3-4.9h-2.8l1.5-3.1Z"
        fill={filled ? "#fff" : "currentColor"}
        stroke="none"
      />
    </svg>
  );
};
