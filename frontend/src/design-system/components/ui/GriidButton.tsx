import type { ButtonHTMLAttributes, ReactNode } from "react";
import styles from "../../styles/components.module.css";

export type GriidButtonVariant = "primary" | "secondary" | "outline" | "ghost" | "destructive";
export type GriidButtonSize = "sm" | "md" | "lg";

export type GriidButtonProps = ButtonHTMLAttributes<HTMLButtonElement> & {
  children?: ReactNode;
  variant?: GriidButtonVariant;
  size?: GriidButtonSize;
  loading?: boolean;
  fullWidth?: boolean;
  iconOnly?: boolean;
  icon?: ReactNode;
};

export function GriidButton({
  children,
  variant = "primary",
  size = "md",
  loading = false,
  fullWidth = false,
  iconOnly = false,
  icon,
  className = "",
  disabled,
  type = "button",
  ...props
}: GriidButtonProps) {
  const classes = [
    styles.button,
    styles[variant],
    styles[size],
    fullWidth ? styles.fullWidth : "",
    iconOnly ? styles.iconOnly : "",
    loading ? styles.loading : "",
    className
  ]
    .filter(Boolean)
    .join(" ");

  return (
    <button
      {...props}
      type={type}
      className={classes}
      disabled={disabled || loading}
      aria-busy={loading || undefined}
    >
      {loading ? <span className={styles.spinner} aria-hidden="true" /> : icon}
      {!iconOnly ? children : null}
    </button>
  );
}
