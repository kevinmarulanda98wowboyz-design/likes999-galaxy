import { Icon } from "../../../components/foundation/Icon";
import { useRemoteConfig } from "../../../lib/remoteConfig";
import styles from "./navigation.module.css";

export type GriidNavId = "inicio" | "explorar" | "crear" | "comunidad" | "vip";

export type GriidNavItem = {
  id: GriidNavId;
  label: string;
  icon: string;
  href?: string;
};

export const GRIID_NAV_ITEMS: GriidNavItem[] = [
  { id: "inicio", label: "Inicio", icon: "sports_esports" },
  { id: "explorar", label: "Explorar", icon: "explore" },
  { id: "crear", label: "Crear", icon: "add" },
  { id: "comunidad", label: "Comunidad", icon: "groups" },
  { id: "vip", label: "VIP", icon: "workspace_premium" }
];

export type GriidBottomNavProps = {
  active?: GriidNavId;
  items?: GriidNavItem[];
  onCreate?: () => void;
  onNavigate?: (id: GriidNavId) => void;
  onPrefetch?: (id: GriidNavId) => void;
  className?: string;
  hidden?: boolean;
};

export function GriidBottomNav({
  active,
  items = GRIID_NAV_ITEMS,
  onCreate,
  onNavigate,
  onPrefetch,
  className = "",
  hidden = false
}: GriidBottomNavProps) {
  const { copy } = useRemoteConfig();
  return (
    <nav
      className={`${styles.nav} ${hidden ? styles.navHidden : ""} ${className}`.trim()}
      aria-label="Navegación principal"
      data-nav-hidden={hidden ? "true" : undefined}
    >
      <div className={styles.navInner}>
        {items.map((item) => {
          if (item.id === "crear") {
            return (
              <div className={styles.createWrap} key={item.id}>
                <button
                  type="button"
                  className={styles.create}
                  onClick={onCreate}
                  onPointerEnter={() => onPrefetch?.(item.id)}
                  onPointerDown={() => onPrefetch?.(item.id)}
                  aria-label="Crear contenido"
                >
                  <Icon name="add" size={28} />
                </button>
              </div>
            );
          }

          const isActive = active === item.id;
          const label = copy(`nav.${item.id}`, item.label);
          return (
            <button
              key={item.id}
              type="button"
              className={`${styles.navItem} ${isActive ? styles.navItemActive : ""}`.trim()}
              onClick={() => onNavigate?.(item.id)}
              onPointerEnter={() => onPrefetch?.(item.id)}
              onPointerDown={() => onPrefetch?.(item.id)}
              aria-label={item.id === "vip" ? "VIP y servicios" : label}
              aria-current={isActive ? "page" : undefined}
            >
              <Icon name={item.icon} size={24} />
              <span className={styles.navLabel}>{label}</span>
              <span className={styles.indicator} aria-hidden="true" />
            </button>
          );
        })}
      </div>
    </nav>
  );
}
