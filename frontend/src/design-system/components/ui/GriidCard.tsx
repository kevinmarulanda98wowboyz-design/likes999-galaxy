import type { HTMLAttributes, ReactNode } from "react";
import styles from "../../styles/components.module.css";

export type GriidCardProps = HTMLAttributes<HTMLDivElement> & {
  children: ReactNode;
  featured?: boolean;
  interactive?: boolean;
};

export function GriidCard({
  children,
  featured = false,
  interactive = false,
  className = "",
  onClick,
  ...props
}: GriidCardProps) {
  return (
    <div
      {...props}
      className={`${styles.card} ${featured ? styles.cardFeatured : ""} ${interactive ? styles.cardInteractive : ""} ${className}`.trim()}
      onClick={onClick}
      role={interactive ? "button" : props.role}
      tabIndex={interactive ? 0 : props.tabIndex}
      onKeyDown={(event) => {
        props.onKeyDown?.(event);
        if (interactive && (event.key === "Enter" || event.key === " ")) {
          event.preventDefault();
          (event.currentTarget as HTMLElement).click();
        }
      }}
    >
      {children}
    </div>
  );
}
