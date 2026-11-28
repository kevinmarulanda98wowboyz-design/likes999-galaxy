import { useId, type SelectHTMLAttributes } from "react";
import styles from "../../styles/components.module.css";

export type GriidSelectOption = {
  value: string;
  label: string;
  disabled?: boolean;
};

export type GriidSelectProps = SelectHTMLAttributes<HTMLSelectElement> & {
  label?: string;
  hint?: string;
  error?: string;
  options: GriidSelectOption[];
  fieldClassName?: string;
};

export function GriidSelect({
  label,
  hint,
  error,
  options,
  fieldClassName = "",
  className = "",
  id,
  ...props
}: GriidSelectProps) {
  const generatedId = useId();
  const selectId = id ?? generatedId;
  const hintId = hint ? `${selectId}-hint` : undefined;
  const errorId = error ? `${selectId}-error` : undefined;

  return (
    <div className={`${styles.field} ${fieldClassName}`.trim()}>
      {label ? (
        <label className={styles.label} htmlFor={selectId}>
          {label}
        </label>
      ) : null}
      <select
        {...props}
        id={selectId}
        className={`${styles.select} ${error ? styles.inputWrapError : ""} ${className}`.trim()}
        aria-invalid={error ? true : undefined}
        aria-describedby={[hintId, errorId].filter(Boolean).join(" ") || undefined}
      >
        {options.map((option) => (
          <option key={option.value} value={option.value} disabled={option.disabled}>
            {option.label}
          </option>
        ))}
      </select>
      {hint ? <span id={hintId} className={styles.hint}>{hint}</span> : null}
      {error ? <span id={errorId} className={styles.error} role="alert">{error}</span> : null}
    </div>
  );
}
