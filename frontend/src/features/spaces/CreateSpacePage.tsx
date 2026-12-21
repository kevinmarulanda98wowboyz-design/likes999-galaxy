import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, asset, type Space } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { useBack } from "../../lib/useBack";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell } from "../../design-system";
import { SPACE_CATEGORIES, spacePath } from "./spaceShared";
import styles from "./CreateSpacePage.module.css";

type CreateForm = {
  name: string;
  tag: string;
  description: string;
  category: string;
  visibility: string;
  join_mode: string;
  region: string;
  min_kd: string;
  schedule: string;
  rules: string;
  member_limit: string;
  emblem: string;
  banner: string;
};

const GROUP_RULES = [
  "Respeto mutuo",
  "Cero spam o enlaces sospechosos",
  "Solo contenido de entretenimiento",
  "Ayuda entre principiantes",
  "Sin discusiones tóxicas"
];

const REGIONS = [
  { value: "LATAM Norte", label: "LATAM Norte", hint: "México, Colombia, Centro" },
  { value: "LATAM Sur", label: "LATAM Sur", hint: "Argentina, Chile, Perú" },
  { value: "Brasil", label: "Brasil (BR)", hint: "São Paulo" },
  { value: "EE. UU.", label: "EE. UU.", hint: "NA Server" }
];

const DEFAULT_ASSETS: Record<Space["kind"], { banner: string; emblem: string }> = {
  group: {
    banner: asset("spaces/group-banner.jpg"),
    emblem: asset("spaces/group-emblem.jpg")
  },
  clan: {
    banner: asset("spaces/clan-banner.jpg"),
    emblem: asset("spaces/clan-emblem.jpg")
  }
};

const CATEGORY_ICONS: Record<string, string> = {
  comunidad: "forum",
  competitivo: "military_tech",
  configuraciones: "tune",
  esports: "emoji_events",
  noticias: "campaign"
};

function categoryLabel(value: string) {
  return SPACE_CATEGORIES.find((item) => item.value === value)?.label ?? "Comunidad";
}

function visibilityLabel(value: string) {
  return value === "private" ? "Privado" : "Público";
}

function joinLabel(value: string) {
  if (value === "invite") return "Solo invitación";
  if (value === "request") return "Solicitud";
  return "Acceso libre";
}

