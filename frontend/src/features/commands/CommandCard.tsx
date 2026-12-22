import { useMemo, useState } from "react";
import { api, postMediaFor, type CommandCategory, type CommandRisk, type Post } from "../../lib/api";
import { copyText } from "../../lib/clipboard";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import { GriidBottomSheet } from "../../design-system";
import styles from "./CommandCard.module.css";

const CATEGORY: Record<CommandCategory, { label: string; icon: string }> = {
  adb: { label: "ADB", icon: "terminal" },
  brevent: { label: "Brevent", icon: "layers" },
  setedit: { label: "SetEdit", icon: "settings" },
  sensitivity: { label: "Sensibilidad", icon: "tune" },
  other: { label: "Otro", icon: "code" }
};

const RISK: Record<CommandRisk, string> = {
  safe: "Seguro",
  advanced: "Avanzado",
  dangerous: "Peligroso"
};

const REQUIREMENT: Record<string, string> = {
  adb: "ADB",
  root: "Root",
  shizuku: "Shizuku",
  brevent: "Brevent",
  setedit: "SetEdit",
  pc: "PC"
};

function requirementLabel(value: string): string {
  return REQUIREMENT[value] || value;
}

export function CommandCard({
  post,
  variant = "feed"
}: {
  post: Post;
  variant?: "feed" | "profile";
}) {
  const command = post.command;
  const { push } = useToast();
  const [open, setOpen] = useState(false);
  const [copied, setCopied] = useState("");
  const [copyCount, setCopyCount] = useState(command?.copy_count || 0);
  const cover = useMemo(
    () => postMediaFor(post.media_url || post.media?.[0]?.url || ""),
    [post.media, post.media_url]
  );
  if (!command) return null;
  const category = CATEGORY[command.category] || CATEGORY.other;
  const count = command.entries.length;
  const preview = command.entries[0];

  const copy = async (text: string, key: string) => {
    if (!text) return;
    try {
      await copyText(text);
      setCopied(key);
      window.setTimeout(() => setCopied(""), 1800);
      push(count > 1 && key === "all" ? "Pack copiado." : "Comando copiado.", "success");
      void api.copyCommand(post.id).then((result) => setCopyCount(result.copy_count)).catch(() => undefined);
    } catch {
      push("No se pudo copiar. Mantén pulsado el comando para seleccionarlo.", "error");
    }
  };

  return (
    <article className={`${styles.card} ${variant === "profile" ? styles.profile : ""}`.trim()} data-testid="command-card">
      <div className={styles.coverWrap}>
        {cover ? (
          <img className={styles.cover} src={cover} alt="" loading="lazy" />
        ) : (
          <div className={styles.coverFallback} aria-hidden="true">
            <Icon name={category.icon} size={42} filled />
            <span>{category.label}</span>
          </div>
        )}
        <span className={styles.category}>{category.label}</span>
        <span className={`${styles.risk} ${styles[`risk_${command.risk}`]}`}>{RISK[command.risk]}</span>
      </div>

      <div className={styles.body}>
        <h3 className={styles.title}>{post.body}</h3>
        {command.summary ? <p className={styles.summary}>{command.summary}</p> : null}
        <div className={styles.meta}>
          <span><Icon name="code" size={14} /> {count} {count === 1 ? "comando" : "comandos"}</span>
          <span><Icon name="content_copy" size={14} /> {copyCount} copias</span>
          {command.tested_on ? <span><Icon name="verified" size={14} /> {command.tested_on}</span> : null}
        </div>
        {preview ? (
          <pre className={styles.preview} aria-label="Vista previa del comando">{preview.text}</pre>
        ) : null}
        <div className={styles.actions}>
          <button type="button" className={styles.copyButton} onClick={() => void copy(command.entries.map((entry) => entry.text).join("\n"), "all")}>
            <Icon name={copied === "all" ? "check" : "content_copy"} size={16} />
            {copied === "all" ? "Copiado" : count > 1 ? "Copiar pack" : "Copiar"}
          </button>
          <button type="button" className={styles.detailButton} onClick={() => setOpen(true)}>
            Ver detalle
            <Icon name="chevron_right" size={16} />
          </button>
        </div>
      </div>

      <GriidBottomSheet open={open} onClose={() => setOpen(false)} title={post.body} description={command.summary || "Comando de la comunidad"} compact>
        <div className={styles.sheet}>
          <div className={styles.sheetBadges}>
            <span className={styles.category}>{category.label}</span>
            <span className={`${styles.risk} ${styles[`risk_${command.risk}`]}`}>{RISK[command.risk]}</span>
            {command.requirements.map((item) => <span key={item} className={styles.requirement}>{requirementLabel(item)}</span>)}
          </div>
          <div className={styles.entries}>
            {command.entries.map((entry) => (
              <section key={entry.id} className={styles.entry}>
                <header className={styles.entryHead}>
                  <strong>{entry.label}</strong>
                  <button type="button" className={styles.entryCopy} onClick={() => void copy(entry.text, `entry-${entry.id}`)}>
                    <Icon name={copied === `entry-${entry.id}` ? "check" : "content_copy"} size={15} />
                    {copied === `entry-${entry.id}` ? "Copiado" : "Copiar"}
                  </button>
                </header>
                <pre>{entry.text}</pre>
                {entry.note ? <p>{entry.note}</p> : null}
              </section>
            ))}
          </div>
          {command.revert_text ? (
            <section className={styles.revert}>
              <strong><Icon name="undo" size={15} /> Cómo revertir</strong>
              <pre>{command.revert_text}</pre>
            </section>
          ) : null}
          {command.android_min || command.android_max ? (
            <p className={styles.compatibility}>
              Android: {command.android_min || "sin mínimo"}{command.android_max ? ` – ${command.android_max}` : ""}
            </p>
          ) : null}
          {command.source_url ? (
            <a className={styles.source} href={command.source_url} target="_blank" rel="noreferrer noopener">
              <Icon name="link" size={15} /> Ver fuente original
            </a>
          ) : null}
          <p className={styles.warning}>
            <Icon name="warning" size={15} />
            Revisa el comando antes de ejecutarlo. GRIID no ejecuta nada: solo copia el texto.
          </p>
          <button type="button" className={styles.allButton} onClick={() => void copy(command.entries.map((entry) => entry.text).join("\n"), "all")}>
            <Icon name={copied === "all" ? "check" : "content_copy"} size={16} />
            {copied === "all" ? "Copiado" : count > 1 ? "Copiar todos los comandos" : "Copiar comando"}
          </button>
        </div>
      </GriidBottomSheet>
    </article>
  );
}
