import { useEffect, useRef, useState } from "react";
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
  "/ajustes",
  "/admin"
];

const STORAGE_KEY = "griid:coin:pos";
const COIN_SIZE = 62;
const EDGE = 8;
const BOTTOM_MARGIN = 80;

type CoinPosition = { x: number; y: number };

function clampPosition(position: CoinPosition): CoinPosition {
  if (typeof window === "undefined") return position;
  const maxX = Math.max(EDGE, window.innerWidth - COIN_SIZE - EDGE);
  const maxY = Math.max(EDGE, window.innerHeight - BOTTOM_MARGIN - COIN_SIZE);
  return {
    x: Math.min(Math.max(EDGE, position.x), maxX),
    y: Math.min(Math.max(EDGE, position.y), maxY)
  };
}

function defaultPosition(): CoinPosition {
  if (typeof window === "undefined") return { x: 16, y: 120 };
  return clampPosition({
    x: window.innerWidth - COIN_SIZE - 16,
    y: window.innerHeight - BOTTOM_MARGIN - COIN_SIZE
  });
}

function readPosition(): CoinPosition {
  try {
    const stored = JSON.parse(localStorage.getItem(STORAGE_KEY) || "null") as CoinPosition | null;
    if (stored && Number.isFinite(stored.x) && Number.isFinite(stored.y)) return clampPosition(stored);
  } catch {
    // Storage can be unavailable in private mode; the default still works.
  }
  return defaultPosition();
}

export function WalletCoin() {
  const { user, loading } = useSession();
  const navigate = useNavigate();
  const location = useLocation();
  const [position, setPosition] = useState<CoinPosition>(readPosition);
  const positionRef = useRef(position);
  const coinRef = useRef<HTMLButtonElement>(null);
  const [dragging, setDragging] = useState(false);
  const [spinning, setSpinning] = useState(true);
  const drag = useRef<{ startX: number; startY: number; originX: number; originY: number; moved: boolean } | null>(null);
  const suppressClick = useRef(false);
  const hidden =
    location.pathname.endsWith("/chat") ||
    HIDDEN_PREFIXES.some(
      (prefix) => location.pathname === prefix || location.pathname.startsWith(`${prefix}/`)
    );

  useEffect(() => {
    const timer = window.setTimeout(() => setSpinning(false), 900);
    return () => window.clearTimeout(timer);
  }, []);

  useEffect(() => {
    const onResize = () => setPosition((current) => {
      const next = clampPosition(current);
      positionRef.current = next;
      return next;
    });
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const paint = (next: CoinPosition) => {
    const element = coinRef.current;
    if (!element) return;
    element.style.transform = `translate3d(${next.x}px, calc(${next.y}px - var(--coin-safe-bottom, 0px)), 0)`;
  };

  const persist = (next: CoinPosition) => {
    try {
      localStorage.setItem(STORAGE_KEY, JSON.stringify(next));
    } catch {
      // Persistence is best effort; dragging still works this session.
    }
  };

  const onPointerDown = (event: React.PointerEvent<HTMLButtonElement>) => {
    if (event.button !== 0) return;
    event.currentTarget.setPointerCapture(event.pointerId);
    drag.current = {
      startX: event.clientX,
      startY: event.clientY,
      originX: positionRef.current.x,
      originY: positionRef.current.y,
      moved: false
    };
    setDragging(true);
  };

  const onPointerMove = (event: React.PointerEvent<HTMLButtonElement>) => {
    const current = drag.current;
    if (!current) return;
    const coalesced = event.nativeEvent.getCoalescedEvents?.() ?? [];
    const point = coalesced[coalesced.length - 1] ?? event.nativeEvent;
    const next = clampPosition({
      x: current.originX + point.clientX - current.startX,
      y: current.originY + point.clientY - current.startY
    });
    if (Math.abs(point.clientX - current.startX) > 3 || Math.abs(point.clientY - current.startY) > 3) {
      current.moved = true;
    }
    positionRef.current = next;
    paint(next);
  };

  const finishDrag = (event: React.PointerEvent<HTMLButtonElement>) => {
    if (!drag.current) return;
    const moved = drag.current.moved;
    drag.current = null;
    const finalPosition = positionRef.current;
    if (event.currentTarget.hasPointerCapture(event.pointerId)) {
      event.currentTarget.releasePointerCapture(event.pointerId);
    }
    positionRef.current = finalPosition;
    paint(finalPosition);
    setPosition(finalPosition);
    setDragging(false);
    persist(finalPosition);
    if (moved) {
      suppressClick.current = true;
      window.setTimeout(() => { suppressClick.current = false; }, 0);
    }
  };

  const onClick = () => {
    if (suppressClick.current) return;
    navigate("/wallet");
  };

  if (loading || !user || hidden) return null;

  return (
    <button
      type="button"
      ref={coinRef}
      className={styles.coinWrap}
      style={{
        transform: `translate3d(${position.x}px, calc(${position.y}px - var(--coin-safe-bottom, 0px)), 0)`
      }}
      onClick={onClick}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={finishDrag}
      onPointerCancel={finishDrag}
      onLostPointerCapture={finishDrag}
      aria-label="Abrir GRIID Wallet. Arrastra para mover."
      title="GRIID Wallet"
      data-testid="griid-wallet-coin"
      data-pull-ignore
      data-dragging={dragging ? "true" : undefined}
      data-cargando={spinning ? "true" : undefined}
    >
      <span className={styles.spinner} aria-hidden="true" />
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
