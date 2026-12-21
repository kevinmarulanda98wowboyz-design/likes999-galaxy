import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import { asset } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useRemoteConfig } from "../../lib/remoteConfig";
import { Avatar } from "../brand/Avatar";
import { Icon } from "../foundation/Icon";
import { GriidAppShell } from "../../design-system/components/navigation/GriidAppShell";
import {
  ADMIN_NAV,
  PRIMARY_NAV,
  SECONDARY_NAV,
  isNavActive,
  navPath,
  type AdminSection,
  type NavItem
} from "./navigation";
import styles from "./AppShell.module.css";

function NavLinkItem({
  item,
  user,
  pathname,
  onNavigate,
  showBadge
}: {
  item: NavItem;
  user: ReturnType<typeof useSession>["user"];
  pathname: string;
  onNavigate?: () => void;
  showBadge?: number;
}) {
  const { copy } = useRemoteConfig();
  const active = isNavActive(pathname, item, user);
  const label = copy(`nav.${item.profile ? "perfil" : item.to.replace(/^\//, "") || "inicio"}`, item.label);
  return (
    <Link
      to={navPath(item, user)}
      className={`${styles.navItem} ${active ? styles.navItemActive : ""}`.trim()}
      aria-current={active ? "page" : undefined}
      title={label}
      onClick={onNavigate}
    >
      <Icon name={item.icon} size={22} filled={active} />
      <span className={styles.navText}>{label}</span>
      {showBadge ? <span className={styles.navBadge}>{showBadge > 9 ? "9+" : showBadge}</span> : null}
    </Link>
  );
}

function MobileNavItem({
  item,
  user,
  pathname
}: {
  item: NavItem;
  user: ReturnType<typeof useSession>["user"];
  pathname: string;
}) {
  const { copy } = useRemoteConfig();
  const active = isNavActive(pathname, item, user);
  const label = copy(`nav.${item.profile ? "perfil" : item.to.replace(/^\//, "") || "inicio"}`, item.label);
  return (
    <Link
      to={navPath(item, user)}
      className={`${styles.mobileItem} ${active ? styles.mobileActive : ""}`.trim()}
      aria-current={active ? "page" : undefined}
      aria-label={label}
    >
      {item.profile && user ? (
        <Avatar user={user} size={24} ring="plain" alt="" fit="cover" />
      ) : (
        <Icon name={item.icon} size={24} filled={active} />
      )}
      <span>{label}</span>
      <span className={styles.mobileIndicator} aria-hidden="true" />
    </Link>
  );
}

function AdminNavItem({
  section,
  label,
  icon,
  active,
  onSelect
}: {
  section: AdminSection;
  label: string;
  icon: string;
  active: boolean;
  onSelect: (section: AdminSection) => void;
}) {
  return (
    <button
      type="button"
      className={`${styles.navItem} ${styles.adminNavButton} ${active ? styles.navItemActive : ""}`.trim()}
      aria-current={active ? "page" : undefined}
      onClick={() => onSelect(section)}
    >
      <Icon name={icon} size={22} filled={active} />
      <span className={styles.navText}>{label}</span>
    </button>
  );
}

