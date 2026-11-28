import styles from "../../styles/components.module.css";

export type GriidTabItem = {
  id: string;
  label: string;
  badge?: string | number;
  disabled?: boolean;
};

export type GriidTabsProps = {
  items: GriidTabItem[];
  value: string;
  onChange: (id: string) => void;
  ariaLabel?: string;
  className?: string;
};

export function GriidTabs({ items, value, onChange, ariaLabel = "Secciones", className = "" }: GriidTabsProps) {
  const currentIndex = items.findIndex((item) => item.id === value);

  return (
    <div className={`${styles.tabs} ${className}`.trim()} role="tablist" aria-label={ariaLabel}>
      {items.map((item, index) => {
        const selected = item.id === value;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={selected}
            disabled={item.disabled}
            className={`${styles.tab} ${selected ? styles.tabActive : ""}`.trim()}
            onClick={() => onChange(item.id)}
            onKeyDown={(event) => {
              if (event.key !== "ArrowRight" && event.key !== "ArrowLeft") return;
              event.preventDefault();
              const delta = event.key === "ArrowRight" ? 1 : -1;
              const next = items[(index + delta + items.length) % items.length];
              if (!next.disabled) onChange(next.id);
            }}
            tabIndex={selected || (currentIndex < 0 && index === 0) ? 0 : -1}
          >
            {item.label}
            {item.badge !== undefined ? <span className={styles.chipCount}>{item.badge}</span> : null}
          </button>
        );
      })}
    </div>
  );
}
