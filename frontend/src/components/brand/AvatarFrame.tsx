import { frameArtFor } from "../../lib/api";
import styles from "./AvatarFrame.module.css";

const MIN_FRAME_SIZE = 32;

function frameScale(size: number) {
  return size >= 48 ? 160 : 150;
}

export function AvatarFrame({ frame, size }: { frame?: string | null; size: number }) {
  const art = frameArtFor(frame);
  if (!art || size < MIN_FRAME_SIZE) return null;
  return (
    <span
      className={styles.frame}
      style={{
        backgroundImage: `url("${art}")`,
        width: `${frameScale(size)}%`,
        height: `${frameScale(size)}%`
      }}
      aria-hidden="true"
    />
  );
}
