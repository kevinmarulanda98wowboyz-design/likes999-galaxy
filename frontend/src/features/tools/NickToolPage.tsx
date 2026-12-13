import { useMemo, useState } from "react";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidButton,
  GriidCard,
  GriidInput,
  GriidSelect
} from "../../design-system";
import styles from "./Tools.module.css";
import { copyText } from "./utils";

const BRACKETS = [
  { id: "square", open: "[", close: "]", label: "[ ]" },
  { id: "corner", open: "『", close: "』", label: "『 』" },
  { id: "lenticular", open: "【", close: "】", label: "【 】" },
  { id: "double", open: "〘", close: "〙", label: "〘 〙" },
  { id: "bolt", open: "⚡", close: "⚡", label: "⚡ ⚡" },
  { id: "sui", open: "亗", close: "亗", label: "亗 亗" }
] as const;

const STYLES = {
  competitive: ["SNIPER", "RUSH", "CLUTCH", "ACE", "FURY", "TITAN", "PHANTOM"],
  creative: ["NOVA", "PIXEL", "NEON", "VIBE", "LUNA", "ECHO", "ORBIT"],
  squad: ["SQUAD", "DUO", "TEAM", "LOBBY", "ALLY", "TRIO", "UNIT"]
} as const;

const STYLE_OPTIONS = [
  { value: "competitive", label: "Competitivo" },
  { value: "creative", label: "Creativo" },
  { value: "squad", label: "Escuadra" }
];

const SPACES = [
  { value: "\u3164", label: "Espacio grande", hint: "U+3164" },
  { value: "\uFFA0", label: "Espacio pequeño", hint: "U+FFA0" },
  { value: "\u2800", label: "Braille vacío", hint: "U+2800" }
];

type StyleKey = keyof typeof STYLES;

function cleanBase(value: string): string {
  return value.replace(/\s+/g, "").slice(0, 12);
}

function buildVariants(base: string, bracket: (typeof BRACKETS)[number], style: StyleKey) {
  const word = STYLES[style][0] || "PRO";
  const upper = base.toUpperCase() || "NICK";
  const spaced = upper.split("").join(" ");
  return [
    { category: "Corchetes", value: `${bracket.open}${upper}${bracket.close}` },
    { category: "Táctico", value: `⚡ ${upper} ⚡` },
    { category: "Símbolos", value: `꧁ঔৣ☬✞${upper}✞☬ঔৣ꧂` },
    { category: "Espaciado", value: spaced },
    { category: "Clan", value: `${bracket.open}${upper}${bracket.close} 亗` },
    { category: "Japonés", value: `〆 ${upper} 〆` },
    { category: "Estilo", value: `${upper}${word}` },
    { category: "Competitivo", value: `${bracket.open}${word}${bracket.close}${upper}` }
  ];
}

