import { frameArtFor } from "../../lib/api";
import styles from "./AvatarFrame.module.css";

const MIN_FRAME_SIZE = 32;

function scaleFor(size: number) {
  if (size >= 72) return 2;
  if (size >= 48) return 1.7;
  return 1.45;
}

export function AvatarFrame({ frame, size }: { frame?: string | null; size: number }) {
  const art = frameArtFor(frame);
  if (!art || size < MIN_FRAME_SIZE) return null;
  const scale = scaleFor(size);
  return (
    <span
      className={styles.frame}
      style={{
        backgroundImage: `url("${art}")`,
        width: `${scale * 100}%`,
        height: `${scale * 100}%`
      }}
      aria-hidden="true"
    />
  );
}
