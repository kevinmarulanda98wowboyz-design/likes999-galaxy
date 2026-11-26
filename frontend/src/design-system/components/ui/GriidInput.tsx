import { useId, type InputHTMLAttributes, type ReactNode } from "react";
import styles from "../../styles/components.module.css";

export type GriidInputProps = Omit<InputHTMLAttributes<HTMLInputElement>, "size"> & {
  label?: string;
  hint?: string;
  error?: string;
  leadingIcon?: ReactNode;
  trailing?: ReactNode;
  fieldClassName?: string;
};

export function GriidInput({
  label,
  hint,
  error,
  leadingIcon,
  trailing,
  fieldClassName = "",
  className = "",
  id,
  ...props
}: GriidInputProps) {
  const generatedId = useId();
  const inputId = id ?? generatedId;
  const hintId = hint ? `${inputId}-hint` : undefined;
  const errorId = error ? `${inputId}-error` : undefined;
  const describedBy = [hintId, errorId].filter(Boolean).join(" ") || undefined;

  return (
    <div className={`${styles.field} ${fieldClassName}`.trim()}>
      {label ? (
        <label className={styles.label} htmlFor={inputId}>
          {label}
        </label>
      ) : null}
      <div className={`${styles.inputWrap} ${error ? styles.inputWrapError : ""}`.trim()}>
        {leadingIcon ? <span className={styles.leadingIcon}>{leadingIcon}</span> : null}
        <input
          {...props}
          id={inputId}
          className={`${styles.input} ${className}`.trim()}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
        />
        {trailing ? <span className={styles.trailingIcon}>{trailing}</span> : null}
      </div>
      {hint ? <span id={hintId} className={styles.hint}>{hint}</span> : null}
      {error ? <span id={errorId} className={styles.error} role="alert">{error}</span> : null}
    </div>
  );
}
