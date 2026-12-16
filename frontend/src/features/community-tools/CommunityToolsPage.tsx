import { useDeferredValue, useMemo, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { api, asset, avatarFor, type CommunityTool, type CommunityToolCategory } from "../../lib/api";
import { useSession } from "../../lib/session";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import { GriidAppShell, GriidBadge, GriidInput, GriidSkeleton } from "../../design-system";
import { useBack } from "../../lib/useBack";
import {
  ANALYSIS_META,
  TOOL_CATEGORY_META,
  TOOL_CATEGORY_OPTIONS,
  extensionLabel,
  formatBytes,
  formatDate,
  ratingLabel,
  toolAuthorName
} from "./communityToolsShared";
import styles from "./CommunityTools.module.css";

const UPLOAD_PATH = "/comunidad/herramientas/subir";
const LOGIN_UPLOAD_PATH = "/entrar?next=%2Fcomunidad%2Fherramientas%2Fsubir";

function toolError(error: unknown): string {
  return error instanceof Error ? error.message : "No se pudieron cargar las herramientas.";
}

function ToolCard({ tool, onOpen }: { tool: CommunityTool; onOpen: (tool: CommunityTool) => void }) {
  const category = TOOL_CATEGORY_META[tool.category] ?? TOOL_CATEGORY_META.otros;
  const analysis = ANALYSIS_META[tool.analysis_status] ?? ANALYSIS_META.pending;
  const authorName = toolAuthorName(tool);
  return (
    <article
      className={styles.card}
      role="button"
      tabIndex={0}
      onClick={() => onOpen(tool)}
      onKeyDown={(event) => {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          onOpen(tool);
        }
      }}
      aria-label={`Abrir ${tool.name}`}
    >
      <div className={styles.cardTop}>
        <div className={styles.identity}>
          <span className={styles.iconBox} aria-hidden="true"><Icon name={category.icon} size={23} /></span>
          <div className={styles.identityCopy}>
            <span className={styles.category}>{category.label}</span>
            <h2 className={styles.title}>{tool.name}</h2>
          </div>
        </div>
        <GriidBadge tone={analysis.tone}>{analysis.label}</GriidBadge>
      </div>
      <p className={styles.description}>{tool.description || "Herramienta compartida por la comunidad GRIID."}</p>
      {tool.tags.length ? (
        <div className={styles.tags}>
          {tool.tags.slice(0, 4).map((tag) => <span key={tag} className={styles.tag}>#{tag}</span>)}
        </div>
      ) : null}
      <div className={styles.meta}>
        <span><Icon name="download" size={13} /> {tool.downloads} descargas</span>
        <span><Icon name="star" size={13} filled={tool.rating > 0} /> {ratingLabel(tool)}</span>
        <span><Icon name="inventory_2" size={13} /> {formatBytes(tool.size_bytes)}</span>
      </div>
      <div className={styles.cardFooter}>
        <span className={styles.author}>
          <img src={avatarFor(tool.author)} alt="" loading="lazy" />
          <span>{authorName}{tool.author.is_verified ? <VerifiedMark size={11} /> : null} · {formatDate(tool.created_at)}</span>
        </span>
        {tool.analysis_status === "blocked" ? (
          <span className={styles.download} aria-disabled="true"><Icon name="block" size={14} /> Bloqueada</span>
        ) : (
          <a
            className={styles.download}
            href={api.communityToolDownloadUrl(tool.id)}
            onClick={(event) => event.stopPropagation()}
            aria-label={`Descargar ${tool.name}`}
          >
            <Icon name="download" size={14} /> {extensionLabel(tool)}
          </a>
        )}
      </div>
    </article>
  );
}

function SkeletonGrid() {
  return (
    <div className={styles.grid} aria-hidden="true">
      {[0, 1, 2].map((item) => (
        <div className={styles.card} key={item}>
          <GriidSkeleton height={46} width={46} />
          <GriidSkeleton height={20} width="70%" />
          <GriidSkeleton height={14} />
          <GriidSkeleton height={14} width="55%" />
        </div>
      ))}
    </div>
  );
}

export function CommunityToolsPage() {
  const navigate = useNavigate();
  const back = useBack("/comunidad");
  const { user } = useSession();
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState<CommunityToolCategory | "">("");
  const [sort, setSort] = useState("recent");
  const [mine, setMine] = useState(false);
  const deferredSearch = useDeferredValue(search);

  const tools = useQuery({
    queryKey: ["community-tools", { q: deferredSearch, category, sort, mine }],
    queryFn: () => api.communityTools({ q: deferredSearch, category, sort, mine })
  });

  const categories = useMemo(
    () => [{ key: "" as const, label: "Todas", icon: "apps" }, ...TOOL_CATEGORY_OPTIONS],
    []
  );
  const total = tools.data?.total ?? 0;
  const storage = tools.data?.storage;
  const usedPercent = storage?.global_limit_bytes
    ? Math.min(100, Math.round((storage.used_bytes / storage.global_limit_bytes) * 100))
    : 0;

  return (
    <GriidAppShell
      active="comunidad"
      headerVariant="stack"
      title="Herramientas de la comunidad"
      onBack={back}
    >
      <div className={styles.page}>
        <section
          className={styles.hero}
          style={{ ["--tool-cover" as string]: `url(${asset("community-tools/cover.svg")})` }}
        >
          <div className={styles.heroContent}>
            <span className={styles.eyebrow}>Comunidad GRIID · Herramientas</span>
            <h1>Herramientas de la comunidad</h1>
            <p className={styles.heroLead}>
              Aplicaciones, packs de comandos, archivos de sensibilidad y utilidades que la
              comunidad comparte para mejorar su experiencia en Free Fire. Cada archivo pasa por
              una revisión básica de formato, firma y estructura antes de publicarse, y cualquier
              jugador puede reportarlo si algo no le cuadra. No es un antivirus: es una capa de
              cuidado comunitario para que descargues con más contexto y menos dudas.
            </p>
            <div className={styles.heroActions}>
              <Link className={styles.heroPrimary} to={user ? UPLOAD_PATH : LOGIN_UPLOAD_PATH}>
                <Icon name="upload" size={18} /> Subir herramienta
              </Link>
              <a className={styles.heroSecondary} href="#como-funciona">
                <Icon name="verified_user" size={18} /> Cómo funciona la revisión
              </a>
            </div>
            <div className={styles.heroMeta}>
              <span><Icon name="inventory_2" size={14} /> {total} herramientas publicadas</span>
              <span><Icon name="security" size={14} /> Revisión básica activa</span>
              <span><Icon name="groups" size={14} /> Hecho por la comunidad</span>
            </div>
          </div>
        </section>

        <section className={styles.trustStrip} aria-label="Cómo cuidamos las herramientas">
          <div className={styles.trustItem}>
            <span><Icon name="fact_check" size={19} /></span>
            <div><strong>Formato y firma</strong><small>Revisamos que el archivo coincida con lo que dice ser.</small></div>
          </div>
          <div className={styles.trustItem}>
            <span><Icon name="folder_zip" size={19} /></span>
            <div><strong>Contenido básico</strong><small>En ZIP y APK buscamos rutas y ejecutables peligrosos.</small></div>
          </div>
          <div className={styles.trustItem}>
            <span><Icon name="report" size={19} /></span>
            <div><strong>Reportes reales</strong><small>Si algo falla o parece malware, la comunidad lo marca.</small></div>
          </div>
        </section>

        <div className={styles.toolbar}>
          <div className={styles.search}>
            <GriidInput
              value={search}
              onChange={(event) => setSearch(event.target.value)}
              placeholder="Buscar herramienta, etiqueta o versión"
              aria-label="Buscar herramientas de la comunidad"
              leadingIcon={<Icon name="search" size={18} />}
            />
          </div>
          <select className={styles.sort} value={sort} onChange={(event) => setSort(event.target.value)} aria-label="Ordenar herramientas">
            <option value="recent">Más recientes</option>
            <option value="downloads">Más descargadas</option>
            <option value="rating">Mejor valoradas</option>
            <option value="oldest">Más antiguas</option>
          </select>
          {user ? (
            <button
              type="button"
              className={`${styles.categoryChip} ${mine ? styles.categoryChipActive : ""}`.trim()}
              onClick={() => setMine((value) => !value)}
              aria-pressed={mine}
            >
              <Icon name="person" size={15} /> Mis herramientas
            </button>
          ) : null}
        </div>

        <div className={styles.categoryBar} role="tablist" aria-label="Categorías de herramientas">
          {categories.map((item) => (
            <button
              key={item.key || "all"}
              type="button"
              role="tab"
              aria-selected={category === item.key}
              className={`${styles.categoryChip} ${category === item.key ? styles.categoryChipActive : ""}`.trim()}
              onClick={() => setCategory(item.key as CommunityToolCategory | "")}
            >
              <Icon name={item.icon} size={15} /> {item.label}
            </button>
          ))}
        </div>

        {storage ? (
          <div className={styles.storageCard}>
            <div className={styles.storageHead}>
              <strong>Espacio de herramientas</strong>
              <span>{formatBytes(storage.used_bytes)} de {formatBytes(storage.global_limit_bytes)}</span>
            </div>
            <div className={styles.storageBar} aria-hidden="true"><div className={styles.storageFill} style={{ width: `${usedPercent}%` }} /></div>
            <p className={styles.storageNote}>
              Cuota global para que los archivos no llenen el servidor. Cada cuenta puede publicar
              hasta {storage.user_max_files} herramientas y {formatBytes(storage.user_limit_bytes)}.
              {user ? ` Llevas ${storage.user_files} archivos y ${formatBytes(storage.user_used_bytes)}.` : ""}
            </p>
          </div>
        ) : null}

        <section aria-labelledby="tools-list-title">
          <div className={styles.sectionHead}>
            <div>
              <h2 id="tools-list-title">{mine ? "Mis herramientas" : "Descubrir herramientas"}</h2>
              <p>{tools.isFetching ? "Actualizando…" : `${total} resultado${total === 1 ? "" : "s"} para la comunidad`}</p>
            </div>
            {user ? <Link className={styles.download} to={UPLOAD_PATH}><Icon name="add" size={15} /> Subir</Link> : null}
          </div>
        </section>

        {tools.isLoading ? <SkeletonGrid /> : null}
        {tools.isError ? <ErrorState message={toolError(tools.error)} onRetry={() => void tools.refetch()} /> : null}
        {!tools.isLoading && !tools.isError && !tools.data?.items.length ? (
          <EmptyState
            icon="inventory_2"
            title={mine ? "Todavía no has subido herramientas" : "La comunidad aún no tiene herramientas"}
            body={mine ? "Comparte una app, un pack de comandos o tu configuración de sensibilidad." : "Sé la primera persona en compartir una herramienta útil para la comunidad."}
            action={<Link className={styles.heroPrimary} to={user ? UPLOAD_PATH : LOGIN_UPLOAD_PATH}>{user ? "Subir herramienta" : "Iniciar sesión para subir"}</Link>}
          />
        ) : null}

        {tools.data?.items.length ? (
          <div className={styles.grid}>
            {tools.data.items.map((tool) => (
              <ToolCard key={tool.id} tool={tool} onOpen={(item) => navigate(`/comunidad/herramientas/${item.id}`)} />
            ))}
          </div>
        ) : null}

        <section id="como-funciona" className={styles.panel} aria-labelledby="como-funciona-title">
          <h2 id="como-funciona-title">Cómo cuidamos los archivos</h2>
          <p>
            La revisión es automática y básica: comprobamos que la extensión esté permitida, que el
            archivo no sea un ejecutable disfrazado y, cuando es ZIP o APK, que no incluya rutas
            peligrosas ni ejecutables conocidos. Los RAR y 7Z quedan marcados como pendientes
            porque el servidor no puede abrirlos con seguridad. Si detectas algo raro, abre la
            herramienta y usa “Reportar”. Con varios reportes, la ficha muestra una advertencia
            visible para todos.
          </p>
        </section>
      </div>
    </GriidAppShell>
  );
}
