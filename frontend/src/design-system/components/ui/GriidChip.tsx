import type { ReactNode } from "react";
import styles from "../../styles/components.module.css";

export type GriidChipProps = {
  children: ReactNode;
  selected?: boolean;
  disabled?: boolean;
  onClick?: () => void;
  title?: string;
  className?: string;
};

export function GriidChip({ children, selected = false, disabled = false, onClick, title, className = "" }: GriidChipProps) {
  return (
    <button
      type="button"
      className={`${styles.chip} ${selected ? styles.chipSelected : ""} ${className}`.trim()}
      aria-pressed={selected}
      disabled={disabled}
      title={title}
      onClick={onClick}
    >
      {children}
    </button>
  );
}