export function CreateSpacePage({ kind }: { kind: Space["kind"] }) {
  const navigate = useNavigate();
  const { push } = useToast();
  const [saving, setSaving] = useState(false);
  const [uploading, setUploading] = useState<"emblem" | "banner" | "">("");
  const [selectedRules, setSelectedRules] = useState<string[]>(GROUP_RULES.slice(0, 3));
  const [extraRules, setExtraRules] = useState<string[]>([]);
  const [customRule, setCustomRule] = useState("");
  const [form, setForm] = useState<CreateForm>({
    name: "",
    tag: "",
    description: "",
    category: kind === "clan" ? "competitivo" : "comunidad",
    visibility: "public",
    join_mode: kind === "clan" ? "request" : "open",
    region: "",
    min_kd: "",
    schedule: "",
    rules: "",
    member_limit: kind === "clan" ? "80" : "150",
    emblem: "",
    banner: ""
  });

  const isClan = kind === "clan";
  const title = isClan ? "Crear clan" : "Crear grupo";
  const backPath = isClan ? "/clanes" : "/grupos";
  const back = useBack(backPath);
  const defaultAssets = DEFAULT_ASSETS[kind];
  const nameMax = isClan ? 24 : 45;
  const descriptionMax = isClan ? 600 : 240;
  const banner = form.banner || defaultAssets.banner;
  const emblem = form.emblem || defaultAssets.emblem;
  const allGroupRules = [...selectedRules, ...extraRules];

  const update = <K extends keyof CreateForm>(key: K, value: CreateForm[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
  };

  const chooseVisibility = (visibility: string) => {
    update("visibility", visibility);
    if (visibility === "private" && form.join_mode === "open") update("join_mode", "request");
  };

  const chooseJoinMode = (joinMode: string) => {
    update("join_mode", joinMode);
    if (joinMode === "invite") update("visibility", "private");
  };

  const toggleRule = (rule: string) => {
    setSelectedRules((current) => current.includes(rule) ? current.filter((item) => item !== rule) : [...current, rule]);
  };

  const addCustomRule = () => {
    const value = customRule.trim();
    if (!value || allGroupRules.includes(value)) return;
    setExtraRules((current) => [...current, value]);
    setCustomRule("");
  };

  const chooseImage = async (event: React.ChangeEvent<HTMLInputElement>, target: "emblem" | "banner") => {
    const file = event.target.files?.[0];
    event.target.value = "";
    if (!file) return;
    if (!/^image\/(jpeg|png|webp)$/.test(file.type)) {
      push("Usa una imagen JPG, PNG o WebP.", "error");
      return;
    }
    if (file.size > 5 * 1024 * 1024) {
      push("La imagen supera el límite de 5 MB.", "error");
      return;
    }
    setUploading(target);
    try {
      const uploaded = await api.uploadImage(file);
      update(target, uploaded.url);
      push(target === "banner" ? "Portada lista." : "Emblema listo.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo subir la imagen.", "error");
    } finally {
      setUploading("");
    }
  };

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (saving || uploading) return;
    if (form.name.trim().length < 3) {
      push("El nombre debe tener al menos 3 caracteres.", "error");
      return;
    }
    if (isClan && !form.tag.trim()) {
      push("El clan necesita un TAG oficial.", "error");
      return;
    }
    setSaving(true);
    try {
      const result = await api.createSpace({
        kind,
        name: form.name.trim(),
        tag: form.tag.trim(),
        description: form.description.trim(),
        category: form.category,
        visibility: form.visibility,
        join_mode: form.join_mode,
        region: form.region.trim(),
        min_kd: Number(form.min_kd || 0),
        schedule: form.schedule.trim(),
        rules: (isClan ? form.rules : allGroupRules.join("\n")).trim(),
        member_limit: Number(form.member_limit || (isClan ? 80 : 150)),
        emblem: form.emblem,
        banner: form.banner
      });
      push(isClan ? "Clan creado." : "Grupo creado.", "success");
      navigate(spacePath(result.space));
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo crear el espacio.", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <GriidAppShell active="comunidad" headerVariant="stack" title={title} onBack={back}>
      <div className={styles.page} data-testid="create-space-page">
        <div className={styles.contextBar}>
          <span>{isClan ? "Registro de clan oficial" : "Centro de creación GRIID"}</span>
          <span className={styles.contextStatus}>
            <span className={styles.statusDot} aria-hidden="true" />
            GRIID 2.0
          </span>
        </div>

        <section className={styles.hero} aria-label={isClan ? "Identidad del clan" : "Identidad del grupo"}>
          <div className={styles.cover}>
            <img src={banner} alt="" />
            <span className={styles.coverShade} aria-hidden="true" />
            <div className={styles.coverActions}>
              <label className={styles.coverAction}>
                <Icon name="add_a_photo" size={17} />
                {uploading === "banner" ? "Subiendo..." : form.banner ? "Cambiar portada" : "Agregar portada"}
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => void chooseImage(event, "banner")} />
              </label>
              {form.banner ? (
                <button type="button" className={styles.coverAction} onClick={() => update("banner", "")}>
                  <Icon name="undo" size={16} /> Usar portada GRIID
                </button>
              ) : null}
            </div>
          </div>

          <div className={styles.identityRow}>
            <div className={styles.emblemWrap}>
              <img src={emblem} alt="" />
              <label className={styles.emblemAction} aria-label="Cambiar emblema">
                <Icon name="photo_camera" size={15} />
                <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => void chooseImage(event, "emblem")} />
              </label>
            </div>
            <div className={styles.identityCopy}>
              <span className={styles.eyebrow}>{isClan ? "Escuadra oficial" : "Espacio social"}</span>
              <strong>{form.name.trim() || (isClan ? "Identidad del clan" : "Identidad del grupo")}</strong>
              <small>
                {form.tag ? `[${form.tag}] · ` : ""}
                1 miembro (Tú){form.region ? ` · ${form.region}` : ""}
              </small>
            </div>
            <span className={styles.liveBadge}>
              <span className={styles.statusDot} aria-hidden="true" />
              En vivo
            </span>
          </div>
        </section>

        <form id="create-space-form" className={styles.form} onSubmit={submit}>
          <section className={styles.section}>
            <SectionHead
              step="01"
              title={isClan ? "Identidad táctica" : "Identidad del grupo"}
              description={isClan ? "Define el nombre, el TAG y la personalidad competitiva de tu escuadra." : "Un nombre claro y una descripción cálida ayudan a que la comunidad encuentre tu espacio."}
            />
            <div className={styles.fieldGrid}>
              <label className={styles.fieldWide}>
                <span className={styles.fieldLabel}>
                  <span><Icon name="bubble_chart" size={17} /> {isClan ? "Nombre del clan" : "Nombre del grupo"}</span>
                  <small>{form.name.length}/{nameMax}</small>
                </span>
                <input
                  className={styles.input}
                  value={form.name}
                  onChange={(event) => update("name", event.target.value)}
                  placeholder={isClan ? "Ej. Los Reyes de Pochinok" : "Ej. Configuraciones & Sensibilidad FF"}
                  maxLength={nameMax}
                  required
                />
              </label>
              <label>
                <span className={styles.fieldLabel}>
                  <span><Icon name="tag" size={17} /> {isClan ? "TAG oficial" : "TAG opcional"}</span>
                  <small>{isClan ? "Obligatorio" : "Entre corchetes"}</small>
                </span>
                <input
                  className={`${styles.input} ${styles.tagInput}`}
                  value={form.tag}
                  onChange={(event) => update("tag", event.target.value.replace(/[^A-Za-z0-9]/g, "").toUpperCase())}
                  placeholder={isClan ? "LRP" : "GRP"}
                  maxLength={8}
                  required={isClan}
                />
              </label>
            </div>

            <div className={styles.fieldBlock}>
              <span className={styles.fieldLabel}>
                <span><Icon name={isClan ? "swords" : "interests"} size={17} /> {isClan ? "Especialidad competitiva" : "Categoría temática"}</span>
                <small>{categoryLabel(form.category)}</small>
              </span>
              <div className={styles.chipRail} role="group" aria-label={isClan ? "Especialidad competitiva" : "Categoría temática"}>
                {SPACE_CATEGORIES.map((item) => (
                  <button
                    key={item.value}
                    type="button"
                    className={`${styles.chip} ${form.category === item.value ? styles.chipActive : ""}`.trim()}
                    aria-pressed={form.category === item.value}
                    onClick={() => update("category", item.value)}
                  >
                    <Icon name={CATEGORY_ICONS[item.value] || "forum"} size={15} filled={form.category === item.value} />
                    {item.label}
                  </button>
                ))}
              </div>
            </div>

            <label className={styles.fieldWide}>
              <span className={styles.fieldLabel}>
                <span><Icon name="notes" size={17} /> Descripción</span>
                <small>{form.description.length}/{descriptionMax}</small>
              </span>
              <textarea
                className={styles.textarea}
                value={form.description}
                onChange={(event) => update("description", event.target.value)}
                placeholder={isClan ? "Cuenta la historia, el estilo de juego y lo que hace único a tu clan..." : "¿De qué trata este rincón? Cuenta la vibra, los temas y qué hace único a tu grupo..."}
                maxLength={descriptionMax}
                rows={3}
              />
            </label>
          </section>

          {isClan ? (
            <>
              <section className={styles.section}>
                <SectionHead
                  step="02"
                  title="Región y despliegue"
                  description="Elige dónde opera tu escuadra y el nivel competitivo que buscas."
                />
                <div className={styles.fieldBlock}>
                  <span className={styles.fieldLabel}><span><Icon name="public" size={17} /> Región servidor</span><small>{form.region || "Global"}</small></span>
                  <div className={styles.regionGrid} role="group" aria-label="Región del clan">
                    {REGIONS.map((region) => (
                      <button
                        key={region.value}
                        type="button"
                        className={`${styles.regionCard} ${form.region === region.value ? styles.regionActive : ""}`.trim()}
                        aria-pressed={form.region === region.value}
                        onClick={() => update("region", region.value)}
                      >
                        <strong>{region.label}</strong>
                        <small>{region.hint}</small>
                        {form.region === region.value ? <Icon name="check_circle" size={16} filled /> : null}
                      </button>
                    ))}
                  </div>
                </div>
                <div className={styles.fieldBlock}>
                  <span className={styles.fieldLabel}><span><Icon name="military_tech" size={17} /> K/D mínimo requerido</span><small>{form.min_kd ? `${Number(form.min_kd).toFixed(2)}+` : "Sin filtro"}</small></span>
                  <div className={styles.chipRail} role="group" aria-label="K/D mínimo">
                    {["", "2.0", "3.0", "4.5"].map((value) => (
                      <button
                        key={value || "none"}
                        type="button"
                        className={`${styles.chip} ${form.min_kd === value ? styles.chipActive : ""}`.trim()}
                        aria-pressed={form.min_kd === value}
                        onClick={() => update("min_kd", value)}
                      >
                        {value ? `${value}+` : "Sin filtro"}
                      </button>
                    ))}
                  </div>
                </div>
              </section>

              <section className={styles.section}>
                <SectionHead
                  step="03"
                  title="Reclutamiento y disciplina"
                  description="Define el ingreso, la capacidad y las reglas que sostienen la operación del clan."
                />
                <div className={styles.fieldGrid}>
                  <label>
                    <span className={styles.fieldLabel}><span><Icon name="group_add" size={17} /> Capacidad</span><small>2 a 500</small></span>
                    <input
                      className={styles.input}
                      type="number"
                      min="2"
                      max="500"
                      value={form.member_limit}
                      onChange={(event) => update("member_limit", event.target.value)}
                    />
                  </label>
                  <label>
                    <span className={styles.fieldLabel}><span><Icon name="speaker_notes" size={17} /> Horario de scrims</span></span>
                    <input
                      className={styles.input}
                      value={form.schedule}
                      onChange={(event) => update("schedule", event.target.value)}
                      placeholder="Ej. 20:00 - 23:00 UTC-5"
                      maxLength={120}
                    />
                  </label>
                </div>
                <JoinMode value={form.join_mode} onChange={chooseJoinMode} isClan />
                <Privacy value={form.visibility} onChange={chooseVisibility} />
                <label className={styles.fieldWide}>
                  <span className={styles.fieldLabel}><span><Icon name="gavel" size={17} /> Reglas internas</span><small>{form.rules.length}/2000</small></span>
                  <textarea
                    className={styles.textarea}
                    value={form.rules}
                    onChange={(event) => update("rules", event.target.value)}
                    placeholder="Puntualidad en salas, cero toxicidad en el chat general y respeto entre miembros..."
                    maxLength={2000}
                    rows={4}
                  />
                </label>
              </section>
            </>
          ) : (
            <>
              <section className={styles.section}>
                <SectionHead
                  step="02"
                  title="Convivencia y acceso"
                  description="Marca las bases del grupo y decide cómo pueden entrar nuevos miembros."
                />
                <div className={styles.fieldBlock}>
                  <span className={styles.fieldLabel}><span><Icon name="verified_user" size={17} /> Reglas de convivencia</span><small>{selectedRules.length + extraRules.length} activas</small></span>
                  <div className={styles.ruleGrid}>
                    {GROUP_RULES.map((rule) => {
                      const active = selectedRules.includes(rule);
                      return (
                        <button key={rule} type="button" className={`${styles.ruleChip} ${active ? styles.ruleActive : ""}`.trim()} aria-pressed={active} onClick={() => toggleRule(rule)}>
                          <Icon name={active ? "check" : "add"} size={15} />
                          {rule}
                        </button>
                      );
                    })}
                    {extraRules.map((rule) => (
                      <button key={rule} type="button" className={`${styles.ruleChip} ${styles.ruleActive}`} aria-pressed="true" onClick={() => setExtraRules((current) => current.filter((item) => item !== rule))}>
                        <Icon name="check" size={15} /> {rule}
                      </button>
                    ))}
                  </div>
                  <div className={styles.ruleAdd}>
                    <input
                      className={styles.input}
                      value={customRule}
                      onChange={(event) => setCustomRule(event.target.value)}
                      onKeyDown={(event) => {
                        if (event.key === "Enter") {
                          event.preventDefault();
                          addCustomRule();
                        }
                      }}
                      placeholder="Agregar otra regla personalizada..."
                      maxLength={80}
                    />
                    <button type="button" className={styles.addRule} onClick={addCustomRule} aria-label="Agregar regla">
                      <Icon name="add_circle" size={21} />
                    </button>
                  </div>
                </div>
                <JoinMode value={form.join_mode} onChange={chooseJoinMode} />
                <Privacy value={form.visibility} onChange={chooseVisibility} />
                <div className={styles.fieldGrid}>
                  <label>
                    <span className={styles.fieldLabel}><span><Icon name="group" size={17} /> Capacidad</span><small>2 a 500</small></span>
                    <input className={styles.input} type="number" min="2" max="500" value={form.member_limit} onChange={(event) => update("member_limit", event.target.value)} />
                  </label>
                  <label>
                    <span className={styles.fieldLabel}><span><Icon name="public" size={17} /> Región</span></span>
                    <input className={styles.input} value={form.region} onChange={(event) => update("region", event.target.value)} placeholder="LATAM, BR, NA..." maxLength={32} />
                  </label>
                </div>
                <div className={styles.fieldGrid}>
                  <label>
                    <span className={styles.fieldLabel}><span><Icon name="military_tech" size={17} /> K/D mínimo</span><small>Opcional</small></span>
                    <input className={styles.input} type="number" min="0" step="0.1" value={form.min_kd} onChange={(event) => update("min_kd", event.target.value)} placeholder="0" />
                  </label>
                  <label>
                    <span className={styles.fieldLabel}><span><Icon name="schedule" size={17} /> Horario / actividad</span></span>
                    <input className={styles.input} value={form.schedule} onChange={(event) => update("schedule", event.target.value)} placeholder="Ej. Scrims 20:00 GMT-5" maxLength={120} />
                  </label>
                </div>
              </section>
            </>
          )}

          <section className={styles.section}>
            <SectionHead
              step={isClan ? "04" : "03"}
              title="Vista previa de descubrimiento"
              description="Así verán tu espacio en el directorio de GRIID."
            />
            <div className={styles.previewRow}>
              <img className={styles.previewEmblem} src={emblem} alt="" />
              <div className={styles.previewCopy}>
                <strong>{form.name.trim() || (isClan ? "Tu nuevo clan" : "Tu nuevo grupo")}</strong>
                <span>{form.tag ? `[${form.tag}] · ` : ""}{categoryLabel(form.category)} · {visibilityLabel(form.visibility)}</span>
                <small>{form.description.trim() || "Una comunidad lista para recibir a su primera escuadra."}</small>
              </div>
              <span className={styles.previewAction}>Unirse</span>
            </div>
            <div className={styles.previewMeta}>
              <span><Icon name="group" size={15} /> 1 miembro (Tú)</span>
              <span><Icon name="public" size={15} /> {form.region || "Global"}</span>
              <span><Icon name="verified" size={15} /> {joinLabel(form.join_mode)}</span>
            </div>
          </section>

          <section className={styles.submitSection}>
            <button type="submit" className={styles.submitButton} disabled={saving || Boolean(uploading)}>
              <Icon name={isClan ? "flag" : "diversity_1"} size={21} filled />
              {saving ? "Creando..." : isClan ? "Fundar clan oficial" : "Crear grupo social"}
            </button>
            <Link to={backPath} className={styles.cancelLink}>Cancelar y volver al directorio</Link>
            <p className={styles.submitHint}>
              {isClan ? "Al fundar el clan aceptas las reglas de la comunidad GRIID y el uso responsable del TAG." : "Al crear el grupo aceptas fomentar un ambiente amigable y libre de toxicidad."}
            </p>
          </section>
        </form>
      </div>
    </GriidAppShell>
  );
}

