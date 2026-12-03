import { useEffect, useRef } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { useSession } from "../../lib/session";
import styles from "./WalletCoin.module.css";

const HIDDEN_PREFIXES = [
  "/wallet",
  "/billetera",
  "/recompensas",
  "/misiones",
  "/historial",
  "/entrar",
  "/registro",
  "/recuperar",
  "/historias",
  "/crear/historia",
  "/explorar",
  "/chat",
  "/admin"
];

const COIN_POSITIONS = [
  { side: "right", bottom: 82 },
  { side: "right", bottom: 158 },
  { side: "left", bottom: 82 },
  { side: "left", bottom: 158 },
  { side: "right", bottom: 234 },
  { side: "left", bottom: 234 }
] as const;

export function WalletCoin() {
  const { user, loading } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const coinRef = useRef<HTMLButtonElement>(null);
  const hidden = HIDDEN_PREFIXES.some(
    (prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`)
  );

  useEffect(() => {
    if (loading || !user || hidden) return;
    const apply = () => {
      const element = coinRef.current;
      if (!element) return;
      if (window.innerWidth >= 900) {
        element.style.removeProperty("left");
        element.style.removeProperty("right");
        element.style.removeProperty("bottom");
        element.style.removeProperty("visibility");
        return;
      }
      const width = element.offsetWidth || 56;
      const height = element.offsetHeight || 56;
      const margin = 12;
      const safeBottom = "env(safe-area-inset-bottom, 0px)";
      const safeSide = "env(safe-area-inset-right, 0px)";
      const obstacles = Array.from(
        document.querySelectorAll<HTMLElement>("button, a, input, select, textarea, [role=button]")
      )
        .filter((node) => node !== element && !element.contains(node))
        .map((node) => node.getBoundingClientRect())
        .filter((rect) => rect.width > 0 && rect.height > 0);

      const free = COIN_POSITIONS.find((candidate) => {
        const x = candidate.side === "right" ? window.innerWidth - margin - width : margin;
        const y = window.innerHeight - candidate.bottom - height;
        if (x < 4 || y < 4) return false;
        return !obstacles.some(
          (rect) => !(rect.right <= x || rect.left >= x + width || rect.bottom <= y || rect.top >= y + height)
        );
      });

      if (!free) {
        element.style.visibility = "hidden";
        return;
      }
      element.style.visibility = "visible";
      element.style.left = free.side === "left" ? `max(${margin}px, ${safeSide})` : "auto";
      element.style.right = free.side === "right" ? `max(${margin}px, ${safeSide})` : "auto";
      element.style.bottom = `calc(${free.bottom}px + ${safeBottom})`;
    };
    const frame = window.requestAnimationFrame(apply);
    const timer = window.setInterval(apply, 700);
    window.addEventListener("scroll", apply, { passive: true });
    window.addEventListener("resize", apply);
    return () => {
      window.cancelAnimationFrame(frame);
      window.clearInterval(timer);
      window.removeEventListener("scroll", apply);
      window.removeEventListener("resize", apply);
    };
  }, [hidden, loading, user, location.pathname]);

  if (loading || !user || hidden) return null;

  return (
    <button
      ref={coinRef}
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
