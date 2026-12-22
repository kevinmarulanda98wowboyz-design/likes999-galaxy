import { useEffect, useId, useRef, useState, type ChangeEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, type CommandCategory, type CommandFormat, type CommandRisk } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { useBack } from "../../lib/useBack";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidBottomSheet } from "../../design-system";
import {
  COVER_FONTS,
  COVER_HEIGHT,
  COVER_PALETTES,
  COVER_WIDTH,
  drawCommandCover,
  prepareCoverFonts,
  renderCommandCover,
  type CoverDesign
} from "./coverDesign";
import styles from "./CreateCommandPage.module.css";

type EntryDraft = { id: string; label: string; text: string; note: string };

const CATEGORIES: Array<{ value: CommandCategory; label: string; hint: string }> = [
  { value: "adb", label: "ADB", hint: "Comandos de Android Debug Bridge" },
  { value: "brevent", label: "Brevent", hint: "Control de segundo plano" },
  { value: "setedit", label: "SetEdit", hint: "Clave y valor de configuración" },
  { value: "sensitivity", label: "Sensibilidad", hint: "Presets y ajustes de juego" },
  { value: "other", label: "Otro", hint: "Otros ajustes" }
];

const FORMATS: Array<{ value: CommandFormat; label: string }> = [
  { value: "shell", label: "Comando shell" },
  { value: "key_value", label: "Clave = valor" },
  { value: "preset", label: "Preset / valores" }
];

const RISKS: Array<{ value: CommandRisk; label: string }> = [
  { value: "safe", label: "Seguro" },
  { value: "advanced", label: "Avanzado" },
  { value: "dangerous", label: "Peligroso" }
];

const REQUIREMENTS = [
  ["adb", "ADB"],
  ["pc", "PC"],
  ["root", "Root"],
  ["shizuku", "Shizuku"],
  ["brevent", "Brevent"],
  ["setedit", "SetEdit"]
] as const;

type CommandSelectProps<T extends string> = {
  label: string;
  value: T;
  options: Array<{ value: T; label: string; hint?: string }>;
  onChange: (value: T) => void;
};

