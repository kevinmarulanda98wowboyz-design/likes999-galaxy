import { avatarFor, type User } from "../../lib/api";
import styles from "./Avatar.module.css";

const DEFAULT_AVATAR = `${import.meta.env.BASE_URL}assets/stitch/original/0ad60c3c7a48c1298434.jpg`;

export function Avatar({
  user,
  src,
  size = 40,
  ring = "muted",
  alt,
  fit = "cover",
  className = ""
}: {
  user?: Partial<User> | null;
  src?: string;
  size?: number;
  ring?: "gold" | "violet" | "cyan" | "muted" | "plain";
  alt?: string;
  fit?: "cover" | "contain";
  className?: string;
}) {
  const source = src || (user ? avatarFor(user) : DEFAULT_AVATAR);
  const label = alt ?? user?.display_name ?? "Avatar de GRIID";

  return (
    <span
      className={`${styles.avatar} ${styles[ring]} ${className}`.trim()}
      style={{ width: size, height: size }}
    >
      <span className={styles.imageWrap}>
        <img src={source} alt={label} loading="lazy" style={{ objectFit: fit }} />
      </span>
    </span>
  );
}
