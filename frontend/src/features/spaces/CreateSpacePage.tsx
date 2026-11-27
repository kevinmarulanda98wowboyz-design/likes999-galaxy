import { useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type Space } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidButton, GriidInput, GriidSelect } from "../../design-system";
import { SPACE_CATEGORIES, spacePath } from "./spaceShared";
import styles from "./Spaces.module.css";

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
};

export function CreateSpacePage({ kind }: { kind: Space["kind"] }) {
  const navigate = useNavigate();
  const { push } = useToast();
  const [saving, setSaving] = useState(false);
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
    member_limit: kind === "clan" ? "80" : "150"
  });

  const update = (key: keyof CreateForm, value: string) => {
    setForm((current) => ({ ...current, [key]: value }));
  };

  const submit = async () => {
    if (saving) return;
    if (form.name.trim().length < 3) {
      push("El nombre debe tener al menos 3 caracteres.", "error");
      return;
    }
    if (kind === "clan" && !form.tag.trim()) {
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
        rules: form.rules.trim(),
        member_limit: Number(form.member_limit || (kind === "clan" ? 80 : 150))
      });
      push(kind === "clan" ? "Clan creado." : "Grupo creado.", "success");
      navigate(spacePath(result.space));
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo crear el espacio.", "error");
    } finally {
      setSaving(false);
    }
  };

  const backPath = kind === "clan" ? "/clanes" : "/grupos";
  const title = kind === "clan" ? "Crear clan" : "Crear grupo";

  return (
    <GriidAppShell active="comunidad" headerVariant="hub">
      <div className={styles.page} data-testid="create-space-page">
        <div className={styles.topbar}>
          <Link to={backPath} className={styles.back} aria-label="Volver al directorio">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.topbarTitle}>
            <strong>{title}</strong>
            <small>{kind === "clan" ? "Escuadra competitiva con TAG oficial" : "Comunidad social de GRIID"}</small>
          </div>
        </div>

        <div className={styles.pageHead}>
          <div className={styles.pageHeadCopy}>
            <span className={styles.eyebrow}>Registro oficial</span>
            <h1 className={styles.title}>{title}</h1>
            <p className={styles.subtitle}>Los datos se guardan directamente en la API de GRIID. Sin cifras ni campos simulados.</p>
          </div>
        </div>

        <div className={styles.form}>
          <div className={styles.formSection}>
            <h2>Identidad</h2>
            <GriidInput
              label={kind === "clan" ? "Nombre del clan" : "Nombre del grupo"}
              value={form.name}
              onChange={(event) => update("name", event.target.value)}
              placeholder={kind === "clan" ? "Ej. Los Reyes de Pochinok" : "Ej. Configuraciones & Sensibilidad FF"}
              maxLength={80}
            />
            <div className={styles.fieldRow}>
              <GriidInput
                label={kind === "clan" ? "TAG oficial" : "TAG (opcional)"}
                value={form.tag}
                onChange={(event) => update("tag", event.target.value.toUpperCase())}
                placeholder={kind === "clan" ? "LRP" : "GRP"}
                maxLength={8}
                hint={kind === "clan" ? "Letras y números, máximo 8. Debe ser único." : "Se muestra entre corchetes."}
              />
              <GriidSelect
                label="Categoría"
                value={form.category}
                onChange={(event) => update("category", event.target.value)}
                options={SPACE_CATEGORIES}
              />
            </div>
            <label className={styles.fieldLabel}>
              <strong>Descripción</strong>
              <textarea
                className={styles.textarea}
                value={form.description}
                onChange={(event) => update("description", event.target.value)}
                placeholder="¿De qué trata este espacio? ¿Qué actividades comparte?"
                maxLength={600}
              />
            </label>
          </div>

          <div className={styles.formSection}>
            <h2>Acceso y operación</h2>
            <div className={styles.fieldRow}>
              <GriidSelect
                label="Visibilidad"
                value={form.visibility}
                onChange={(event) => update("visibility", event.target.value)}
                options={[{ value: "public", label: "Público" }, { value: "private", label: "Privado" }]}
              />
              <GriidSelect
                label="Forma de ingreso"
                value={form.join_mode}
                onChange={(event) => update("join_mode", event.target.value)}
                options={[{ value: "open", label: "Abierto" }, { value: "request", label: "Solicitud" }, { value: "invite", label: "Solo invitación" }]}
              />
            </div>
            <div className={styles.fieldRow}>
              <GriidInput label="Región" value={form.region} onChange={(event) => update("region", event.target.value)} placeholder="LATAM, BR, NA..." maxLength={32} />
              <GriidInput label="K/D mínimo" type="number" min="0" step="0.1" value={form.min_kd} onChange={(event) => update("min_kd", event.target.value)} placeholder="0" />
            </div>
            <div className={styles.fieldRow}>
              <GriidInput label="Horario / actividad" value={form.schedule} onChange={(event) => update("schedule", event.target.value)} placeholder="Ej. Scrims 20:00 GMT-5" maxLength={120} />
              <GriidInput label="Límite de miembros" type="number" min="2" max="500" value={form.member_limit} onChange={(event) => update("member_limit", event.target.value)} />
            </div>
            <label className={styles.fieldLabel}>
              <strong>Reglas de convivencia</strong>
              <textarea
                className={styles.textarea}
                value={form.rules}
                onChange={(event) => update("rules", event.target.value)}
                placeholder="Respeto mutuo, cero spam, contenido de entretenimiento..."
                maxLength={2000}
              />
            </label>
          </div>

          <div className={styles.formActions}>
            <GriidButton loading={saving} onClick={() => void submit()} icon={<Icon name="add" size={18} />}>{title}</GriidButton>
            <Link to={backPath} className={styles.panelHint}>Cancelar y volver al directorio</Link>
          </div>
        </div>
      </div>
    </GriidAppShell>
  );
}
