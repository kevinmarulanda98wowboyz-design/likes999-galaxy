import { useEffect, useMemo, useState } from "react";
import { api, setCsrf, type User } from "../../lib/api";
import { useRemoteConfig, type RemoteConfig } from "../../lib/remoteConfig";
import { AppShell } from "../../components/navigation/AppShell";
import { ADMIN_NAV, type AdminSection } from "../../components/navigation/navigation";
import { Avatar } from "../../components/brand/Avatar";
import { Badge } from "../../components/foundation/Badge";
import { Button } from "../../components/foundation/Button";
import { Icon } from "../../components/foundation/Icon";
import { EmptyState, ErrorState, Skeleton } from "../../components/feedback/Feedback";
import styles from "./AdminPage.module.css";

type Metrics = Record<string, number | string | boolean>;
type ReportRow = {
  id: number;
  target_type: string;
  target_id: number;
  reason: string;
  details: string;
  status: string;
  created_at: string;
  reporter?: Partial<User> | null;
  resolution?: string;
};
type AuditRow = {
  id: number;
  actor_id: number | null;
  operator_id: number | null;
  action: string;
  target_type: string;
  target_id: number | null;
  detail: string;
  created_at: string;
};

const METRIC_LABELS: Record<string, string> = {
  users: "Usuarios",
  posts: "Publicaciones",
  comments: "Comentarios",
  stories: "Historias",
  conversations: "Conversaciones",
  messages: "Mensajes",
  tournaments: "Torneos",
  tickets: "Tickets",
  open_tickets: "Tickets abiertos",
  rewards: "Recompensas",
  redemptions: "Canjes",
  reports: "Reportes",
  open_reports: "Reportes abiertos",
  credits_total: "Créditos en circulación"
};

const METRIC_ICONS: Record<string, string> = {
  users: "group",
  posts: "dynamic_feed",
  comments: "chat_bubble",
  stories: "auto_stories",
  conversations: "forum",
  messages: "mark_unread_chat_alt",
  tournaments: "emoji_events",
  tickets: "support_agent",
  open_tickets: "pending_actions",
  rewards: "redeem",
  redemptions: "redeemed",
  reports: "flag",
  open_reports: "warning",
  credits_total: "monetization_on"
};

function formatNumber(value: number | string | boolean): string {
  if (typeof value === "number") return value.toLocaleString("es-CO");
  if (typeof value === "boolean") return value ? "Sí" : "No";
  return value;
}

function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return new Intl.DateTimeFormat("es-CO", {
    dateStyle: "short",
    timeStyle: "short"
  }).format(date);
}

function roleLabel(role: string): string {
  return role ? role.charAt(0).toUpperCase() + role.slice(1) : "Operador";
}

function AdminLogin({ onAuthenticated }: { onAuthenticated: (role: string, mustChange: boolean, csrf: string) => void }) {
  const [form, setForm] = useState({ username: "admin", password: "" });
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      const data = await api.adminLogin(form);
      setCsrf(data.csrf);
      onAuthenticated(data.role || "viewer", Boolean(data.must_change_password), data.csrf);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo iniciar la sesión de administración.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className={styles.loginPage}>
      <section className={styles.loginCard} aria-labelledby="admin-login-title">
        <div className={styles.loginBrand}>
          <span className={styles.loginSeal}><Icon name="shield" size={24} filled /></span>
          <span>
            <strong>GRIID</strong>
            <small>Master Suite</small>
          </span>
        </div>
        <h1 id="admin-login-title">Consola de administración</h1>
        <p className={styles.loginCopy}>Acceso reservado al equipo de operación. La sesión y los permisos los valida el backend.</p>
        <form className={styles.loginForm} onSubmit={submit}>
          <label className={styles.field}>
            <span>Usuario</span>
            <input
              value={form.username}
              onChange={(event) => setForm({ ...form, username: event.target.value })}
              autoComplete="username"
              required
            />
          </label>
          <label className={styles.field}>
            <span>Contraseña</span>
            <input
              type="password"
              value={form.password}
              onChange={(event) => setForm({ ...form, password: event.target.value })}
              autoComplete="current-password"
              required
            />
          </label>
          {error ? <ErrorState message={error} /> : null}
          <Button type="submit" loading={busy} size="lg">Entrar a la consola</Button>
        </form>
        <p className={styles.loginFootnote}>No hay usuarios de demostración. Los permisos de escritura dependen del rol asignado.</p>
      </section>
    </main>
  );
}