export function AppShell({
  children,
  variant = "app",
  adminSection,
  onAdminSection,
  adminRole,
  chrome = "legacy"
}: {
  children: ReactNode;
  variant?: "app" | "admin";
  adminSection?: AdminSection;
  onAdminSection?: (section: AdminSection) => void;
  adminRole?: string;
  chrome?: "legacy" | "griid";
}) {
  const { user, unread } = useSession();
  const { copy } = useRemoteConfig();
  const { pathname } = useLocation();
  const isAdmin = variant === "admin";

  if (chrome === "griid" && !isAdmin) {
    return <GriidAppShell>{children}</GriidAppShell>;
  }

  return (
    <div className={styles.app}>
      <a className={styles.skip} href="#griid-main">
        Saltar al contenido
      </a>

      <aside className={styles.rail} aria-label="Navegación principal">
        <Link to="/" className={styles.railBrand} aria-label="GRIID inicio">
          <img src={asset("griid-mark.png?v=20261213c")} alt="" />
          <span>
            <strong>GRIID.<span className={styles.railBrandOnline}>online</span></strong>
            <small>{copy("brand.tagline", "Tu comunidad Free Fire")}</small>
          </span>
        </Link>

        {isAdmin ? (
          <>
            <div className={styles.railGroup}>
              <span className={styles.railLabel}>Administración</span>
              {ADMIN_NAV.map((item) => (
                <AdminNavItem
                  key={item.section}
                  section={item.section}
                  label={item.label}
                  icon={item.icon}
                  active={adminSection === item.section}
                  onSelect={onAdminSection ?? (() => undefined)}
                />
              ))}
            </div>
            <div className={styles.railGroup}>
              <span className={styles.railLabel}>Sesión</span>
              <Link to="/" className={styles.navItem}>
                <Icon name="arrow_back" size={22} />
                <span className={styles.navText}>Volver a GRIID</span>
              </Link>
            </div>
          </>
        ) : (
          <>
            <div className={styles.railGroup}>
              <span className={styles.railLabel}>Jugar</span>
              {PRIMARY_NAV.map((item) => (
                <NavLinkItem key={item.label} item={item} user={user} pathname={pathname} />
              ))}
            </div>

            <div className={styles.railGroup}>
              <span className={styles.railLabel}>Tu cuenta</span>
              {SECONDARY_NAV.map((item) => (
                <NavLinkItem
                  key={item.label}
                  item={item}
                  user={user}
                  pathname={pathname}
                  showBadge={item.to === "/notificaciones" ? unread : undefined}
                />
              ))}
            </div>
          </>
        )}

        <div className={styles.railFoot}>
          {isAdmin ? (
            <Link to="/" className={styles.userChip}>
              <span className={styles.adminSeal}><Icon name="shield" size={20} filled /></span>
              <span className={styles.userChipCopy}>
                <strong>Consola de operador</strong>
                <small>Acceso auditado</small>
              </span>
            </Link>
          ) : user ? (
            <Link to={`/u/${user.id}`} className={styles.userChip} aria-label={`Perfil de ${user.display_name}`}>
              <Avatar user={user} size={34} ring={user.frame ? "gold" : "muted"} />
              <span className={styles.userChipCopy}>
                <strong>{user.display_name}</strong>
                <small>{user.handle ? `@${user.handle}` : "Jugador GRIID"}</small>
              </span>
            </Link>
          ) : (
            <Link to="/entrar" className={styles.loginRail}>
              Entrar
            </Link>
          )}
        </div>
      </aside>

      <div className={styles.main}>
        <header className={styles.topbar}>
          <div className={styles.topbarLeft}>
            <Link to="/" className={styles.brand} aria-label="GRIID inicio">
              <img src={asset("griid-mark.png?v=20261213c")} alt="GRIID" />
              <span className={styles.brandCopy}>
                <span className={styles.brandTitle}>GRIID.<span className={styles.brandTitleOnline}>online</span></span>
                <span className={styles.brandSub}>Tu comunidad Free Fire</span>
              </span>
            </Link>
          </div>

          <div className={styles.actions}>
            {isAdmin ? (
              <span className={styles.adminTopChip}>
                <Icon name="shield" size={17} filled />
                {adminRole ? adminRole.charAt(0).toUpperCase() + adminRole.slice(1) : "Staff"}
              </span>
            ) : user ? (
              <>
                <Link to="/notificaciones" className={styles.iconAction} aria-label="Notificaciones">
                  <Icon name="notifications" size={22} />
                  {unread ? <span className={styles.dot} aria-hidden="true" /> : null}
                </Link>
                <Link to="/chat" className={styles.iconAction} aria-label="Mensajes">
                  <Icon name="chat_bubble" size={22} />
                </Link>
                <Link to={`/u/${user.id}`} className={styles.profileAction} aria-label="Mi perfil">
                  <Avatar user={user} size={32} ring={user.frame ? "gold" : "muted"} fit="cover" />
                </Link>
              </>
            ) : (
              <Link to="/entrar" className={styles.enter}>
                Entrar
              </Link>
            )}
          </div>
        </header>

        <main id="griid-main" className={styles.content}>
          {children}
        </main>

        <nav className={styles.mobileNav} aria-label="Navegación inferior">
          {PRIMARY_NAV.map((item) => {
            if (item.icon === "add") {
              return (
                <Link
                  key={item.label}
                  to={navPath(item, user)}
                  className={styles.fab}
                  aria-label="Crear contenido"
                >
                  <Icon name="add" size={28} />
                </Link>
              );
            }
            return <MobileNavItem key={item.label} item={item} user={user} pathname={pathname} />;
          })}
        </nav>
      </div>
    </div>
  );
}
