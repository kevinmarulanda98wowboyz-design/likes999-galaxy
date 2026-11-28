import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { avatarFor } from "../../../lib/api";
import { useSession } from "../../../lib/session";
import { Icon } from "../../../components/foundation/Icon";
import { GRIID_NAV_ITEMS, GriidBottomNav, type GriidNavId } from "./GriidBottomNav";
import { GriidHeader, type GriidHeaderVariant } from "./GriidHeader";
import { useSmartBottomNav } from "./useSmartBottomNav";
import styles from "./navigation.module.css";

export type GriidAppShellProps = {
  children: ReactNode;
  active?: GriidNavId;
  headerVariant?: GriidHeaderVariant;
  title?: string;
  showHeader?: boolean;
  showBottomNav?: boolean;
  bare?: boolean;
  onBack?: () => void;
  contentClassName?: string;
  className?: string;
};

export function activeFromPath(pathname: string): GriidNavId | undefined {
  if (pathname === "/") return "inicio";
  if (pathname.startsWith("/explorar")) return "explorar";
  if (pathname.startsWith("/crear")) return "crear";
  if (pathname.startsWith("/comunidad") || pathname.startsWith("/grupos") || pathname.startsWith("/clanes") || pathname.startsWith("/torneos")) return "comunidad";
  if (pathname.startsWith("/servicios") || pathname.startsWith("/planes") || pathname.startsWith("/api-reventa") || pathname.startsWith("/vendedores")) return "vip";
  return undefined;
}

export function GriidAppShell({
  children,
  active,
  headerVariant = "hub",
  title,
  showHeader = true,
  showBottomNav = true,
  bare = false,
  onBack,
  contentClassName = "",
  className = ""
}: GriidAppShellProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, unread, unreadMessages } = useSession();
  const current = active ?? activeFromPath(location.pathname);
  const navHidden = useSmartBottomNav(location.pathname);
  const avatarSrc = user ? avatarFor(user) : undefined;

  const goToNav = (id: GriidNavId) => {
    if (id === "crear") {
      navigate("/crear");
      return;
    }
    navigate({ inicio: "/", explorar: "/explorar", comunidad: "/comunidad", vip: "/planes/vip" }[id]);
  };

  return (
    <div className={`${styles.shell} ${className}`.trim()}>
      {showHeader ? (
        <GriidHeader
          variant={headerVariant}
          title={title}
          avatarSrc={avatarSrc}
          hasUnreadNotifications={unread > 0}
          unreadMessages={unreadMessages}
          onHome={() => navigate("/")}
          onBack={onBack ?? (() => navigate(-1))}
          onNotifications={() => navigate("/notificaciones")}
          onMessages={() => navigate(user ? "/chat" : "/entrar?next=%2Fchat")}
          onProfile={() => navigate(user ? `/u/${user.id}` : "/entrar")}
          onSettings={() => navigate(user ? "/ajustes" : "/entrar?next=%2Fajustes")}
          onWallet={() => navigate(user ? "/wallet" : "/entrar?next=%2Fwallet")}
          onSupport={() => navigate("/soporte")}
          onSearch={(query) => navigate(`/explorar/buscar?q=${encodeURIComponent(query)}`)}
        />
      ) : null}
      <div className={styles.body}>
        {showBottomNav ? (
          <aside className={styles.desktopRail} aria-label="Navegación de escritorio">
            <span className={styles.railTitle}>Navegar</span>
            {GRIID_NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`${styles.railItem} ${current === item.id ? styles.railItemActive : ""}`.trim()}
                onClick={() => goToNav(item.id)}
                aria-current={current === item.id ? "page" : undefined}
              >
                <Icon name={item.icon} size={22} filled={current === item.id} />
                <span>{item.label}</span>
              </button>
            ))}
          </aside>
        ) : null}
        <main className={`${styles.main} ${showBottomNav ? "" : styles.mainWithoutNav} ${bare ? styles.mainBare : ""} ${navHidden ? styles.mainNavHidden : ""} ${contentClassName}`.trim()}>
          {children}
        </main>
      </div>
      {showBottomNav ? (
        <GriidBottomNav
          hidden={navHidden}
          active={current}
          onCreate={() => navigate("/crear")}
          onNavigate={goToNav}
        />
      ) : null}
    </div>
  );
}