function AdminBlocked({ mustChange, onLogout }: { mustChange: boolean; onLogout: () => void }) {
  return (
    <main className={styles.loginPage}>
      <section className={styles.loginCard} aria-labelledby="admin-blocked-title">
        <span className={styles.loginSeal}><Icon name={mustChange ? "lock_reset" : "lock"} size={24} filled /></span>
        <h1 id="admin-blocked-title">{mustChange ? "Cambio de contraseña obligatorio" : "Sesión no autorizada"}</h1>
        <p className={styles.loginCopy}>
          {mustChange
            ? "El operador debe cambiar la contraseña inicial antes de usar las funciones administrativas."
            : "La sesión no tiene permisos para abrir esta consola."}
        </p>
        <Button variant="secondary" onClick={onLogout}>Cerrar sesión</Button>
      </section>
    </main>
  );
}

function MetricGrid({ metrics }: { metrics: Metrics | null }) {
  const keys = useMemo(
    () => Object.keys(metrics ?? {}).filter((key) => METRIC_LABELS[key]),
    [metrics]
  );

  if (!metrics) {
    return (
      <div className={styles.metrics} aria-busy="true">
        {[0, 1, 2, 3].map((item) => (
          <div className={styles.metricCard} key={item}>
            <Skeleton width={28} height={28} circle />
            <Skeleton width="48%" height={28} />
            <Skeleton width="72%" height={12} />
          </div>
        ))}
      </div>
    );
  }

  return (
    <div className={styles.metrics} data-testid="admin-metrics">
      {keys.map((key) => (
        <article className={styles.metricCard} key={key}>
          <div className={styles.metricTop}>
            <span className={styles.metricIcon}><Icon name={METRIC_ICONS[key] || "analytics"} size={20} /></span>
            <span className={styles.metricLabel}>{METRIC_LABELS[key]}</span>
          </div>
          <strong className={styles.metricValue}>{formatNumber(metrics[key])}</strong>
          <span className={styles.metricFoot}>Dato real de la base operativa</span>
        </article>
      ))}
    </div>
  );
}

function ModuleGrid({ metrics, onSelect }: { metrics: Metrics | null; onSelect: (tab: AdminSection) => void }) {
  const modules = [
    { tab: "users" as const, icon: "badge", title: "Usuarios", body: "Cuentas, verificaciones y moderación.", count: metrics?.users },
    { tab: "reports" as const, icon: "gavel", title: "Moderación", body: "Reportes abiertos y resoluciones.", count: metrics?.open_reports },
    { tab: "audit" as const, icon: "manage_history", title: "Auditoría", body: "Trazabilidad de acciones del staff.", count: metrics?.reports }
  ];

  return (
    <div className={styles.modules}>
      {modules.map((item) => (
        <button type="button" className={styles.module} key={item.tab} onClick={() => onSelect(item.tab)}>
          <span className={styles.moduleIcon}><Icon name={item.icon} size={22} /></span>
          <span className={styles.moduleCopy}>
            <strong>{item.title}</strong>
            <small>{item.body}</small>
          </span>
          <span className={styles.moduleCount}>{item.count == null ? "—" : formatNumber(item.count)}</span>
          <Icon name="chevron_right" size={20} />
        </button>
      ))}
    </div>
  );
}