function SectionHead({ step, title, description }: { step: string; title: string; description: string }) {
  return (
    <header className={styles.sectionHead}>
      <span className={styles.step}>{step}</span>
      <div>
        <h2>{title}</h2>
        <p>{description}</p>
      </div>
    </header>
  );
}

function Privacy({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  return (
    <div className={styles.fieldBlock}>
      <span className={styles.fieldLabel}><span><Icon name="lock_open" size={17} /> Privacidad</span><small>{visibilityLabel(value)}</small></span>
      <div className={styles.optionGrid}>
        <button type="button" className={`${styles.optionCard} ${value === "public" ? styles.optionActive : ""}`.trim()} aria-pressed={value === "public"} onClick={() => onChange("public")}>
          <span className={styles.optionIcon}><Icon name="public" size={20} /></span>
          <span><strong>Público</strong><small>Cualquier jugador puede ver y unirse al espacio.</small></span>
          <span className={styles.optionCheck}>{value === "public" ? <Icon name="check" size={12} filled /> : null}</span>
        </button>
        <button type="button" className={`${styles.optionCard} ${value === "private" ? styles.optionActive : ""}`.trim()} aria-pressed={value === "private"} onClick={() => onChange("private")}>
          <span className={styles.optionIcon}><Icon name="lock" size={20} /></span>
          <span><strong>Privado</strong><small>Solo los miembros aceptados ven las conversaciones.</small></span>
          <span className={styles.optionCheck}>{value === "private" ? <Icon name="check" size={12} filled /> : null}</span>
        </button>
      </div>
    </div>
  );
}

function JoinMode({ value, onChange, isClan = false }: { value: string; onChange: (value: string) => void; isClan?: boolean }) {
  const options = isClan
    ? [
        { value: "open", icon: "bolt", title: "Prueba abierta", body: "Entrada inmediata sin revisión." },
        { value: "request", icon: "quiz", title: "Aprobación de capitán", body: "Revisión manual del perfil y la solicitud." },
        { value: "invite", icon: "link", title: "Solo invitación privada", body: "No visible en el explorador; entra por enlace." }
      ]
    : [
        { value: "open", icon: "bolt", title: "Acceso libre", body: "Entrada inmediata sin filtros." },
        { value: "request", icon: "quiz", title: "Solicitud con preguntas", body: "Responden preguntas breves para ser admitidos." },
        { value: "invite", icon: "link", title: "Solo por enlace directo", body: "No visible en el explorador; solo por invitación." }
      ];
  return (
    <div className={styles.fieldBlock}>
      <span className={styles.fieldLabel}><span><Icon name="how_to_reg" size={17} /> Modo de ingreso</span><small>{joinLabel(value)}</small></span>
      <div className={styles.modeList} role="radiogroup" aria-label="Modo de ingreso">
        {options.map((option) => (
          <label key={option.value} className={`${styles.modeRow} ${value === option.value ? styles.modeActive : ""}`.trim()}>
            <span className={styles.modeIcon}><Icon name={option.icon} size={20} /></span>
            <span className={styles.modeCopy}><strong>{option.title}</strong><small>{option.body}</small></span>
            <input type="radio" name="join_mode" value={option.value} checked={value === option.value} onChange={() => onChange(option.value)} />
          </label>
        ))}
      </div>
    </div>
  );
}
