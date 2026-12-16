import { Icon } from "../../../components/foundation/Icon";
import styles from "../../styles/components.module.css";

export type GriidSearchBarProps = {
  value?: string;
  onChange?: (value: string) => void;
  onClear?: () => void;
  onSubmit?: (value: string) => void;
  placeholder?: string;
  label?: string;
  disabled?: boolean;
  autoFocus?: boolean;
  className?: string;
};

export function GriidSearchBar({
  value = "",
  onChange,
  onClear,
  onSubmit,
  placeholder = "Buscar jugadores, clanes o publicaciones",
  label = "Buscar",
  disabled = false,
  autoFocus = false,
  className = ""
}: GriidSearchBarProps) {
  return (
    <form
      className={`${styles.inputWrap} ${className}`.trim()}
      role="search"
      onSubmit={(event) => {
        event.preventDefault();
        onSubmit?.(value);
      }}
    >
      <span className={styles.leadingIcon}>
        <Icon name="search" size={20} />
      </span>
      <input
        className={styles.input}
        type="search"
        value={value}
        onChange={(event) => onChange?.(event.target.value)}
        placeholder={placeholder}
        aria-label={label}
        disabled={disabled}
        autoFocus={autoFocus}
      />
      {value ? (
        <button
          type="button"
          className={styles.closeButton}
          onClick={() => {
            onChange?.("");
            onClear?.();
          }}
          aria-label="Limpiar búsqueda"
        >
          <Icon name="close" size={18} />
        </button>
      ) : null}
    </form>
  );
}
