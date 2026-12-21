import { startTransition, useEffect, useRef, useState, type ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { avatarFor } from "../../../lib/api";
import { useSession } from "../../../lib/session";
import { RemoteAnnouncementBanner, useRemoteConfig } from "../../../lib/remoteConfig";
import { prefetchRoute } from "../../../lib/prefetch";
import { useBack } from "../../../lib/useBack";
import { Icon } from "../../../components/foundation/Icon";
import { GRIID_NAV_ITEMS, GriidBottomNav, type GriidNavId } from "./GriidBottomNav";
import { CreateMenu } from "./CreateMenu";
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
  immersive?: boolean;
  onBack?: () => void;
  contentClassName?: string;
  className?: string;
  themeColor?: string;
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
  immersive = false,
  onBack,
  contentClassName = "",
  className = "",
  themeColor
}: GriidAppShellProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const goBack = useBack("/");
  const { user, unread, unreadMessages } = useSession();
  const { copy } = useRemoteConfig();
  const current = active ?? activeFromPath(location.pathname);
  const navHidden = useSmartBottomNav(location.pathname);
  const avatarSrc = user ? avatarFor(user) : undefined;
  const mainRef = useRef<HTMLElement>(null);
  const [createOpen, setCreateOpen] = useState(false);
  const [online, setOnline] = useState(() => typeof navigator === "undefined" || navigator.onLine);

  useEffect(() => {
    const sync = () => setOnline(navigator.onLine);
    window.addEventListener("online", sync);
    window.addEventListener("offline", sync);
    return () => {
      window.removeEventListener("online", sync);
      window.removeEventListener("offline", sync);
    };
  }, []);

  useEffect(() => {
    if (!themeColor) return;
    const meta = document.querySelector('meta[name="theme-color"]');
    if (!meta) return;
    const previous = meta.getAttribute("content");
    meta.setAttribute("content", themeColor);
    return () => {
      if (previous) meta.setAttribute("content", previous);
    };
  }, [themeColor]);

  useEffect(() => {
    const main = mainRef.current;
    if (!main) return;
    if (createOpen) main.setAttribute("inert", "");
    else main.removeAttribute("inert");
  }, [createOpen]);

  const navPath = { inicio: "/", explorar: "/explorar", comunidad: "/comunidad", vip: "/planes/vip" } as const;
  const goToNav = (id: GriidNavId) => {
    if (id === "crear") {
      setCreateOpen(true);
      return;
    }
    startTransition(() => navigate(navPath[id]));
  };
  const prefetchNav = (id: GriidNavId) => {
    prefetchRoute(id === "crear" ? "/crear" : navPath[id]);
  };

  const header = showHeader ? (
    <GriidHeader
      className={immersive ? styles.headerOverlay : ""}
      variant={headerVariant}
      title={title}
      avatarSrc={avatarSrc}
      hasUnreadNotifications={unread > 0}
      unreadMessages={unreadMessages}
      onHome={() => navigate("/")}
      onBack={onBack ?? goBack}
      onNotifications={() => navigate("/notificaciones")}
      onMessages={() => navigate(user ? "/chat" : "/entrar?next=%2Fchat")}
      onProfile={() => navigate(user ? `/u/${user.id}` : "/entrar")}
      onSettings={() => navigate(user ? "/ajustes" : "/entrar?next=%2Fajustes")}
      onWallet={() => navigate(user ? "/wallet" : "/entrar?next=%2Fwallet")}
      onSupport={() => navigate("/soporte")}
      onSearch={(query) => navigate(`/buscar?q=${encodeURIComponent(query)}`)}
      onSearchOpen={() => navigate("/buscar")}
      onPrefetch={(target) => {
        if (target === "home") prefetchRoute("/");
        else if (target === "notifications") prefetchRoute("/notificaciones");
        else if (target === "messages") prefetchRoute("/chat");
        else if (target === "profile") prefetchRoute(user ? `/u/${user.id}` : "/entrar");
      }}
    />
  ) : null;

  return (
    <div className={`${styles.shell} ${immersive ? styles.shellImmersive : ""} ${className}`.trim()}>
      <a className={styles.skipLink} href="#griid-main">Saltar al contenido</a>
      {!online ? (
        <div className={styles.offlineBanner} role="status">
          <Icon name="wifi_off" size={16} />
          <span>Sin conexión. Puedes seguir leyendo lo que ya está cargado.</span>
          <button type="button" onClick={() => window.location.reload()}>Reintentar</button>
        </div>
      ) : null}
      <RemoteAnnouncementBanner />
      {header}
      <div className={`${styles.body} ${!showBottomNav ? styles.bodyNoRail : ""} ${immersive ? styles.bodyImmersive : ""}`.trim()}>
        {showBottomNav ? (
          <aside className={styles.desktopRail} aria-label="Navegación de escritorio">
            <span className={styles.railTitle}>Navegar</span>
            {GRIID_NAV_ITEMS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`${styles.railItem} ${current === item.id ? styles.railItemActive : ""}`.trim()}
                onClick={() => goToNav(item.id)}
                onPointerEnter={() => prefetchNav(item.id)}
                onPointerDown={() => prefetchNav(item.id)}
                aria-current={current === item.id ? "page" : undefined}
              >
                <Icon name={item.icon} size={22} filled={current === item.id} />
                <span>{copy(`nav.${item.id}`, item.label)}</span>
              </button>
            ))}
          </aside>
        ) : null}
        <main ref={mainRef} id="griid-main" tabIndex={-1} className={`${styles.main} ${showBottomNav ? "" : styles.mainWithoutNav} ${bare ? styles.mainBare : ""} ${navHidden ? styles.mainNavHidden : ""} ${immersive ? styles.mainImmersive : ""} ${contentClassName}`.trim()}>
          {children}
        </main>
      </div>
      {createOpen ? <CreateMenu onClose={() => setCreateOpen(false)} /> : null}
      {showBottomNav ? (
        <GriidBottomNav
          className={immersive ? styles.navOverlay : ""}
          hidden={navHidden}
          active={current}
          onCreate={() => setCreateOpen(true)}
          onNavigate={goToNav}
          onPrefetch={prefetchNav}
        />
      ) : null}
    </div>
  );
}
