import { useState } from "react";
import { Icon } from "../../components/foundation/Icon";
import { EMOJI_GROUPS } from "./emoji";
import styles from "./EmojiPicker.module.css";

export function EmojiPicker({
  onPick,
  onClose
}: {
  onPick: (emoji: string) => void;
  onClose: () => void;
}) {
  const [groupId, setGroupId] = useState(EMOJI_GROUPS[0].id);
  const group = EMOJI_GROUPS.find((item) => item.id === groupId) ?? EMOJI_GROUPS[0];

  return (
    <div className={styles.panel} id="chat-emoji-picker" role="dialog" aria-label="Elegir emoji">
      <div className={styles.head}>
        <strong>Emojis</strong>
        <button type="button" className={styles.close} onClick={onClose} aria-label="Cerrar emojis">
          <Icon name="close" size={18} />
        </button>
      </div>
      <div className={styles.tabs} role="tablist" aria-label="Categorías de emojis">
        {EMOJI_GROUPS.map((item) => (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={item.id === group.id}
            className={`${styles.tab} ${item.id === group.id ? styles.tabActive : ""}`.trim()}
            onClick={() => setGroupId(item.id)}
          >
            {item.label}
          </button>
        ))}
      </div>
      <div className={styles.grid} role="listbox" aria-label={`Emojis de ${group.label}`}>
        {group.emojis.map((emoji) => (
          <button
            key={`${group.id}-${emoji}`}
            type="button"
            role="option"
            className={styles.cell}
            aria-label={emoji}
            onClick={() => onPick(emoji)}
          >
            {emoji}
          </button>
        ))}
      </div>
    </div>
  );
}
