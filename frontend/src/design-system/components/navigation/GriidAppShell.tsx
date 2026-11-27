import type { ReactNode } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { avatarFor } from "../../../lib/api";
import { useSession } from "../../../lib/session";
import { GriidBottomNav, type GriidNavId } from "./GriidBottomNav";
import { GriidHeader, type GriidHeaderVariant } from "./GriidHeader";
import styles from "./navigation.module.css";

export type GriidAppShellProps = {
  children: ReactNode;
  active?: GriidNavId;
  headerVariant?: GriidHeaderVariant;
  title?: string;
  showHeader?: boolean;
  showBottomNav?: boolean;
  onBack?: () => void;
  contentClassName?: string;
  className?: string;
};

function activeFromPath(pathname: string): GriidNavId | undefined {
  if (pathname === "/") return "inicio";
  if (pathname.startsWith("/explorar")) return "explorar";
  if (pathname.startsWith("/comunidad") || pathname.startsWith("/grupos") || pathname.startsWith("/clanes") || pathname.startsWith("/torneos")) return "comunidad";
  if (pathname.startsWith("/servicios") || pathname.startsWith("/planes") || pathname.startsWith("/api-reventa") || pathname.startsWith("/vendedores")) return "vip";
  if (pathname.startsWith("/u/") || pathname.startsWith("/cuenta") || pathname.startsWith("/perfil") || pathname.startsWith("/ajustes")) return "perfil";
  return undefined;
}

export function GriidAppShell({
  children,
  active,
  headerVariant = "hub",
  title,
  showHeader = true,
  showBottomNav = true,
  onBack,
  contentClassName = "",
  className = ""
}: GriidAppShellProps) {
  const navigate = useNavigate();
  const location = useLocation();
  const { user, unread, unreadMessages } = useSession();
  const current = active ?? activeFromPath(location.pathname);
  const avatarSrc = user ? avatarFor(user) : undefined;

  return (
    <div className={`${styles.shell} ${className}`.trim()}>
      {showHeader ? (
        <GriidHeader
          variant={headerVariant}
          title={title}
          avatarSrc={avatarSrc}
          coinBalance={user?.credits_balance ?? null}
          hasUnreadNotifications={unread > 0}
          unreadMessages={unreadMessages}
          onHome={() => navigate("/")}
          onBack={onBack ?? (() => navigate(-1))}
          onNotifications={() => navigate("/notificaciones")}
          onMessages={() => navigate(user ? "/chat" : "/entrar?next=%2Fchat")}
          onWallet={() => navigate(user ? "/wallet" : "/entrar?next=%2Fwallet")}
          onProfile={() => navigate(user ? `/u/${user.id}` : "/entrar")}
        />
      ) : null}
      <main className={`${styles.main} ${showBottomNav ? "" : styles.mainWithoutNav} ${contentClassName}`.trim()}>
        {children}
      </main>
      {showBottomNav ? (
        <GriidBottomNav
          active={current}
          avatarSrc={avatarSrc}
          onCreate={() => navigate("/crear")}
          onNavigate={(id) => {
            const routes: Record<Exclude<GriidNavId, "crear">, string> = {
              inicio: "/",
              explorar: "/explorar",
              comunidad: "/comunidad",
              vip: "/servicios",
              perfil: user ? `/u/${user.id}` : "/entrar"
            };
            if (id !== "crear") navigate(routes[id]);
          }}
        />
      ) : null}
    </div>
  );
}
