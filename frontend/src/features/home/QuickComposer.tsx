import { useRef } from "react";
import { useNavigate } from "react-router-dom";
import { avatarFor } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useSocial } from "../social/SocialProvider";
import { GriidAvatar } from "../../design-system";
import { Icon } from "../../components/foundation/Icon";
import styles from "./QuickComposer.module.css";

const MEDIA_ACCEPT = "image/png,image/jpeg,image/webp,image/gif,video/mp4,video/webm,video/ogg";

export function QuickComposer() {
  const { user } = useSession();
  const { openComposer } = useSocial();
  const navigate = useNavigate();
  const photoRef = useRef<HTMLInputElement>(null);
  const videoRef = useRef<HTMLInputElement>(null);

  const choose = (input: HTMLInputElement | null) => {
    const file = input?.files?.[0] ?? null;
    if (input) input.value = "";
    if (file) openComposer({ file });
  };

  return (
    <section className={styles.composer} aria-label="Crear publicación rápida" data-testid="quick-composer">
      <button type="button" className={styles.prompt} onClick={() => openComposer()}>
        <GriidAvatar
          src={user ? avatarFor(user) : undefined}
          alt={user ? `Avatar de ${user.display_name}` : "Avatar de GRIID"}
          size={42}
          ring={user ? "gold" : "muted"}
          online={user?.is_online}
        />
        <span className={styles.promptText}>¿Qué estás pensando?</span>
        <span className={styles.promptIcon} aria-hidden="true">
          <Icon name="edit_square" size={20} />
        </span>
      </button>

      <div className={styles.actions} role="group" aria-label="Acciones para publicar">
        <button type="button" className={styles.action} onClick={() => photoRef.current?.click()}>
          <Icon name="photo_library" size={19} />
          Foto
        </button>
        <button type="button" className={styles.action} onClick={() => videoRef.current?.click()}>
          <Icon name="videocam" size={19} />
          Vídeo
        </button>
        <button type="button" className={styles.action} onClick={() => navigate("/crear?tab=historia")}>
          <Icon name="auto_stories" size={19} />
          Historia
        </button>
      </div>

      <input
        ref={photoRef}
        className={styles.fileInput}
        type="file"
        accept={MEDIA_ACCEPT}
        aria-label="Elegir foto"
        onChange={(event) => choose(event.currentTarget)}
      />
      <input
        ref={videoRef}
        className={styles.fileInput}
        type="file"
        accept="video/mp4,video/webm,video/ogg"
        aria-label="Elegir vídeo"
        onChange={(event) => choose(event.currentTarget)}
      />
    </section>
  );
}
