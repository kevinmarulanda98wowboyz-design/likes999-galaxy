import { useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../../lib/session";
import styles from "./WalletCoin.module.css";

const HIDDEN_PREFIXES = [
  "/wallet",
  "/entrar",
  "/registro",
  "/recuperar",
  "/historias",
  "/crear/historia",
  "/explorar",
  "/chat",
  "/admin"
];

export function WalletCoin() {
  const { user, loading } = useSession();
  const navigate = useNavigate();
  const location = useLocation();

  if (loading || !user) return null;
  if (HIDDEN_PREFIXES.some((prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`))) {
    return null;
  }

  return (
    <button
      type="button"
      className={styles.coinWrap}
      onClick={() => navigate("/wallet")}
      aria-label="Abrir GRIID Wallet"
      title="GRIID Wallet"
      data-testid="griid-wallet-coin"
    >
      <span className={styles.halo} aria-hidden="true" />
      <span className={styles.coin}>
        <span className={styles.rim} aria-hidden="true" />
        <span className={styles.face}>
          <svg className={styles.mark} viewBox="0 0 48 48" aria-hidden="true">
            <defs>
              <linearGradient id="griidCoinMark" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0" stopColor="#fff4c7" />
                <stop offset="0.48" stopColor="#f2c14e" />
                <stop offset="1" stopColor="#8d5b12" />
              </linearGradient>
            </defs>
            <path d="M9 35V13h7l8 12 8-12h7v22h-6V23l-7 10h-4l-7-10v12H9Z" fill="url(#griidCoinMark)" />
            <path d="M24 5.5 28.2 15l10.3.9-7.9 6.8 2.4 10.1L24 27.7l-9 5.1 2.4-10.1-7.9-6.8L19.8 15 24 5.5Z" fill="none" stroke="#fff2b0" strokeWidth="1.1" opacity=".65" />
          </svg>
        </span>
        <span className={styles.shine} aria-hidden="true" />
      </span>
    </button>
  );
}
