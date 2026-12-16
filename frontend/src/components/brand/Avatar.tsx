import type { KeyboardEvent, MouseEvent } from "react";
import { useNavigate } from "react-router-dom";
import { avatarFor, type User } from "../../lib/api";
import { PresenceDot } from "../social/PresenceDot";
import { AvatarFrame } from "./AvatarFrame";
import styles from "./Avatar.module.css";

const DEFAULT_AVATAR = `${import.meta.env.BASE_URL}assets/stitch/original/0ad60c3c7a48c1298434.jpg`;

export function Avatar({
  user,
  src,
  size = 40,
  ring = "muted",
  alt,
  fit = "cover",
  className = "",
  online,
  profileId
}: {
  user?: Partial<User> | null;
  src?: string;
  size?: number;
  ring?: "gold" | "violet" | "cyan" | "muted" | "plain";
  alt?: string;
  fit?: "cover" | "contain";
  className?: string;
  online?: boolean;
  profileId?: number | null;
}) {
  const navigate = useNavigate();
  const source = src || (user ? avatarFor(user) : DEFAULT_AVATAR);
  const label = alt ?? user?.display_name ?? "Avatar de GRIID";
  const target = profileId === undefined ? user?.id : profileId;
  const isOnline = online ?? Boolean(user?.is_online);

  const openProfile = (event: MouseEvent<HTMLSpanElement> | KeyboardEvent<HTMLSpanElement>) => {
    event.preventDefault();
    event.stopPropagation();
    if (target) navigate(`/u/${target}`);
  };

  return (
    <span
      className={`${styles.avatar} ${styles[ring]} ${target ? styles.clickable : ""} ${className}`.trim()}
      style={{ width: size, height: size }}
      role={target ? "link" : undefined}
      tabIndex={target ? 0 : undefined}
      aria-label={target ? `Abrir perfil de ${label}` : undefined}
      onClick={target ? openProfile : undefined}
      onKeyDown={target ? (event) => {
        if (event.key === "Enter" || event.key === " ") openProfile(event);
      } : undefined}
    >
      <span className={styles.imageWrap}>
        <img src={source} alt={label} loading="lazy" style={{ objectFit: fit }} />
      </span>
      <AvatarFrame frame={user?.frame} size={size} />
      <PresenceDot online={isOnline} />
    </span>
  );
}
