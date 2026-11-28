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
  actions?: ReactNode;
  className?: string;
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
  actions,
  className = ""
}: GriidHeaderProps) {
  const [searchOpen, setSearchOpen] = useState(false);
  const [menuOpen, setMenuOpen] = useState(false);
  const [query, setQuery] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);
  const menuButtonRef = useRef<HTMLButtonElement>(null);
  const menuPanelRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!searchOpen) return;
    const timer = window.setTimeout(() => searchRef.current?.focus(), 40);
    return () => window.clearTimeout(timer);
  }, [searchOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    const closeOnOutside = (event: PointerEvent) => {
      const target = event.target as Node | null;
      if (menuPanelRef.current?.contains(target) || menuButtonRef.current?.contains(target)) return;
      setMenuOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuOpen(false);
    };
    document.addEventListener("pointerdown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [menuOpen]);

  useEffect(() => {
    if (!menuOpen) return;
    const closeOnScroll = () => setMenuOpen(false);
    window.addEventListener("scroll", closeOnScroll, { passive: true });
    return () => window.removeEventListener("scroll", closeOnScroll);
  }, [menuOpen]);

  const submitSearch = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const term = query.trim();
    if (!term) return;
    setMenuOpen(false);
    onSearch?.(term);
    setSearchOpen(false);
  };

  const closeAndRun = (action?: () => void) => {
    setMenuOpen(false);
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
    <button type="button" className={styles.identity} onClick={onHome} aria-label="Ir al inicio de GRIID">
      <img className={styles.logo} src={logoSrc} alt="GRIID" />
      <span className={styles.brand}>
        <span className={styles.wordmark}>GRIID.ONLINE</span>
        <span className={styles.tagline}>TU COMUNIDAD FREE FIRE</span>
      </span>
    </button>
  );

  return (
    <header className={`${styles.header} ${variant === "hub" ? styles.hubHeader : ""} ${className}`.trim()} data-testid="griid-header">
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
            />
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
                setMenuOpen(false);
                setSearchOpen((current) => !current);
              }}
              aria-label={searchOpen ? "Cerrar búsqueda" : "Abrir búsqueda"}
              aria-expanded={searchOpen}
              aria-controls="griid-header-search"
            >
              <Icon name={searchOpen ? "close" : "search"} size={22} />
            </button>
          ) : null}
          <button type="button" className={styles.action} onClick={() => closeAndRun(onNotifications)} aria-label="Notificaciones">
            <Icon name="notifications" size={22} />
            {hasUnreadNotifications ? <span className={styles.unread} aria-hidden="true" /> : null}
          </button>
          <button type="button" className={styles.action} onClick={() => closeAndRun(onMessages)} aria-label="Mensajes">
            <Icon name="chat_bubble" size={22} />
            {unreadMessages > 0 ? <span className={styles.messageBadge}>{unreadMessages > 99 ? "99+" : unreadMessages}</span> : null}
          </button>
          <button
            ref={menuButtonRef}
            type="button"
            className={`${styles.action} ${menuOpen ? styles.actionActive : ""}`.trim()}
            onClick={() => {
              setSearchOpen(false);
              setMenuOpen((current) => !current);
            }}
            aria-label="Abrir menú de cuenta"
            aria-expanded={menuOpen}
            aria-controls="griid-account-panel"
            aria-haspopup="menu"
          >
            <Icon name="menu" size={22} />
          </button>
          <button type="button" className={styles.profile} onClick={() => closeAndRun(onProfile)} aria-label="Abrir perfil">
            <img src={avatarSrc} alt="" />
          </button>
        </div>
      </div>

      {menuOpen ? (
        <div className={styles.headerPanel} id="griid-account-panel" ref={menuPanelRef} role="menu" aria-label="Cuenta y accesos">
          <div className={styles.panelHeading}>
            <span>Cuenta y accesos</span>
            <button type="button" className={styles.panelClose} onClick={() => setMenuOpen(false)} aria-label="Cerrar menú">
              <Icon name="close" size={18} />
            </button>
          </div>
          <button type="button" role="menuitem" className={styles.panelItem} onClick={() => closeAndRun(onProfile)}>
            <Icon name="person" size={20} />
            <span>Mi perfil</span>
          </button>
          <button type="button" role="menuitem" className={styles.panelItem} onClick={() => closeAndRun(onWallet)}>
            <Icon name="account_balance_wallet" size={20} />
            <span>Billetera G</span>
            <span className={styles.panelMeta}>Saldo y movimientos</span>
          </button>
          <button type="button" role="menuitem" className={styles.panelItem} onClick={() => closeAndRun(onSettings)}>
            <Icon name="settings" size={20} />
            <span>Ajustes</span>
            <span className={styles.panelMeta}>Cuenta y privacidad</span>
          </button>
          <div className={styles.panelDivider} aria-hidden="true" />
          <button type="button" role="menuitem" className={styles.panelItem} onClick={() => closeAndRun(onNotifications)}>
            <Icon name="notifications" size={20} />
            <span>Notificaciones</span>
            {hasUnreadNotifications ? <span className={styles.panelBadge}>Nuevas</span> : null}
          </button>
          <button type="button" role="menuitem" className={styles.panelItem} onClick={() => closeAndRun(onMessages)}>
            <Icon name="chat_bubble" size={20} />
            <span>Mensajes</span>
            {unreadMessages > 0 ? <span className={styles.panelBadge}>{unreadMessages > 99 ? "99+" : unreadMessages}</span> : null}
          </button>
          <button type="button" role="menuitem" className={styles.panelItem} onClick={() => closeAndRun(onSupport)}>
            <Icon name="help" size={20} />
            <span>Soporte GRIID</span>
          </button>
        </div>
      ) : null}
    </header>
  );
}
