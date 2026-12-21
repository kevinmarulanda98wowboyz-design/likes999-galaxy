import { useEffect, useRef, useState, type DragEvent } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, type CommunityToolCategory } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useBack } from "../../lib/useBack";
import { useToast } from "../../lib/toast";
import { ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidButton, GriidInput, GriidSkeleton } from "../../design-system";
import {
  TOOL_CATEGORY_OPTIONS,
  extensionLabel,
  formatBytes
} from "./communityToolsShared";
import styles from "./CommunityTools.module.css";

const ACCEPT = ".apk,.zip,.rar,.7z,.cfg,.ini,.txt,.json,.csv,.xml,.sens,.lua,.bin,.dat,.pak,.obb,.md";

type FormState = {
  name: string;
  category: CommunityToolCategory;
  version: string;
  tags: string;
  description: string;
};

const EMPTY_FORM: FormState = {
  name: "",
  category: "otros",
  version: "",
  tags: "",
  description: ""
};

function formError(error: unknown): string {
  return error instanceof Error ? error.message : "No se pudo guardar la herramienta.";
}

export function CommunityToolFormPage({ mode }: { mode: "create" | "edit" }) {
  const { id } = useParams();
  const toolId = Number(id);
  const navigate = useNavigate();
  const back = useBack("/comunidad/herramientas");
  const queryClient = useQueryClient();
  const { user } = useSession();
  const { push } = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [form, setForm] = useState<FormState>(EMPTY_FORM);
  const [file, setFile] = useState<File | null>(null);
  const [dragging, setDragging] = useState(false);
  const [error, setError] = useState("");

  const detail = useQuery({
    queryKey: ["community-tool", toolId],
    queryFn: () => api.communityTool(toolId),
    enabled: mode === "edit" && Number.isFinite(toolId) && toolId > 0
  });
  const storageQuery = useQuery({
    queryKey: ["community-tools", "storage"],
    queryFn: () => api.communityTools({ mine: true, limit: 1 }),
    enabled: mode === "create" && Boolean(user)
  });
  const tool = detail.data?.tool;
  const storage = storageQuery.data?.storage;

  useEffect(() => {
    if (mode !== "edit" || !tool) return;
    setForm({
      name: tool.name,
      category: tool.category,
      version: tool.version,
      tags: tool.tags.join(", "),
      description: tool.description
    });
  }, [mode, tool]);

  const create = useMutation({
    mutationFn: (payload: FormData) => api.createCommunityTool(payload),
    onSuccess: (data) => {
      void queryClient.invalidateQueries({ queryKey: ["community-tools"] });
      push("Herramienta publicada.", "success");
      navigate(`/comunidad/herramientas/${data.tool.id}`, { replace: true });
    },
    onError: (mutationError) => setError(formError(mutationError))
  });

  const update = useMutation({
    mutationFn: () => api.updateCommunityTool(toolId, {
      name: form.name,
      description: form.description,
      category: form.category,
      version: form.version,
      tags: form.tags
    }),
    onSuccess: (data) => {
      queryClient.setQueryData(["community-tool", toolId], (current: { storage?: unknown } | undefined) => ({
        ...(current || {}),
        tool: data.tool
      }));
      void queryClient.invalidateQueries({ queryKey: ["community-tools"] });
      push("Ficha actualizada.", "success");
      navigate(`/comunidad/herramientas/${toolId}`, { replace: true });
    },
    onError: (mutationError) => setError(formError(mutationError))
  });

  const set = <K extends keyof FormState>(key: K, value: FormState[K]) => {
    setForm((current) => ({ ...current, [key]: value }));
  };

  const chooseFile = (selected: File | null) => {
    setError("");
    if (!selected) {
      setFile(null);
      return;
    }
    const max = storage?.max_file_bytes;
    if (max && selected.size > max) {
      setError(`El archivo supera el límite de ${formatBytes(max)}.`);
      return;
    }
    setFile(selected);
  };

  const onDrop = (event: DragEvent<HTMLDivElement>) => {
    event.preventDefault();
    setDragging(false);
    chooseFile(event.dataTransfer.files?.[0] ?? null);
  };

  const submit = () => {
    setError("");
    if (!form.name.trim()) {
      setError("Ponle un nombre a la herramienta.");
      return;
    }
    if (mode === "create" && !file) {
      setError("Selecciona el archivo que quieres compartir.");
      return;
    }
    if (mode === "create" && file) {
      const payload = new FormData();
      payload.append("name", form.name);
      payload.append("description", form.description);
      payload.append("category", form.category);
      payload.append("version", form.version);
      payload.append("tags", form.tags);
      payload.append("file", file);
      create.mutate(payload);
      return;
    }
    update.mutate();
  };

  if (mode === "edit" && detail.isLoading) {
    return (
      <GriidAppShell headerVariant="stack" title="Editar herramienta" onBack={back}>
        <div className={styles.formPage}>
          <GriidSkeleton height={260} />
          <GriidSkeleton height={220} />
        </div>
      </GriidAppShell>
    );
  }

  if (mode === "edit" && (detail.isError || !tool)) {
    return (
      <GriidAppShell headerVariant="stack" title="Editar herramienta" onBack={back}>
        <div className={styles.formPage}>
          <ErrorState message={detail.isError ? formError(detail.error) : "Esa herramienta no existe."} onRetry={() => void detail.refetch()} />
          <Link className={styles.backLink} to="/comunidad/herramientas"><Icon name="arrow_back" size={16} /> Volver a herramientas</Link>
        </div>
      </GriidAppShell>
    );
  }

  if (mode === "edit" && tool && !tool.is_owner && !user?.is_moderator) {
    return (
      <GriidAppShell headerVariant="stack" title="Editar herramienta" onBack={back}>
        <div className={styles.formPage}>
          <ErrorState message="Solo el autor o un moderador puede editar esta ficha." />
          <Link className={styles.backLink} to={`/comunidad/herramientas/${tool.id}`}><Icon name="arrow_back" size={16} /> Volver a la herramienta</Link>
        </div>
      </GriidAppShell>
    );
  }

  const busy = create.isPending || update.isPending;
  const title = mode === "create" ? "Subir herramienta" : "Editar herramienta";

  return (
    <GriidAppShell headerVariant="stack" title={title} onBack={back}>
      <div className={styles.formPage}>
        <Link className={styles.backLink} to="/comunidad/herramientas"><Icon name="arrow_back" size={16} /> Herramientas de la comunidad</Link>
        <form className={styles.formCard} onSubmit={(event) => { event.preventDefault(); submit(); }}>
          <span className={styles.eyebrow}>{mode === "create" ? "Comparte con la comunidad" : "Actualiza la ficha"}</span>
          <h1>{title}</h1>
          <p>
            {mode === "create"
              ? "Sube una app, un pack de comandos, tu sensibilidad o cualquier herramienta que pueda servir a otros jugadores. Revisaremos formato, firma y estructura antes de publicarla."
              : "Puedes cambiar el nombre, la descripción, la categoría, la versión y las etiquetas. El archivo se mantiene intacto para conservar su huella SHA-256."}
          </p>

          {mode === "create" ? (
            <div className={styles.field}>
              <span className={styles.fieldLabel}>Archivo</span>
              <div
                className={styles.dropZone}
                role="button"
                tabIndex={0}
                onClick={() => fileRef.current?.click()}
                onKeyDown={(event) => { if (event.key === "Enter" || event.key === " ") { event.preventDefault(); fileRef.current?.click(); } }}
                onDragOver={(event) => { event.preventDefault(); setDragging(true); }}
                onDragLeave={() => setDragging(false)}
                onDrop={onDrop}
                style={dragging ? { borderStyle: "solid", borderColor: "var(--griid-primary)" } : undefined}
              >
                <Icon name={file ? "task_alt" : "upload_file"} size={30} />
                <strong>{file ? file.name : "Arrastra el archivo o toca para elegirlo"}</strong>
                <span>
                  APK, ZIP, RAR, 7Z, CFG, TXT, JSON, CSV, XML, SENS, LUA, BIN, DAT, PAK, OBB o MD.
                  {storage ? ` Máximo ${formatBytes(storage.max_file_bytes)} por archivo.` : ""}
                </span>
              </div>
              <input
                ref={fileRef}
                type="file"
                accept={ACCEPT}
                className={styles.fileInput}
                hidden
                onChange={(event) => chooseFile(event.target.files?.[0] ?? null)}
              />
              {file ? (
                <div className={styles.selectedFile}>
                  <Icon name="description" size={16} />
                  <strong>{file.name}</strong>
                  <span>· {formatBytes(file.size)}</span>
                  <button type="button" className={styles.backLink} onClick={() => chooseFile(null)}>Quitar</button>
                </div>
              ) : null}
            </div>
          ) : tool ? (
            <div className={styles.selectedFile}>
              <Icon name="inventory_2" size={16} />
              <strong>{tool.file_name}</strong>
              <span>· {extensionLabel(tool)} · {formatBytes(tool.size_bytes)}</span>
            </div>
          ) : null}

          <div className={styles.formRow}>
            <GriidInput
              label="Nombre"
              value={form.name}
              onChange={(event) => set("name", event.target.value)}
              placeholder="Ejemplo: Sensi táctil para Free Fire"
              maxLength={120}
              required
            />
            <label className={styles.field}>
              <span className={styles.fieldLabel}>Categoría</span>
              <select className={styles.selectField} value={form.category} onChange={(event) => set("category", event.target.value as CommunityToolCategory)}>
                {TOOL_CATEGORY_OPTIONS.map((item) => <option key={item.key} value={item.key}>{item.label}</option>)}
              </select>
            </label>
          </div>

          <div className={styles.formRow}>
            <GriidInput
              label="Versión"
              value={form.version}
              onChange={(event) => set("version", event.target.value)}
              placeholder="Ejemplo: 2.1"
              maxLength={32}
            />
            <GriidInput
              label="Etiquetas"
              value={form.tags}
              onChange={(event) => set("tags", event.target.value)}
              placeholder="sensi, ff, tactil"
              hint="Separa con comas. Máximo 6 etiquetas."
            />
          </div>

          <label className={styles.field}>
            <span className={styles.fieldLabel}>Descripción</span>
            <textarea
              className={styles.textarea}
              value={form.description}
              onChange={(event) => set("description", event.target.value)}
              maxLength={2000}
              placeholder="Cuenta qué hace, para qué dispositivo sirve y cualquier detalle que deba saber quien la descargue."
            />
            <span className={styles.fieldHint}>{form.description.length}/2000 caracteres</span>
          </label>

          {storage && mode === "create" ? (
            <div className={styles.storageCard}>
              <div className={styles.storageHead}>
                <strong>Tu espacio</strong>
                <span>{formatBytes(storage.user_used_bytes)} de {formatBytes(storage.user_limit_bytes)}</span>
              </div>
              <div className={styles.storageBar} aria-hidden="true">
                <div className={styles.storageFill} style={{ width: `${Math.min(100, Math.round((storage.user_used_bytes / storage.user_limit_bytes) * 100))}%` }} />
              </div>
              <p className={styles.storageNote}>
                {storage.user_files} de {storage.user_max_files} herramientas publicadas. Cada archivo se guarda en un directorio privado y solo se sirve desde el botón de descarga.
              </p>
            </div>
          ) : null}

          {error ? <div className={styles.formError} role="alert">{error}</div> : null}
          <div className={styles.formActions}>
            <GriidButton type="submit" loading={busy} disabled={busy}>{mode === "create" ? "Publicar herramienta" : "Guardar cambios"}</GriidButton>
            <GriidButton type="button" variant="ghost" onClick={back}>Cancelar</GriidButton>
          </div>
        </form>
      </div>
    </GriidAppShell>
  );
}
