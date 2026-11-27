import type { ReactNode } from "react";
import { Icon } from "../../../components/foundation/Icon";
import { asset } from "../../../lib/api";
import styles from "./navigation.module.css";

export type GriidHeaderVariant = "hub" | "stack";

export type GriidHeaderProps = {
  variant?: GriidHeaderVariant;
  title?: string;
  logoSrc?: string;
  avatarSrc?: string;
  coinBalance?: number | null;
  hasUnreadNotifications?: boolean;
  unreadMessages?: number;
  onHome?: () => void;
  onBack?: () => void;
  onNotifications?: () => void;
  onMessages?: () => void;
  onWallet?: () => void;
  onProfile?: () => void;
  actions?: ReactNode;
  className?: string;
};

const DEFAULT_LOGO = asset("logo.png");
const DEFAULT_AVATAR = asset("original/0ad60c3c7a48c1298434.jpg");

export function GriidHeader({
  variant = "hub",
  title = "",
  logoSrc = DEFAULT_LOGO,
  avatarSrc = DEFAULT_AVATAR,
  coinBalance = null,
  hasUnreadNotifications = false,
  unreadMessages = 0,
  onHome,
  onBack,
  onNotifications,
  onMessages,
  onWallet,
  onProfile,
  actions,
  className = ""
}: GriidHeaderProps) {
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
        <span className={styles.wordmark}>GRIID.online</span>
        <span className={styles.tagline}>Tu comunidad Free Fire</span>
      </span>
    </button>
  );

  return (
    <header className={`${styles.header} ${className}`.trim()}>
      <div className={styles.headerInner}>
        {identity}
        <div className={styles.actions}>
          {actions}
          <button type="button" className={styles.coin} onClick={onWallet} aria-label={`Saldo de G Coins: ${coinBalance == null ? "no disponible" : coinBalance}`}>
            <Icon name="monetization_on" size={16} filled />
            <span>{coinBalance == null ? "—" : new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(coinBalance)}</span>
          </button>
          <button type="button" className={styles.action} onClick={onNotifications} aria-label="Notificaciones">
            <Icon name="notifications" size={22} />
            {hasUnreadNotifications ? <span className={styles.unread} aria-hidden="true" /> : null}
          </button>
          <button type="button" className={styles.action} onClick={onMessages} aria-label="Mensajes">
            <Icon name="chat_bubble" size={22} />
            {unreadMessages > 0 ? <span className={styles.messageBadge}>{unreadMessages > 99 ? "99+" : unreadMessages}</span> : null}
          </button>
          <button type="button" className={styles.profile} onClick={onProfile} aria-label="Abrir perfil">
            <img src={avatarSrc} alt="" />
          </button>
        </div>
      </div>
    </header>
  );
}
