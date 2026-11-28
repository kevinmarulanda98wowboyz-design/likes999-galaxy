import type { CSSProperties, ReactNode } from "react";

type ReactionIconProps = {
  name: string;
  size?: number;
  className?: string;
  style?: CSSProperties;
};

function Frame({ children, size, className, style }: { children: ReactNode; size: number; className?: string; style?: CSSProperties }) {
  return (
    <svg
      className={className}
      style={style}
      width={size}
      height={size}
      viewBox="0 0 32 32"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      aria-hidden="true"
      focusable="false"
    >
      {children}
    </svg>
  );
}

/**
 * Custom GRIID reaction illustrations. They are original vector shapes, not
 * Facebook assets and not keyboard emoji/Unicode glyphs.
 */
export function ReactionIcon({ name, size = 20, className, style }: ReactionIconProps) {
  switch (name) {
    case "like":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#E7F0FF" />
          <rect x="6.7" y="14.3" width="3.7" height="10.4" rx="1.4" fill="#1D6FD1" />
          <path
            d="M12.2 14.2h3.1l1.1-4.5c.2-.9.9-1.5 1.8-1.5h.3c.9 0 1.6.8 1.4 1.7l-.8 4.3h3.1c1.2 0 2.1 1.1 1.8 2.2l-1.2 6.2c-.2.9-1 1.6-2 1.6h-5.1c-.7 0-1.3-.2-1.8-.7l-2.6-2.4c-.5-.5-.5-1.3 0-1.8l1.4-1.4c.2-.2.4-.3.7-.3Z"
            fill="#2D8CFF"
          />
          <path d="M13.4 15.7h4.9" stroke="#8DC2FF" strokeWidth="1.1" strokeLinecap="round" />
        </Frame>
      );
    case "love":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#FFE8EC" />
          <path
            d="M16 25.1s-8.1-4.8-8.1-10.6c0-3 2.2-5.1 5-5.1 1.6 0 3 .8 3.9 2.1.9-1.3 2.3-2.1 3.9-2.1 2.8 0 5 2.1 5 5.1 0 5.8-8.1 10.6-8.1 10.6Z"
            fill="#F2536D"
          />
          <path d="M10.2 12.2c.3-1.1 1.2-1.8 2.4-1.8" stroke="#FFB3C0" strokeWidth="1.4" strokeLinecap="round" />
        </Frame>
      );
    case "care":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#FFF1E0" />
          <path
            d="M16 23.2s-6.5-3.8-6.5-8.5c0-2.4 1.7-4.1 4-4.1 1.3 0 2.4.6 3.1 1.7.7-1.1 1.8-1.7 3.1-1.7 2.3 0 4 1.7 4 4.1 0 4.7-6.5 8.5-6.5 8.5Z"
            fill="#F7B267"
          />
          <path d="M7.2 19.2c1.4-.5 2.8.2 3.3 1.6l.7 1.8" stroke="#D8893F" strokeWidth="1.7" strokeLinecap="round" />
          <path d="M24.8 19.2c-1.4-.5-2.8.2-3.3 1.6l-.7 1.8" stroke="#D8893F" strokeWidth="1.7" strokeLinecap="round" />
        </Frame>
      );
    case "haha":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#FFF4C2" />
          <circle cx="16" cy="16" r="11.2" fill="#F6C445" />
          <path d="M10.7 12.2c.8-1.2 2.1-1.6 3.2-.9" stroke="#6B4B00" strokeWidth="1.6" strokeLinecap="round" />
          <path d="M21.3 12.2c-.8-1.2-2.1-1.6-3.2-.9" stroke="#6B4B00" strokeWidth="1.6" strokeLinecap="round" />
          <circle cx="12.4" cy="15" r="1.3" fill="#6B4B00" />
          <circle cx="19.6" cy="15" r="1.3" fill="#6B4B00" />
          <path d="M11.2 18.1c1.5 3.1 3.2 4.6 4.8 4.6s3.3-1.5 4.8-4.6H11.2Z" fill="#6B4B00" />
          <path d="M14.2 21.9c.7.6 1.4.9 1.8.9s1.1-.3 1.8-.9" fill="#F2536D" />
        </Frame>
      );
    case "wow":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#FFF4C2" />
          <circle cx="16" cy="16" r="11.2" fill="#F6C445" />
          <circle cx="12.2" cy="14.3" r="1.5" fill="#6B4B00" />
          <circle cx="19.8" cy="14.3" r="1.5" fill="#6B4B00" />
          <ellipse cx="16" cy="20" rx="3.1" ry="3.8" fill="#6B4B00" />
          <ellipse cx="16" cy="21" rx="1.6" ry="1.9" fill="#F2536D" />
          <path d="M10.2 10.8c.8-.8 1.9-1 2.9-.5M21.8 10.8c-.8-.8-1.9-1-2.9-.5" stroke="#6B4B00" strokeWidth="1.3" strokeLinecap="round" />
        </Frame>
      );
    case "sad":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#E7F0FF" />
          <circle cx="16" cy="16" r="11.2" fill="#5B9BD5" />
          <circle cx="12.2" cy="14" r="1.3" fill="#163A5F" />
          <circle cx="19.8" cy="14" r="1.3" fill="#163A5F" />
          <path d="M11.2 22.2c1.1-2.1 2.7-3.2 4.8-3.2s3.7 1.1 4.8 3.2" stroke="#163A5F" strokeWidth="1.7" strokeLinecap="round" />
          <path d="M22.8 16.2c0 1.5-.9 2.7-2 2.7s-2-1.2-2-2.7c0-1.6 2-3.7 2-3.7s2 2.1 2 3.7Z" fill="#9ED6FF" />
        </Frame>
      );
    case "angry":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#FFE5DF" />
          <circle cx="16" cy="16" r="11.2" fill="#E4572E" />
          <path d="M9.8 11.2l4 1.5M22.2 11.2l-4 1.5" stroke="#6B1E12" strokeWidth="1.8" strokeLinecap="round" />
          <circle cx="12.2" cy="15.1" r="1.3" fill="#6B1E12" />
          <circle cx="19.8" cy="15.1" r="1.3" fill="#6B1E12" />
          <path d="M11.2 22.2c1.1-1.8 2.7-2.7 4.8-2.7s3.7.9 4.8 2.7" stroke="#6B1E12" strokeWidth="1.7" strokeLinecap="round" />
          <path d="M9.2 19.1h4.1M18.7 19.1h4.1" stroke="#FFB29D" strokeWidth="1.2" strokeLinecap="round" />
        </Frame>
      );
    case "fire":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#FFF0E0" />
          <path d="M17.2 4.8c.6 4.4-2.8 5.4-2.8 8.5 0 1.2.6 2 1.4 2.4-.2-2.2 1-3.6 2.5-4.5 2.3 2.4 3.5 4.9 3.5 7.6 0 3.6-2.6 6.4-6.1 6.4-3.7 0-6.4-2.8-6.4-6.5 0-4.5 3.6-7.7 7.9-13.9Z" fill="#FF9A3D" />
          <path d="M15.9 16.2c1.9 1.8 2.8 3.4 2.8 5.1 0 1.8-1.2 3.1-2.9 3.1s-2.9-1.2-2.9-2.9c0-1.9 1.2-3.4 3-5.3Z" fill="#FFD166" />
        </Frame>
      );
    case "clap":
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#E7F7FF" />
          <path d="M9.2 18.7c1.9-2.7 4.1-4.3 6.1-5.2l1.4 2.1-4.7 5.2c-1.2 1.3-2.8 1.2-3.5.3-.5-.7-.3-1.6.7-2.4Z" fill="#8FD0FF" />
          <path d="M22.8 18.7c-1.9-2.7-4.1-4.3-6.1-5.2l-1.4 2.1 4.7 5.2c1.2 1.3 2.8 1.2 3.5.3.5-.7.3-1.6-.7-2.4Z" fill="#4EA8D8" />
          <path d="M12 8.2l.8 2.1M16 7.2v2.2M20 8.2l-.8 2.1" stroke="#4EA8D8" strokeWidth="1.5" strokeLinecap="round" />
        </Frame>
      );
    default:
      return (
        <Frame size={size} className={className} style={style}>
          <circle cx="16" cy="16" r="15" fill="#EEF2F7" />
          <circle cx="16" cy="16" r="11" fill="#B8C4D6" />
          <path d="M11 20c1.4-1.5 3-2.2 5-2.2s3.6.7 5 2.2" stroke="#FFFFFF" strokeWidth="1.7" strokeLinecap="round" />
        </Frame>
      );
  }
}
