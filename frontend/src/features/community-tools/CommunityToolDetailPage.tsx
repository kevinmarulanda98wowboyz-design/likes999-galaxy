import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, type CommunityTool } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useToast } from "../../lib/toast";
import { ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import { GriidAppShell, GriidBadge, GriidBottomSheet, GriidButton, GriidSkeleton } from "../../design-system";
import {
  ANALYSIS_META,
  REPORT_REASONS,
  TOOL_CATEGORY_META,
  extensionLabel,
  formatBytes,
  formatDate,
  ratingLabel,
  toolAuthorName
} from "./communityToolsShared";
import styles from "./CommunityTools.module.css";

function detailError(error: unknown): string {
  return error instanceof Error ? error.message : "No se pudo cargar la herramienta.";
}

function Stars({ value, onRate, busy }: { value: number; onRate?: (score: number) => void; busy?: boolean }) {
  return (
    <div className={styles.ratingRow} aria-label={value ? `Tu valoración: ${value} de 5` : "Sin valoración"}>
      {[1, 2, 3, 4, 5].map((score) => (
        <button
          key={score}
          type="button"
          className={`${styles.star} ${score <= value ? styles.starActive : ""}`.trim()}
          onClick={() => onRate?.(score)}
          disabled={!onRate || busy}
          aria-label={`Valorar con ${score} ${score === 1 ? "estrella" : "estrellas"}`}
        >
          <Icon name="star" size={17} filled={score <= value} />
        </button>
      ))}
    </div>
  );
}

export function CommunityToolDetailPage() {
  const { id } = useParams();
  const toolId = Number(id);
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { user } = useSession();
  const { push } = useToast();
  const [reportOpen, setReportOpen] = useState(false);
  const [reportReason, setReportReason] = useState<string>("malware");
  const [reportDetails, setReportDetails] = useState("");
  const [reportError, setReportError] = useState("");

  const detail = useQuery({
    queryKey: ["community-tool", toolId],
    queryFn: () => api.communityTool(toolId),
    enabled: Number.isFinite(toolId) && toolId > 0
  });
  const tool = detail.data?.tool;

  const rate = useMutation({
    mutationFn: (score: number) => api.rateCommunityTool(toolId, score),
    onSuccess: (data) => {
      queryClient.setQueryData(["community-tool", toolId], (current: { storage?: unknown } | undefined) => ({
        ...(current || {}),
        tool: data.tool
      }));
      push("Valoración guardada.", "success");
    },
    onError: (error) => push(detailError(error), "error")
  });

  const report = useMutation({
    mutationFn: () => api.reportCommunityTool(toolId, reportReason, reportDetails),
    onSuccess: (data) => {
      queryClient.setQueryData(["community-tool", toolId], (current: { storage?: unknown } | undefined) => ({
        ...(current || {}),
        tool: data.tool
      }));
      setReportOpen(false);
      setReportDetails("");
      push(data.already_reported ? "Ya habías reportado esta herramienta." : "Reporte enviado. Gracias por cuidar la comunidad.", data.already_reported ? "info" : "success");
    },
    onError: (error) => setReportError(detailError(error))
  });

  const remove = useMutation({
    mutationFn: () => api.deleteCommunityTool(toolId),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: ["community-tools"] });
      push("Herramienta eliminada.", "success");
      navigate("/comunidad/herramientas", { replace: true });
    },
    onError: (error) => push(detailError(error), "error")
  });

  const onDelete = () => {
    if (window.confirm("¿Borrar esta herramienta? El archivo dejará de estar disponible.")) {
      remove.mutate();
    }
  };

  if (detail.isLoading) {
    return (
      <GriidAppShell headerVariant="stack" title="Herramienta" onBack={() => navigate("/comunidad/herramientas")}>
        <div className={styles.formPage}>
          <GriidSkeleton height={220} />
          <GriidSkeleton height={120} />
          <GriidSkeleton height={180} />
        </div>
      </GriidAppShell>
    );
  }

  if (detail.isError || !tool) {
    return (
      <GriidAppShell headerVariant="stack" title="Herramienta" onBack={() => navigate("/comunidad/herramientas")}>
        <div className={styles.formPage}>
          <ErrorState message={detail.isError ? detailError(detail.error) : "Esa herramienta no existe o ya no está publicada."} onRetry={() => void detail.refetch()} />
          <Link className={styles.backLink} to="/comunidad/herramientas"><Icon name="arrow_back" size={16} /> Volver a herramientas</Link>
        </div>
      </GriidAppShell>
    );
  }

  const category = TOOL_CATEGORY_META[tool.category] ?? TOOL_CATEGORY_META.otros;
  const analysis = ANALYSIS_META[tool.analysis_status] ?? ANALYSIS_META.pending;
  const authorName = toolAuthorName(tool);
  const canRate = Boolean(user);
  const canManage = Boolean(user && (tool.is_owner || user.is_moderator));

  return (
    <GriidAppShell headerVariant="stack" title="Herramienta" onBack={() => navigate("/comunidad/herramientas")}>
      <div className={styles.formPage}>
        <Link className={styles.backLink} to="/comunidad/herramientas"><Icon name="arrow_back" size={16} /> Herramientas de la comunidad</Link>

        <section className={styles.detailHero}>
          <div className={styles.detailIdentity}>
            <span className={styles.detailIcon} aria-hidden="true"><Icon name={category.icon} size={31} /></span>
            <div>
              <span className={styles.category}>{category.label}</span>
              <h1>{tool.name}</h1>
              <p className={styles.detailLead}>{tool.description || "Herramienta compartida por la comunidad GRIID."}</p>
              <div className={styles.heroMeta}>
                <span><Icon name="person" size={13} /> {authorName}{tool.author.is_verified ? <VerifiedMark size={12} /> : null}</span>
                <span><Icon name="calendar_month" size={13} /> {formatDate(tool.created_at)}</span>
                <span><Icon name="inventory_2" size={13} /> {extensionLabel(tool)} · {formatBytes(tool.size_bytes)}</span>
              </div>
              <div className={styles.heroStatus}><GriidBadge tone={analysis.tone}>{analysis.label}</GriidBadge></div>
            </div>
          </div>
          <div className={styles.detailActions}>
            {tool.analysis_status === "blocked" ? (
              <span className={styles.secondaryAction} aria-disabled="true"><Icon name="block" size={18} /> Descarga bloqueada</span>
            ) : (
              <a className={styles.primaryAction} href={api.communityToolDownloadUrl(tool.id)}>
                <Icon name="download" size={18} /> Descargar {extensionLabel(tool)}
              </a>
            )}
            {canManage ? <Link className={styles.secondaryAction} to={`/comunidad/herramientas/${tool.id}/editar`}><Icon name="edit" size={16} /> Editar ficha</Link> : null}
            {canManage ? <button type="button" className={styles.dangerAction} onClick={onDelete} disabled={remove.isPending}><Icon name="delete" size={15} /> {remove.isPending ? "Borrando…" : "Borrar"}</button> : null}
          </div>
        </section>

        <div className={styles.detailGrid}>
          <div className={styles.panel}>
            <h2>Descripción</h2>
            <p>{tool.description || "El autor no añadió una descripción. Puedes preguntarle en la comunidad o revisar los detalles del archivo."}</p>
            {tool.tags.length ? <div className={styles.tags}>{tool.tags.map((tag) => <span key={tag} className={styles.tag}>#{tag}</span>)}</div> : null}
            <h2>Detalles del archivo</h2>
            <div className={styles.factGrid}>
              <div className={styles.fact}><small>Formato</small><strong>{extensionLabel(tool)}</strong></div>
              <div className={styles.fact}><small>Tamaño</small><strong>{formatBytes(tool.size_bytes)}</strong></div>
              <div className={styles.fact}><small>Versión</small><strong>{tool.version || "No indicada"}</strong></div>
              <div className={styles.fact}><small>Descargas</small><strong>{tool.downloads}</strong></div>
              <div className={styles.fact}><small>Valoración</small><strong>{ratingLabel(tool)}</strong></div>
              <div className={styles.fact}><small>Reportes</small><strong>{tool.report_count}</strong></div>
            </div>
            <small className={styles.fieldHint}>SHA-256 del archivo</small>
            <code className={styles.hash}>{tool.sha256}</code>
          </div>

          <div className={styles.panel}>
            <div className={styles.analysisCard}>
              <span className={styles.analysisHead}><Icon name={analysis.icon} size={19} /> {analysis.label}</span>
              <p>{analysis.detail}</p>
              <p>{tool.analysis_note}</p>
            </div>

            <h2>Valorar</h2>
            <Stars
              value={tool.my_rating || 0}
              onRate={canRate ? (score) => rate.mutate(score) : undefined}
              busy={rate.isPending}
            />
            {!canRate ? <p><Link to={`/entrar?next=%2Fcomunidad%2Fherramientas%2F${tool.id}`}>Inicia sesión</Link> para valorar y reportar.</p> : null}

            <h2>¿Algo no cuadra?</h2>
            {tool.my_report ? (
              <p>Ya reportaste esta herramienta. Gracias por avisar.</p>
            ) : (
              <button type="button" className={styles.secondaryAction} onClick={() => { setReportError(""); setReportOpen(true); }} disabled={!user}>
                <Icon name="report" size={16} /> Reportar herramienta
              </button>
            )}

            <h2>Autor</h2>
            <div className={styles.author}>
              <img src={avatarFor(tool.author)} alt="" />
              <span><Link to={`/u/${tool.author.id}`}>{authorName}</Link>{tool.author.is_verified ? <VerifiedMark size={13} /> : null}</span>
            </div>
          </div>
        </div>
      </div>

      <GriidBottomSheet open={reportOpen} onClose={() => setReportOpen(false)} title="Reportar herramienta" description="Cuéntanos qué problema encontraste. Tu reporte ayuda a revisar el archivo.">
        <div className={styles.sheetCopy}>
          <div className={styles.reasonList}>
            {REPORT_REASONS.map((reason) => (
              <button
                key={reason.key}
                type="button"
                className={`${styles.reason} ${reportReason === reason.key ? styles.reasonActive : ""}`.trim()}
                onClick={() => setReportReason(reason.key)}
              >
                <Icon name={reason.icon} size={18} /> {reason.label}
              </button>
            ))}
          </div>
          <label className={styles.field}>
            <span className={styles.fieldLabel}>Detalles (opcional)</span>
            <textarea
              className={styles.textarea}
              value={reportDetails}
              onChange={(event) => setReportDetails(event.target.value)}
              maxLength={500}
              placeholder="Ejemplo: al abrirlo pide permisos raros o el enlace no funciona."
            />
          </label>
          {reportError ? <div className={styles.formError} role="alert">{reportError}</div> : null}
          <div className={styles.formActions}>
            <GriidButton onClick={() => report.mutate()} loading={report.isPending} disabled={!user}>Enviar reporte</GriidButton>
            <GriidButton variant="ghost" onClick={() => setReportOpen(false)}>Cancelar</GriidButton>
          </div>
        </div>
      </GriidBottomSheet>
    </GriidAppShell>
  );
}
