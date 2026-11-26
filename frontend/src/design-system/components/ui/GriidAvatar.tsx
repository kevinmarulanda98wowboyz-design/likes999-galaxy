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
  return (
    <span
      className={`${styles.avatar} ${RING_CLASS[ring]} ${className}`.trim()}
      style={{ width: size, height: size }}
    >
      <span className={styles.avatarWrap}>
        <img src={src} alt={alt} loading="lazy" />
      </span>
    </span>
  );
}