export function NickToolPage() {
  const toast = useToast();
  const [base, setBase] = useState("GRIID");
  const [style, setStyle] = useState<StyleKey>("competitive");
  const [bracketId, setBracketId] = useState<(typeof BRACKETS)[number]["id"]>("corner");
  const [clanTag, setClanTag] = useState("GRIID");
  const bracket = BRACKETS.find((item) => item.id === bracketId) ?? BRACKETS[1];
  const variants = useMemo(() => buildVariants(cleanBase(base), bracket, style), [base, bracket, style]);
  const preview = variants[0]?.value || "GRIID";

  function copy(value: string, message = "Copiado al portapapeles.") {
    void copyText(value)
      .then(() => toast.push(message, "success"))
      .catch(() => toast.push("El navegador no permitió copiar.", "error"));
  }

  function randomize() {
    const words = Object.values(STYLES).flat();
    const next = words[Math.floor(Math.random() * words.length)] || "NICK";
    setBase(next);
    toast.push(`Base generada: ${next}`, "info");
  }

  function toggleCase() {
    setBase((current) => (current === current.toUpperCase() ? current.toLowerCase() : current.toUpperCase()));
  }

  return (
    <GriidAppShell headerVariant="stack" title="Generador de Nick">
      <div className={styles.page}>
        <header className={styles.head}>
          <span className={styles.eyebrow}>Herramientas</span>
          <h1>Generador de Nick</h1>
          <p>
            Combina tu nombre con corchetes, símbolos y espacios Unicode que Free
            Fire acepta. Todo se genera en tu navegador.
          </p>
        </header>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Tu base</h2>
              <p>Escribe el nombre que quieres transformar.</p>
            </div>
            <span className={styles.eyebrow}>{base.length}/12</span>
          </div>
          <GriidInput
            value={base}
            onChange={(event) => setBase(cleanBase(event.target.value))}
            placeholder="DARK, GHOST, KEVIN..."
            maxLength={12}
            autoComplete="off"
            trailing={
              base ? (
                <button
                  type="button"
                  className={styles.copyMini}
                  aria-label="Borrar nombre"
                  onClick={() => setBase("")}
                >
                  <Icon name="close" size={15} />
                </button>
              ) : undefined
            }
          />
          <div className={styles.formRow}>
            <GriidSelect
              label="Estilo"
              value={style}
              onChange={(event) => setStyle(event.target.value as StyleKey)}
              options={STYLE_OPTIONS}
            />
            <div className={styles.actions}>
              <GriidButton variant="secondary" size="sm" onClick={randomize}>
                <Icon name="casino" size={15} />
                Aleatorio
              </GriidButton>
              <GriidButton variant="ghost" size="sm" onClick={toggleCase}>
                <Icon name="text_fields" size={15} />
                Mayúsculas
              </GriidButton>
            </div>
          </div>
        </GriidCard>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Corchetes y símbolos</h2>
              <p>Elige el marco que se aplica a las variantes.</p>
            </div>
          </div>
          <div className={styles.bracketGrid}>
            {BRACKETS.map((item) => (
              <button
                key={item.id}
                type="button"
                className={`${styles.bracket} ${item.id === bracketId ? styles.bracketActive : ""}`.trim()}
                onClick={() => setBracketId(item.id)}
                aria-pressed={item.id === bracketId}
              >
                {item.label}
              </button>
            ))}
          </div>
        </GriidCard>

        <div className={styles.previewBox}>{preview}</div>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Variantes listas</h2>
              <p>Copia la que te guste. No se guarda en el servidor.</p>
            </div>
            <GriidButton variant="secondary" size="sm" onClick={() => copy(preview, "Nick principal copiado.")}>
              <Icon name="content_copy" size={15} />
              Copiar principal
            </GriidButton>
          </div>
          <div className={styles.nickGrid}>
            {variants.map((variant) => (
              <div className={styles.nickRow} key={`${variant.category}-${variant.value}`}>
                <div>
                  <span className={styles.nickCategory}>{variant.category}</span>
                  <div className={styles.nickValue}>{variant.value}</div>
                </div>
                <GriidButton variant="secondary" size="sm" onClick={() => copy(variant.value)}>
                  <Icon name="content_copy" size={15} />
                  Copiar
                </GriidButton>
              </div>
            ))}
          </div>
        </GriidCard>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Espacios invisibles</h2>
              <p>Free Fire no acepta el espacio normal. Usa estos caracteres.</p>
            </div>
          </div>
          <div className={styles.spaceGrid}>
            {SPACES.map((space) => (
              <button
                key={space.hint}
                type="button"
                className={styles.spaceButton}
                onClick={() => copy(space.value, `${space.label} copiado.`)}
              >
                <strong>␣</strong>
                <span>{space.label}</span>
                <small>{space.hint}</small>
              </button>
            ))}
          </div>
        </GriidCard>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Vista previa de clan</h2>
              <p>El tag usa el mismo marco seleccionado.</p>
            </div>
            <GriidButton variant="secondary" size="sm" onClick={() => copy(`${bracket.open}${cleanBase(clanTag).toUpperCase()}${bracket.close}`, "Tag copiado.")}>
              <Icon name="content_copy" size={15} />
              Copiar tag
            </GriidButton>
          </div>
          <GriidInput
            value={clanTag}
            onChange={(event) => setClanTag(cleanBase(event.target.value).toUpperCase())}
            maxLength={8}
            placeholder="TAG"
          />
          <div className={styles.previewBox}>
            {bracket.open}{cleanBase(clanTag).toUpperCase() || "TAG"}{bracket.close}
          </div>
          <div className={styles.notice}>
            <Icon name="info" size={16} className={styles.noticeIcon} />
            <span>
              Algunos símbolos pueden no ser compatibles con todos los teclados o
              regiones. Prueba el nick en el juego antes de usarlo de forma
              permanente.
            </span>
          </div>
        </GriidCard>
      </div>
    </GriidAppShell>
  );
}