function AuditTable({ rows, loading, error, onRetry }: { rows: AuditRow[]; loading: boolean; error: string; onRetry: () => void }) {
  if (loading) return <Skeleton width="100%" height={180} />;
  if (error) return <ErrorState message={error} onRetry={onRetry} />;
  if (!rows.length) return <EmptyState icon="history" title="Sin actividad registrada" body="Las acciones auditadas aparecerán aquí." />;

  return (
    <div className={styles.tableWrap}>
      <table className={styles.table}>
        <thead>
          <tr>
            <th>Acción</th>
            <th>Objetivo</th>
            <th>Detalle</th>
            <th>Fecha</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td><code>{row.action}</code></td>
              <td>{row.target_type}{row.target_id ? ` #${row.target_id}` : ""}</td>
              <td className={styles.mutedCell}>{row.detail || "—"}</td>
              <td className={styles.nowrap}>{formatDate(row.created_at)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function UsersTable({
  users,
  loading,
  error,
  query,
  onQuery,
  onSearch,
  onRetry,
  canWrite,
  onModerate
}: {
  users: User[];
  loading: boolean;
  error: string;
  query: string;
  onQuery: (value: string) => void;
  onSearch: () => void;
  onRetry: () => void;
  canWrite: boolean;
  onModerate: (user: User, action: string) => void;
}) {
  return (
    <section className={styles.panel} aria-labelledby="admin-users-title">
      <div className={styles.panelHead}>
        <div>
          <span className={styles.eyebrow}>Comunidad</span>
          <h2 id="admin-users-title">Usuarios y UIDs</h2>
        </div>
        <form
          className={styles.search}
          onSubmit={(event) => {
            event.preventDefault();
            onSearch();
          }}
        >
          <Icon name="search" size={18} />
          <input value={query} onChange={(event) => onQuery(event.target.value)} placeholder="Buscar nombre, email o escuadra" />
          <Button type="submit" size="sm" variant="secondary">Buscar</Button>
        </form>
      </div>
      {loading ? <Skeleton width="100%" height={180} /> : error ? <ErrorState message={error} onRetry={onRetry} /> : !users.length ? (
        <EmptyState icon="person_search" title="Sin coincidencias" body="No hay cuentas que coincidan con la búsqueda." />
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Cuenta</th>
                <th>UID / escuadra</th>
                <th>Estado</th>
                <th>Acciones</th>
              </tr>
            </thead>
            <tbody>
              {users.map((person) => (
                <tr key={person.id}>
                  <td>
                    <div className={styles.identityCell}>
                      <Avatar user={person} size={34} ring="plain" />
                      <div>
                        <strong>{person.display_name}</strong>
                        <small>{person.email || "sin email"}</small>
                      </div>
                    </div>
                  </td>
                  <td>
                    <div className={styles.stackCell}>
                      <span>{person.game_uid || "—"}</span>
                      <small>{person.squad || "Sin escuadra"}</small>
                    </div>
                  </td>
                  <td>
                    <div className={styles.badges}>
                      <Badge tone={person.muted_until ? "danger" : "green"}>{person.muted_until ? "Silenciado" : "Activo"}</Badge>
                      {person.is_verified ? <Badge tone="blue">Verificado</Badge> : null}
                      {person.is_moderator ? <Badge tone="violet">Staff</Badge> : null}
                    </div>
                  </td>
                  <td>
                    <div className={styles.rowActions}>
                      <Button
                        size="sm"
                        variant="secondary"
                        disabled={!canWrite}
                        onClick={() => onModerate(person, person.muted_until ? "unmute" : "mute")}
                      >
                        {person.muted_until ? "Quitar silencio" : "Silenciar"}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        disabled={!canWrite}
                        onClick={() => onModerate(person, person.is_verified ? "unverify" : "verify")}
                      >
                        {person.is_verified ? "Quitar ✓" : "Verificar"}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      {!canWrite ? <p className={styles.permissionNote}><Icon name="lock" size={15} /> Tu rol es de solo lectura: el backend bloquea las acciones de escritura.</p> : null}
    </section>
  );
}

function ReportsTable({
  rows,
  loading,
  error,
  canWrite,
  onResolve,
  onRetry
}: {
  rows: ReportRow[];
  loading: boolean;
  error: string;
  canWrite: boolean;
  onResolve: (row: ReportRow) => void;
  onRetry: () => void;
}) {
  return (
    <section className={styles.panel} aria-labelledby="admin-reports-title">
      <div className={styles.panelHead}>
        <div>
          <span className={styles.eyebrow}>Moderación</span>
          <h2 id="admin-reports-title">Reportes de contenido</h2>
        </div>
        <Badge tone={rows.some((row) => row.status === "open") ? "danger" : "green"}>
          {rows.filter((row) => row.status === "open").length} abiertos
        </Badge>
      </div>
      {loading ? <Skeleton width="100%" height={180} /> : error ? <ErrorState message={error} onRetry={onRetry} /> : !rows.length ? (
        <EmptyState icon="flag" title="Sin reportes" body="No hay reportes de contenido registrados." />
      ) : (
        <div className={styles.tableWrap}>
          <table className={styles.table}>
            <thead>
              <tr>
                <th>Objetivo</th>
                <th>Motivo</th>
                <th>Reportante</th>
                <th>Estado</th>
                <th>Acción</th>
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.id}>
                  <td><strong>{row.target_type} #{row.target_id}</strong><small className={styles.blockSmall}>{formatDate(row.created_at)}</small></td>
                  <td className={styles.mutedCell}>{row.reason}{row.details ? ` · ${row.details}` : ""}</td>
                  <td>{row.reporter?.display_name || "—"}</td>
                  <td><Badge tone={row.status === "open" ? "danger" : "green"}>{row.status}</Badge></td>
                  <td>
                    <Button size="sm" variant="secondary" disabled={!canWrite || row.status !== "open"} onClick={() => onResolve(row)}>
                      Resolver
                    </Button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function RemoteConfigPanel({ canWrite }: { canWrite: boolean }) {
  const { refresh } = useRemoteConfig();
  const [text, setText] = useState("");
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  const load = async () => {
    setLoading(true);
    setError("");
    try {
      const data = await api.adminAppConfig();
      const { updated_at: _updatedAt, ...editable } = data.config;
      setText(JSON.stringify(editable, null, 2));
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cargar la configuración remota.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, []);

  const save = async () => {
    if (!canWrite) return;
    setSaving(true);
    setError("");
    setMessage("");
    try {
      const parsed = JSON.parse(text) as RemoteConfig;
      const data = await api.adminSaveAppConfig(parsed);
      const { updated_at: _updatedAt, ...editable } = data.config;
      setText(JSON.stringify(editable, null, 2));
      setMessage("Guardado. Los clientes lo reciben al volver a la app o al recargar.");
      await refresh();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo guardar la configuración.");
    } finally {
      setSaving(false);
    }
  };

  return (
    <section className={styles.panel} aria-labelledby="admin-config-title">
      <div className={styles.panelHead}>
        <div>
          <span className={styles.eyebrow}>Contenido</span>
          <h2 id="admin-config-title">Configuración remota</h2>
        </div>
        <Badge tone="neutral">JSON</Badge>
      </div>
      <p className={styles.configHint}>
        Cambia textos, anuncios, colores y funciones sin desplegar ni publicar un APK.
        Los cambios se aplican al recargar o al volver a abrir la app.
      </p>
      {loading ? <Skeleton width="100%" height={260} /> : (
        <>
          <textarea
            className={styles.configEditor}
            value={text}
            onChange={(event) => setText(event.target.value)}
            spellCheck={false}
            aria-label="Configuración remota en JSON"
          />
          <div className={styles.configActions}>
            <Button variant="secondary" size="sm" onClick={() => void load()} disabled={saving}>Recargar</Button>
            <Button size="sm" onClick={() => void save()} disabled={!canWrite || saving}>
              {saving ? "Guardando…" : "Guardar cambios"}
            </Button>
          </div>
        </>
      )}
      {message ? <p className={styles.configMessage} role="status">{message}</p> : null}
      {error ? <p className={styles.configError} role="alert">{error}</p> : null}
    </section>
  );
}

export function AdminPage() {
  const [checking, setChecking] = useState(true);
  const [adminCsrf, setAdminCsrf] = useState("");
  const [role, setRole] = useState("");
  const [mustChange, setMustChange] = useState(false);
  const [tab, setTab] = useState<AdminSection>("overview");
  const [metrics, setMetrics] = useState<Metrics | null>(null);
  const [users, setUsers] = useState<User[]>([]);
  const [reports, setReports] = useState<ReportRow[]>([]);
  const [audit, setAudit] = useState<AuditRow[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");

  const canWrite = role !== "viewer";

  useEffect(() => {
    let cancelled = false;
    api.adminSession()
      .then((data) => {
        if (cancelled) return;
        setRole(data.role || "viewer");
        setMustChange(Boolean(data.must_change_password));
        setAdminCsrf(data.csrf);
        setCsrf(data.csrf);
      })
      .catch(() => {
        if (!cancelled) setAdminCsrf("");
      })
      .finally(() => {
        if (!cancelled) setChecking(false);
      });
    return () => {
      cancelled = true;
    };
  }, []);

  const load = async () => {
    if (!adminCsrf || mustChange) return;
    setLoading(true);
    setError("");
    try {
      if (tab === "overview") {
        const [nextMetrics, nextAudit] = await Promise.all([api.adminMetrics(), api.adminAudit()]);
        setMetrics(nextMetrics);
        setAudit(nextAudit.items as AuditRow[]);
      } else if (tab === "users") {
        setUsers((await api.adminUsers(query)).items);
      } else if (tab === "reports") {
        setReports((await api.adminReports()).items as ReportRow[]);
      } else if (tab === "config") {
        // RemoteConfigPanel loads its own JSON.
      } else {
        setAudit((await api.adminAudit()).items as AuditRow[]);
      }
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo cargar la consola.");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    void load();
  }, [tab, adminCsrf, mustChange]);

  const logout = async () => {
    try {
      await api.adminLogout();
    } catch {
      // The cookie may already be invalid; clearing local state is still correct.
    }
    setAdminCsrf("");
    setRole("");
    setCsrf("");
  };

  const moderate = async (person: User, action: string) => {
    if (!canWrite) return;
    const label = action === "mute" ? "silenciar" : action === "unmute" ? "quitar el silencio a" : action === "verify" ? "verificar" : "quitar la verificación a";
    if (!window.confirm(`¿Seguro que quieres ${label} ${person.display_name}?`)) return;
    setError("");
    try {
      await api.adminModerate(person.id, { action, hours: 24, reason: "Acción desde consola de administración" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo moderar la cuenta.");
    }
  };

  const resolve = async (row: ReportRow) => {
    if (!canWrite || !window.confirm(`¿Resolver el reporte ${row.target_type} #${row.target_id}?`)) return;
    setError("");
    try {
      await api.adminResolveReport(row.id, { status: "resolved", resolution: "Revisado desde consola de administración" });
      await load();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "No se pudo resolver el reporte.");
    }
  };

  if (checking) {
    return <main className={styles.loginPage}><Skeleton width={280} height={180} /></main>;
  }
  if (mustChange) return <AdminBlocked mustChange onLogout={() => void logout()} />;
  if (!adminCsrf) return <AdminLogin onAuthenticated={(nextRole, nextMustChange, nextCsrf) => { setRole(nextRole); setMustChange(nextMustChange); setAdminCsrf(nextMustChange ? "" : nextCsrf); }} />;

  return (
    <AppShell variant="admin" adminSection={tab} onAdminSection={setTab} adminRole={role}>
      <div className={styles.admin} data-testid="admin-page">
        <header className={styles.pageHead}>
          <div>
            <span className={styles.eyebrow}>Administración</span>
            <h1>Centro de control</h1>
            <p>Operación real de GRIID: usuarios, moderación y trazabilidad. Sin métricas inventadas.</p>
          </div>
          <div className={styles.pageActions}>
            <Badge tone="green"><Icon name="shield" size={13} /> Sesión segura</Badge>
            <Badge tone="gold">{roleLabel(role)}</Badge>
            <Button variant="secondary" size="sm" onClick={() => void logout()}>Salir</Button>
          </div>
        </header>

        <nav className={styles.mobileTabs} aria-label="Secciones de administración">
          {ADMIN_NAV.map((item) => (
            <button
              key={item.section}
              type="button"
              className={`${styles.mobileTab} ${tab === item.section ? styles.mobileTabActive : ""}`.trim()}
              onClick={() => setTab(item.section)}
              aria-current={tab === item.section ? "page" : undefined}
            >
              <Icon name={item.icon} size={18} />
              <span>{item.label}</span>
            </button>
          ))}
        </nav>

        {error ? <ErrorState message={error} onRetry={() => void load()} /> : null}

        {tab === "overview" ? (
          <>
            <section className={styles.section} aria-labelledby="admin-summary-title">
              <div className={styles.sectionHead}>
                <div><span className={styles.eyebrow}>Resumen</span><h2 id="admin-summary-title">Estado operativo</h2></div>
                <span className={styles.sectionHint}>Datos de /admin/metrics</span>
              </div>
              <MetricGrid metrics={metrics} />
            </section>
            <section className={styles.section} aria-labelledby="admin-modules-title">
              <div className={styles.sectionHead}><div><span className={styles.eyebrow}>Módulos</span><h2 id="admin-modules-title">Gestión</h2></div></div>
              <ModuleGrid metrics={metrics} onSelect={setTab} />
            </section>
            <section className={styles.section} aria-labelledby="admin-activity-title">
              <div className={styles.sectionHead}>
                <div><span className={styles.eyebrow}>Control</span><h2 id="admin-activity-title">Actividad reciente del staff</h2></div>
                <Button size="sm" variant="ghost" onClick={() => setTab("audit")}>Ver historial</Button>
              </div>
              <AuditTable rows={audit.slice(0, 6)} loading={loading} error="" onRetry={() => void load()} />
            </section>
          </>
        ) : null}

        {tab === "users" ? (
          <UsersTable
            users={users}
            loading={loading}
            error={error}
            query={query}
            onQuery={setQuery}
            onSearch={() => void load()}
            onRetry={() => void load()}
            canWrite={canWrite}
            onModerate={(person, action) => void moderate(person, action)}
          />
        ) : null}

        {tab === "reports" ? (
          <ReportsTable
            rows={reports}
            loading={loading}
            error={error}
            canWrite={canWrite}
            onResolve={(row) => void resolve(row)}
            onRetry={() => void load()}
          />
        ) : null}

        {tab === "audit" ? (
          <section className={styles.panel} aria-labelledby="admin-audit-title">
            <div className={styles.panelHead}><div><span className={styles.eyebrow}>Control</span><h2 id="admin-audit-title">Auditoría y logs</h2></div><Badge tone="neutral">Últimos 200</Badge></div>
            <AuditTable rows={audit} loading={loading} error={error} onRetry={() => void load()} />
          </section>
        ) : null}

        {tab === "config" ? <RemoteConfigPanel canWrite={canWrite} /> : null}
      </div>
    </AppShell>
  );
}
