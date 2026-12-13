import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "../../../components/foundation/Icon";
import { asset } from "../../../lib/api";
import styles from "./navigation.module.css";

export type GriidHeaderVariant = "hub" | "stack";

export type GriidHeaderProps = {
  variant?: GriidHeaderVariant;
  title?: string;
  logoSrc?: string;
  avatarSrc?: string;
  hasUnreadNotifications?: boolean;
  unreadMessages?: number;
  onHome?: () => void;
  onBack?: () => void;
  onNotifications?: () => void;
  onMessages?: () => void;
  onProfile?: () => void;
  onSettings?: () => void;
  onWallet?: () => void;
  onSupport?: () => void;
  onSearch?: (query: string) => void;
  onSearchOpen?: () => void;
  onPrefetch?: (target: "home" | "notifications" | "messages" | "profile") => void;
  actions?: ReactNode;
  className?: string;
  collapsible?: boolean;
};

const DEFAULT_LOGO = asset("original/24599ac3baba.jpg");
const DEFAULT_AVATAR = asset("original/0ad60c3c7a48c1298434.jpg");

export function GriidHeader({
  variant = "hub",
  title = "",
  logoSrc = DEFAULT_LOGO,
  avatarSrc = DEFAULT_AVATAR,
  hasUnreadNotifications = false,
  unreadMessages = 0,
  onHome,
  onBack,
  onNotifications,
  onMessages,
  onProfile,
  onSettings,
  onWallet,
  onSupport,
  onSearch,
  onSearchOpen,
  onPrefetch,
  actions,
  className = "",
  collapsible = true
}: GriidHeaderProps) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [history, setHistory] = useState<string[]>(() => {
    try {
      const stored = window.localStorage.getItem("griid.search.history");
      const parsed = stored ? JSON.parse(stored) : [];
      return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string").slice(0, 5) : [];
    } catch {
      return [];
    }
  });
  const searchRef = useRef<HTMLInputElement>(null);
  const headerRef = useRef<HTMLElement>(null);

  useEffect(() => {
    if (!searchOpen) return;
    const timer = window.setTimeout(() => searchRef.current?.focus(), 40);
    return () => window.clearTimeout(timer);
  }, [searchOpen]);

  useEffect(() => {
    const element = headerRef.current;
    if (!element || !collapsible) return;
    let last = window.scrollY;
    let accumulated = 0;
    let frame = 0;

    const apply = () => {
      frame = 0;
      const y = window.scrollY;
      const max = document.documentElement.scrollHeight - window.innerHeight;
      document.documentElement.style.setProperty(
        "--griid-scroll-progress",
        max > 0 ? Math.min(1, Math.max(0, y / max)).toFixed(3) : "0"
      );
      const delta = y - last;
      last = y;

      if (searchOpen || y < 24) {
        element.removeAttribute("data-hidden");
        accumulated = 0;
        return;
      }
      accumulated = Math.sign(delta) === Math.sign(accumulated) ? accumulated + delta : delta;
      if (accumulated > 32) {
        element.setAttribute("data-hidden", "");
        accumulated = 0;
      } else if (accumulated < -32) {
        element.removeAttribute("data-hidden");
        accumulated = 0;
      }
    };

    const onScroll = () => {
      if (!frame) frame = window.requestAnimationFrame(apply);
    };

    apply();
    window.addEventListener("scroll", onScroll, { passive: true });
    return () => {
      window.removeEventListener("scroll", onScroll);
      if (frame) window.cancelAnimationFrame(frame);
    };
  }, [collapsible, searchOpen]);

  const submitSearch = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const term = query.trim();
    if (!term) return;
    setHistory((current) => {
      const next = [term, ...current.filter((item) => item !== term)].slice(0, 5);
      try { window.localStorage.setItem("griid.search.history", JSON.stringify(next)); } catch { /* storage may be blocked */ }
      return next;
    });
    onSearch?.(term);
    setSearchOpen(false);
  };

  const closeAndRun = (action?: () => void) => {
    action?.();
  };

  const identity = variant === "stack" ? (
    <div className={styles.stackIdentity}>
      <button type="button" className={styles.back} onClick={onBack} aria-label="Volver">
        <Icon name="arrow_back_ios_new" size={18} />
      </button>
      <h1 className={styles.stackTitle}>{title}</h1>
    </div>
  ) : (
    <button
      type="button"
      className={styles.identity}
      onClick={onHome}
      onPointerEnter={() => onPrefetch?.("home")}
      onPointerDown={() => onPrefetch?.("home")}
      aria-label="Ir al inicio de GRIID"
    >
      <img className={styles.logo} src={logoSrc} alt="GRIID" />
      <span className={styles.brand}>
        <span className={styles.wordmark}>GRIID.ONLINE</span>
        <span className={styles.tagline}>TU COMUNIDAD FREE FIRE</span>
      </span>
    </button>
  );

  return (
    <header ref={headerRef} className={`${styles.header} ${variant === "hub" ? styles.hubHeader : ""} ${className}`.trim()} data-testid="griid-header">
      <div className={styles.headerInner}>
        {identity}

        {variant === "hub" ? (
          <form
            id="griid-header-search"
            className={`${styles.search} ${searchOpen ? styles.searchOpen : ""}`.trim()}
            role="search"
            onSubmit={submitSearch}
          >
            <Icon name="search" size={18} className={styles.searchIcon} />
            <input
              ref={searchRef}
              className={styles.searchInput}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              onKeyDown={(event) => { if (event.key === "Escape") setSearchOpen(false); }}
              placeholder="Buscar en GRIID"
              aria-label="Buscar en GRIID"
              enterKeyHint="search"
              autoComplete="off"
              list="griid-search-history"
            />
            <datalist id="griid-search-history">
              {history.map((item) => <option key={item} value={item} />)}
            </datalist>
            {query ? (
              <button
                type="button"
                className={styles.searchClear}
                onClick={() => { setQuery(""); searchRef.current?.focus(); }}
                aria-label="Limpiar búsqueda"
              >
                <Icon name="close" size={16} />
              </button>
            ) : null}
            <button type="submit" className={styles.searchSubmit} aria-label="Ejecutar búsqueda">
              <Icon name="arrow_forward" size={17} />
            </button>
          </form>
        ) : null}

        <div className={styles.actions}>
          {actions}
          {variant === "hub" ? (
            <button
              type="button"
              className={`${styles.action} ${styles.searchToggle} ${searchOpen ? styles.actionActive : ""}`.trim()}
              onClick={() => {
                if (window.matchMedia("(max-width: 719px)").matches) {
                  onSearchOpen?.();
                  return;
                }
                setSearchOpen((current) => !current);
              }}
              aria-label={searchOpen ? "Cerrar búsqueda" : "Abrir búsqueda"}
              aria-expanded={searchOpen}
              aria-controls="griid-header-search"
            >
              <Icon name={searchOpen ? "close" : "search"} size={22} />
            </button>
          ) : null}
          <button
            type="button"
            className={styles.action}
            onClick={() => closeAndRun(onNotifications)}
            onPointerEnter={() => onPrefetch?.("notifications")}
            onPointerDown={() => onPrefetch?.("notifications")}
            aria-label="Notificaciones"
          >
            <Icon name="notifications" size={22} />
            {hasUnreadNotifications ? <span className={styles.unread} aria-hidden="true" /> : null}
          </button>
          <button
            type="button"
            className={styles.action}
            onClick={() => closeAndRun(onMessages)}
            onPointerEnter={() => onPrefetch?.("messages")}
            onPointerDown={() => onPrefetch?.("messages")}
            aria-label="Mensajes"
          >
            <Icon name="chat_bubble" size={22} />
            {unreadMessages > 0 ? <span className={styles.messageBadge}>{unreadMessages > 99 ? "99+" : unreadMessages}</span> : null}
          </button>
          <button
            type="button"
            className={styles.profile}
            onClick={() => closeAndRun(onProfile)}
            onPointerEnter={() => onPrefetch?.("profile")}
            onPointerDown={() => onPrefetch?.("profile")}
            aria-label="Abrir perfil"
          >
            <img src={avatarSrc} alt="" />
          </button>
        </div>
      </div>

    </header>
  );
}
