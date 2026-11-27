import { useEffect, useRef, useState } from "react";
import { asset } from "../../../lib/api";
import styles from "../../styles/components.module.css";

export type GriidAvatarRing = "gold" | "violet" | "cyan" | "muted" | "plain";

const RING_CLASS: Record<GriidAvatarRing, string> = {
  gold: styles.avatarGold,
  violet: styles.avatarViolet,
  cyan: styles.avatarCyan,
  muted: styles.avatarMuted,
  plain: styles.avatarPlain
};

const DEFAULT_AVATAR = asset("original/0ad60c3c7a48c1298434.jpg");

export function GriidAvatar({
  src = DEFAULT_AVATAR,
  alt = "Avatar de GRIID",
  size = 40,
  ring = "muted",
  className = ""
}: {
  src?: string;
  alt?: string;
  size?: number;
  ring?: GriidAvatarRing;
  className?: string;
}) {
  const [loaded, setLoaded] = useState(false);
  const [failed, setFailed] = useState(false);
  const imageRef = useRef<HTMLImageElement>(null);

  useEffect(() => {
    setLoaded(false);
    setFailed(false);
    const image = imageRef.current;
    if (image?.complete) {
      if (image.naturalWidth > 0) setLoaded(true);
      else setFailed(true);
    }
  }, [src]);

  const initials = alt
    .replace(/^Avatar de /i, "")
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0])
    .join("")
    .toUpperCase() || "G";

  return (
    <span
      className={`${styles.avatar} ${RING_CLASS[ring]} ${className}`.trim()}
      style={{ width: size, height: size }}
    >
      <span className={styles.avatarWrap}>
        {!loaded || failed ? (
          <span
            className={styles.avatarFallback}
            style={{ fontSize: Math.max(11, Math.round(size * 0.28)) }}
            aria-hidden="true"
          >
            {initials}
          </span>
        ) : null}
        {!failed ? (
          <img
            ref={imageRef}
            src={src}
            alt={alt}
            loading="eager"
            className={loaded ? styles.avatarImageLoaded : styles.avatarImageLoading}
            onLoad={() => setLoaded(true)}
            onError={() => setFailed(true)}
          />
        ) : null}
      </span>
    </span>
  );
}