function CommandSelect<T extends string>({ label, value, options, onChange }: CommandSelectProps<T>) {
  const [open, setOpen] = useState(false);
  const [dropUp, setDropUp] = useState(false);
  const rootRef = useRef<HTMLDivElement>(null);
  const labelId = useId();
  const selected = options.find((option) => option.value === value) ?? options[0];

  useEffect(() => {
    if (!open) return;
    const rect = rootRef.current?.getBoundingClientRect();
    if (rect) setDropUp(window.innerHeight - rect.bottom < 170);
    const closeOnOutside = (event: PointerEvent) => {
      if (!rootRef.current?.contains(event.target as Node)) setOpen(false);
    };
    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === "Escape") setOpen(false);
    };
    document.addEventListener("pointerdown", closeOnOutside);
    document.addEventListener("keydown", closeOnEscape);
    return () => {
      document.removeEventListener("pointerdown", closeOnOutside);
      document.removeEventListener("keydown", closeOnEscape);
    };
  }, [open]);

  return (
    <div className={styles.field} ref={rootRef}>
      <span id={labelId}>{label}</span>
      <button
        type="button"
        className={styles.selectButton}
        aria-labelledby={labelId}
        aria-haspopup="listbox"
        aria-expanded={open}
        onClick={() => setOpen((current) => !current)}
      >
        <span>{selected.label}</span>
        <Icon name="expand_more" size={18} className={`${styles.selectChevron} ${open ? styles.selectChevronOpen : ""}`.trim()} />
      </button>
      {open ? (
        <div className={`${styles.selectMenu} ${dropUp ? styles.selectMenuUp : ""}`.trim()} role="listbox" aria-labelledby={labelId}>
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              role="option"
              aria-selected={option.value === value}
              className={styles.selectOption}
              onClick={() => {
                onChange(option.value);
                setOpen(false);
              }}
            >
              <span className={styles.selectOptionText}>
                <strong>{option.label}</strong>
                {option.hint ? <small>{option.hint}</small> : null}
              </span>
              {option.value === value ? <Icon name="check" size={16} /> : null}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}

let nextId = 1;
function draft(): EntryDraft {
  return { id: `entry-${nextId++}`, label: "", text: "", note: "" };
}

export function CreateCommandPage() {
  const navigate = useNavigate();
  const back = useBack("/crear");
  const { user } = useSession();
  const { push } = useToast();
  const coverInput = useRef<HTMLInputElement>(null);
  const [title, setTitle] = useState("");
  const [summary, setSummary] = useState("");
  const [category, setCategory] = useState<CommandCategory>("adb");
  const [format, setFormat] = useState<CommandFormat>("shell");
  const [formatTouched, setFormatTouched] = useState(false);
  const [risk, setRisk] = useState<CommandRisk>("advanced");
  const [requirements, setRequirements] = useState<string[]>([]);
  const [cover, setCover] = useState("");
  const [coverBusy, setCoverBusy] = useState(false);
  const [coverDesignerOpen, setCoverDesignerOpen] = useState(false);
  const [coverDesignBusy, setCoverDesignBusy] = useState(false);
  const [coverDesign, setCoverDesign] = useState<CoverDesign>({
    text: "",
    subtitle: "",
    palette: "amber",
    font: "grotesk",
    align: "center"
  });
  const coverPreviewRef = useRef<HTMLCanvasElement>(null);
  const [entries, setEntries] = useState<EntryDraft[]>([draft()]);
  const [revertText, setRevertText] = useState("");
  const [testedOn, setTestedOn] = useState("");
  const [androidMin, setAndroidMin] = useState("");
  const [androidMax, setAndroidMax] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [busy, setBusy] = useState(false);
  const categoryLabel = CATEGORIES.find((item) => item.value === category)?.label ?? "Comando";

  useEffect(() => {
    if (!coverDesignerOpen) return;
    let cancelled = false;
    void prepareCoverFonts().then(() => {
      if (!cancelled && coverPreviewRef.current) {
        drawCommandCover(coverPreviewRef.current, coverDesign, categoryLabel);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [categoryLabel, coverDesign, coverDesignerOpen]);

  const updateEntry = (id: string, patch: Partial<EntryDraft>) => {
    setEntries((current) => current.map((entry) => entry.id === id ? { ...entry, ...patch } : entry));
  };

  const chooseCover = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!file.type.startsWith("image/")) {
      push("Elige una imagen JPG, PNG o WebP.", "error");
      return;
    }
    setCoverBusy(true);
    try {
      const uploaded = await api.uploadImage(file);
      setCover(uploaded.url);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo subir la portada.", "error");
    } finally {
      setCoverBusy(false);
    }
  };

  const openCoverDesigner = () => {
    setCoverDesign((current) => ({
      ...current,
      text: current.text.trim() ? current.text : title.trim() || "Comando de la comunidad",
      subtitle: current.subtitle.trim() ? current.subtitle : summary.trim() || `${categoryLabel} para Android`
    }));
    setCoverDesignerOpen(true);
  };

  const applyCoverDesign = async () => {
    if (coverDesignBusy) return;
    if (!coverDesign.text.trim()) {
      push("Escribe un texto para la portada.", "error");
      return;
    }
    setCoverDesignBusy(true);
    try {
      const blob = await renderCommandCover(coverDesign, categoryLabel);
      const file = new File([blob], `portada-${Date.now()}.jpg`, { type: "image/jpeg" });
      const uploaded = await api.uploadImage(file);
      setCover(uploaded.url);
      setCoverDesignerOpen(false);
      push("Portada creada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo crear la portada.", "error");
    } finally {
      setCoverDesignBusy(false);
    }
  };

  const toggleRequirement = (value: string) => {
    setRequirements((current) => current.includes(value) ? current.filter((item) => item !== value) : [...current, value]);
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (busy || !user) return;
    const cleanEntries = entries
      .map((entry) => ({ ...entry, text: entry.text.trim(), label: entry.label.trim(), note: entry.note.trim() }))
      .filter((entry) => entry.text);
    if (!title.trim()) {
      push("Ponle un título al comando.", "error");
      return;
    }
    if (!cleanEntries.length) {
      push("Añade al menos un comando.", "error");
      return;
    }
    setBusy(true);
    try {
      const result = await api.createCommand({
        title: title.trim(),
        summary: summary.trim(),
        category,
        format,
        risk,
        requirements,
        cover_url: cover,
        entries: cleanEntries.map(({ label, text, note }) => ({ label, text, note })),
        revert_text: revertText.trim(),
        tested_on: testedOn.trim(),
        android_min: androidMin.trim(),
        android_max: androidMax.trim(),
        source_url: sourceUrl.trim(),
        allow_feed_publish: true
      });
      push("Comando publicado.", "success");
      navigate(`/u/${user.id}?tab=commands`, { replace: true, state: { command: result.post.id } });
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo publicar el comando.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <GriidAppShell headerVariant="stack" title="Crear comando" showBottomNav={false} onBack={back}>
      <form className={styles.page} onSubmit={submit} data-testid="create-command">
        <header className={styles.head}>
          <span className={styles.eyebrow}>Comandos de la comunidad</span>
          <h1>Comparte un ajuste que funcione</h1>
          <p>ADB, Brevent, SetEdit o una sensibilidad. GRIID solo muestra y copia el texto; nunca lo ejecuta.</p>
        </header>

        <section className={styles.card}>
          <div className={styles.coverRow}>
            {cover ? (
              <>
                <button type="button" className={styles.coverThumb} onClick={() => coverInput.current?.click()} disabled={coverBusy} aria-label="Cambiar portada">
                  <img src={cover} alt="Portada del comando" />
                </button>
                <div className={styles.coverActions}>
                  <button type="button" className={styles.coverAction} onClick={() => coverInput.current?.click()} disabled={coverBusy}>
                    <Icon name="add_photo_alternate" size={16} /> Cambiar imagen
                  </button>
                  <button type="button" className={styles.coverAction} onClick={openCoverDesigner} disabled={coverBusy}>
                    <Icon name="palette" size={16} /> Diseñar portada
                  </button>
                  <button type="button" className={styles.coverActionDanger} onClick={() => setCover("")}>
                    <Icon name="close" size={16} /> Quitar
                  </button>
                </div>
              </>
            ) : (
              <div className={styles.coverChoices}>
                <button type="button" className={styles.coverPicker} onClick={() => coverInput.current?.click()} disabled={coverBusy}>
                  <Icon name="add_photo_alternate" size={26} />
                  <strong>Subir imagen</strong>
                  <small>JPG, PNG o WebP</small>
                </button>
                <button type="button" className={styles.coverPicker} onClick={openCoverDesigner}>
                  <Icon name="palette" size={26} />
                  <strong>Crear portada</strong>
                  <small>Fondos y texto</small>
                </button>
              </div>
            )}
            <input ref={coverInput} type="file" accept="image/png,image/jpeg,image/webp" hidden onChange={(event) => void chooseCover(event)} />
          </div>

          <label className={styles.field}>
            <span>Título</span>
            <input value={title} onChange={(event) => setTitle(event.target.value.slice(0, 120))} placeholder="Ej: Activar modo velocidad" maxLength={120} required />
          </label>
          <label className={styles.field}>
            <span>Descripción corta</span>
            <textarea value={summary} onChange={(event) => setSummary(event.target.value.slice(0, 300))} placeholder="Qué hace, en qué dispositivo funciona y qué debes tener en cuenta." rows={2} maxLength={300} />
          </label>

          <div className={styles.grid2}>
            <CommandSelect
              label="Tipo"
              value={category}
              options={CATEGORIES}
              onChange={(next) => {
                setCategory(next);
                if (!formatTouched) setFormat(next === "setedit" ? "key_value" : next === "sensitivity" ? "preset" : "shell");
              }}
            />
            <CommandSelect
              label="Formato"
              value={format}
              options={FORMATS}
              onChange={(next) => {
                setFormat(next);
                setFormatTouched(true);
              }}
            />
          </div>

          <div className={styles.grid2}>
            <CommandSelect
              label="Riesgo"
              value={risk}
              options={RISKS}
              onChange={setRisk}
            />
            <label className={styles.field}>
              <span>Probado en</span>
              <input value={testedOn} onChange={(event) => setTestedOn(event.target.value.slice(0, 120))} placeholder="Ej: Redmi Note 12, Android 14" />
            </label>
          </div>

          <div className={styles.field}>
            <span>Requisitos</span>
            <div className={styles.chips}>
              {REQUIREMENTS.map(([value, label]) => (
                <button key={value} type="button" className={`${styles.chip} ${requirements.includes(value) ? styles.chipOn : ""}`.trim()} onClick={() => toggleRequirement(value)} aria-pressed={requirements.includes(value)}>
                  {label}
                </button>
              ))}
            </div>
          </div>

          <div className={styles.grid2}>
            <label className={styles.field}>
              <span>Android mínimo</span>
              <input value={androidMin} onChange={(event) => setAndroidMin(event.target.value.slice(0, 16))} placeholder="Ej: 12" />
            </label>
            <label className={styles.field}>
              <span>Android máximo</span>
              <input value={androidMax} onChange={(event) => setAndroidMax(event.target.value.slice(0, 16))} placeholder="Ej: 15" />
            </label>
          </div>
        </section>

        <section className={styles.card}>
          <div className={styles.sectionHead}>
            <div>
              <span className={styles.eyebrow}>Texto copiable</span>
              <h2>{entries.length === 1 ? "Comando" : `${entries.length} comandos`}</h2>
            </div>
            <button type="button" className={styles.addButton} onClick={() => setEntries((current) => [...current, draft()])} disabled={entries.length >= 20}>
              <Icon name="add" size={17} /> Añadir
            </button>
          </div>
          <div className={styles.entries}>
            {entries.map((entry, index) => (
              <div key={entry.id} className={styles.entry}>
                <div className={styles.entryHead}>
                  <strong>{index + 1}. {entry.label || "Nuevo comando"}</strong>
                  {entries.length > 1 ? (
                    <button type="button" className={styles.remove} onClick={() => setEntries((current) => current.filter((item) => item.id !== entry.id))} aria-label="Quitar comando">
                      <Icon name="delete" size={17} />
                    </button>
                  ) : null}
                </div>
                <label className={styles.field}>
                  <span>Nombre</span>
                  <input value={entry.label} onChange={(event) => updateEntry(entry.id, { label: event.target.value.slice(0, 80) })} placeholder="Ej: Activar modo velocidad" />
                </label>
                <label className={styles.field}>
                  <span>Comando exacto</span>
                  <textarea value={entry.text} onChange={(event) => updateEntry(entry.id, { text: event.target.value.slice(0, 2000) })} placeholder={"speed_mode_enable = 1"} rows={3} spellCheck={false} />
                </label>
                <label className={styles.field}>
                  <span>Nota opcional</span>
                  <input value={entry.note} onChange={(event) => updateEntry(entry.id, { note: event.target.value.slice(0, 200) })} placeholder="Ej: reinicia para aplicar" />
                </label>
              </div>
            ))}
          </div>
          <label className={styles.field}>
            <span>Cómo revertir (opcional)</span>
            <textarea value={revertText} onChange={(event) => setRevertText(event.target.value.slice(0, 2000))} placeholder="Comando para volver al estado anterior" rows={2} spellCheck={false} />
          </label>
        </section>

        <section className={styles.card}>
          <label className={styles.field}>
            <span>Fuente o crédito (opcional)</span>
            <input value={sourceUrl} onChange={(event) => setSourceUrl(event.target.value.slice(0, 255))} placeholder="https://..." inputMode="url" />
          </label>
          <p className={styles.note}>
            <Icon name="info" size={16} /> No publiques comandos que borren datos, desinstalen apps del sistema o desactiven la seguridad del teléfono.
          </p>
        </section>

        <div className={styles.footer}>
          <button type="button" className={styles.cancel} onClick={back} disabled={busy}>Cancelar</button>
          <button type="submit" className={styles.publish} disabled={busy || coverBusy}>
            <Icon name={busy ? "progress_activity" : "publish"} size={18} className={busy ? styles.spin : ""} />
            {busy ? "Publicando…" : "Publicar comando"}
          </button>
        </div>
      </form>

      <GriidBottomSheet
        open={coverDesignerOpen}
        onClose={() => setCoverDesignerOpen(false)}
        onBeforeClose={() => !coverDesignBusy}
        title="Diseñar portada"
        description="Elige un fondo, una tipografía y escribe el texto."
        footer={(
          <div className={styles.designerFooter}>
            <button type="button" className={styles.cancel} onClick={() => setCoverDesignerOpen(false)} disabled={coverDesignBusy}>Cancelar</button>
            <button type="button" className={styles.publish} onClick={() => void applyCoverDesign()} disabled={coverDesignBusy || !coverDesign.text.trim()}>
              <Icon name={coverDesignBusy ? "progress_activity" : "check"} size={18} className={coverDesignBusy ? styles.spin : ""} />
              {coverDesignBusy ? "Generando…" : "Usar portada"}
            </button>
          </div>
        )}
      >
        <div className={styles.designer}>
          <canvas ref={coverPreviewRef} width={COVER_WIDTH} height={COVER_HEIGHT} className={styles.coverCanvas} aria-label="Vista previa de la portada" />

          <label className={styles.field}>
            <span>Texto principal</span>
            <input value={coverDesign.text} onChange={(event) => setCoverDesign((current) => ({ ...current, text: event.target.value.slice(0, 80) }))} placeholder="Ej: Activa el modo velocidad" maxLength={80} />
          </label>
          <label className={styles.field}>
            <span>Texto secundario (opcional)</span>
            <input value={coverDesign.subtitle} onChange={(event) => setCoverDesign((current) => ({ ...current, subtitle: event.target.value.slice(0, 90) }))} placeholder="Ej: ADB · Android 12 o superior" maxLength={90} />
          </label>

          <div className={styles.designerSection}>
            <span className={styles.designerLabel}>Fondo</span>
            <div className={styles.paletteGrid}>
              {COVER_PALETTES.map((palette) => (
                <button
                  key={palette.id}
                  type="button"
                  className={`${styles.palette} ${coverDesign.palette === palette.id ? styles.paletteOn : ""}`.trim()}
                  style={{ background: `linear-gradient(135deg, ${palette.from}, ${palette.to})`, color: palette.ink }}
                  onClick={() => setCoverDesign((current) => ({ ...current, palette: palette.id }))}
                  aria-label={`Fondo ${palette.name}`}
                  aria-pressed={coverDesign.palette === palette.id}
                >
                  <span>{palette.name}</span>
                </button>
              ))}
            </div>
          </div>

          <div className={styles.designerSection}>
            <span className={styles.designerLabel}>Tipografía</span>
            <div className={styles.fontGrid}>
              {COVER_FONTS.map((font) => (
                <button
                  key={font.id}
                  type="button"
                  className={`${styles.fontChoice} ${coverDesign.font === font.id ? styles.fontChoiceOn : ""}`.trim()}
                  onClick={() => setCoverDesign((current) => ({ ...current, font: font.id }))}
                  aria-pressed={coverDesign.font === font.id}
                >
                  <strong style={{ fontFamily: font.family }}>{font.name}</strong>
                  <small style={{ fontFamily: font.family }}>{font.sample}</small>
                </button>
              ))}
            </div>
          </div>

          <div className={styles.designerSection}>
            <span className={styles.designerLabel}>Alineación</span>
            <div className={styles.alignGrid}>
              {(["left", "center"] as const).map((align) => (
                <button
                  key={align}
                  type="button"
                  className={`${styles.alignChoice} ${coverDesign.align === align ? styles.alignChoiceOn : ""}`.trim()}
                  onClick={() => setCoverDesign((current) => ({ ...current, align }))}
                  aria-pressed={coverDesign.align === align}
                >
                  <Icon name={align === "center" ? "format_align_center" : "format_align_left"} size={16} />
                  {align === "center" ? "Centrado" : "Izquierda"}
                </button>
              ))}
            </div>
          </div>
        </div>
      </GriidBottomSheet>
    </GriidAppShell>
  );
}
