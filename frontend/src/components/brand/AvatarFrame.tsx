import { frameArtFor } from "../../lib/api";
import styles from "./AvatarFrame.module.css";

const MIN_FRAME_SIZE = 32;

export function AvatarFrame({ frame, size }: { frame?: string | null; size: number }) {
  const art = frameArtFor(frame);
  if (!art || size < MIN_FRAME_SIZE) return null;
  return (
    <span
      className={styles.frame}
      style={{
        backgroundImage: `url("${art}")`,
        width: "200%",
        height: "200%"
      }}
      aria-hidden="true"
    />
  );
}
