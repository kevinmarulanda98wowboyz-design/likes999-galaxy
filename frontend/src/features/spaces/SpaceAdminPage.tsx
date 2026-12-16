import { useEffect, useMemo, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { api, avatarFor, relative, type Space, type SpaceApplication, type User } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { useBack } from "../../lib/useBack";
import { EmptyState, ErrorState } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { VerifiedMark } from "../../components/foundation/VerifiedMark";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidButton,
  GriidInput,
  GriidSearchBar,
  GriidSelect,
  GriidSkeleton,
  GriidTabs
} from "../../design-system";
import {
  SPACE_CATEGORIES,
  SpaceStats,
  copyText,
  defaultRole,
  personHandle,
  personName,
  roleDescription,
  roleOptions,
  roleTone,
  spaceChatPath,
  spaceError,
  spacePath,
  spaceShareUrl
} from "./spaceShared";
import styles from "./Spaces.module.css";

type AdminTab = "applications" | "roster" | "roles" | "settings";

type SpaceForm = {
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

function formFromSpace(space: Space): SpaceForm {
  return {
    name: space.name,
    tag: space.tag || "",
    description: space.description || "",
    category: space.category || "comunidad",
    visibility: space.visibility,
    join_mode: space.join_mode,
    region: space.region || "",
    min_kd: String(space.min_kd || ""),
    schedule: space.schedule || "",
    rules: space.rules || "",
    member_limit: String(space.member_limit || 150)
  };
}

function ApplicationRow({
  application,
  kind,
  busy,
  onResolve
}: {
  application: SpaceApplication;
  kind: Space["kind"];
  busy: boolean;
  onResolve: (status: "accepted" | "rejected") => void;
}) {
  return (
    <div>
      <div className={styles.applicationRow}>
        <GriidAvatar src={avatarFor(application.user)} alt="" size={40} ring="muted" online={application.user.is_online} profileId={application.user.id} />
        <span className={styles.applicationCopy}>
          <strong>{personName(application.user)}{application.user.is_verified ? <VerifiedMark size={12} /> : null}</strong>
          <small>{personHandle(application.user)} · {application.direction === "invite" ? "Invitación" : "Solicitud"} · {relative(application.created_at)}</small>
        </span>
        <GriidBadge tone={application.direction === "invite" ? "violet" : "gold"}>{application.direction === "invite" ? "Invitado" : "Aspirante"}</GriidBadge>
      </div>
      {application.message ? <p className={styles.applicationMessage}>“{application.message}”</p> : null}
      <div className={styles.applicationActions}>
        <GriidButton size="sm" variant="destructive" disabled={busy} onClick={() => onResolve("rejected")} icon={<Icon name="close" size={16} />}>Rechazar</GriidButton>
        <GriidButton size="sm" disabled={busy} loading={busy} onClick={() => onResolve("accepted")} icon={<Icon name="check" size={16} />}>Aprobar como {defaultRole(kind) === "recruit" ? "recluta" : "miembro"}</GriidButton>
      </div>
    </div>
  );
}

export function SpaceAdminPage() {
  const { id } = useParams();
  const back = useBack("/comunidad");
  const spaceId = Number(id) || 0;
  const queryClient = useQueryClient();
  const { push } = useToast();
  const [tab, setTab] = useState<AdminTab>("applications");
  const [form, setForm] = useState<SpaceForm | null>(null);
  const [saving, setSaving] = useState(false);
  const [applicationBusy, setApplicationBusy] = useState(0);
  const [memberBusy, setMemberBusy] = useState(0);
  const [inviteQuery, setInviteQuery] = useState("");
  const [inviteSubmitted, setInviteSubmitted] = useState("");
  const [inviting, setInviting] = useState(0);
  const [inviteLinkBusy, setInviteLinkBusy] = useState(false);

  const spaceQuery = useQuery({
    queryKey: ["space", spaceId],
    queryFn: () => api.space(spaceId),
    enabled: spaceId > 0,
    staleTime: 10_000,
    retry: 1
  });
  const space = spaceQuery.data?.space ?? null;
  const canManage = Boolean(space?.can_manage);
  const canAdmin = Boolean(space?.can_admin);

  const applicationsQuery = useQuery({
    queryKey: ["space", spaceId, "applications"],
    queryFn: () => api.spaceApplications(spaceId),
    enabled: spaceId > 0 && canManage,
    staleTime: 5_000,
    retry: 1
  });
  const inviteSearch = useQuery({
    queryKey: ["user-search", "space-invite", inviteSubmitted],
    queryFn: () => api.userSearch(inviteSubmitted),
    enabled: canManage && inviteSubmitted.length >= 2,
    staleTime: 30_000,
    retry: 1
  });

  useEffect(() => {
    if (space) setForm(formFromSpace(space));
  }, [space?.id]);

  const members = space?.members ?? [];
  const applications = applicationsQuery.data?.items ?? [];
  const inviteResults = useMemo(() => {
    const memberIds = new Set(members.map((member) => member.user.id));
    return (inviteSearch.data?.items ?? []).filter((person: User) => !memberIds.has(person.id));
  }, [inviteSearch.data?.items, members]);

  const refresh = async () => {
    await queryClient.invalidateQueries({ queryKey: ["space", spaceId] });
    await queryClient.invalidateQueries({ queryKey: ["spaces", "directory"] });
  };

  const resolveApplication = async (application: SpaceApplication, status: "accepted" | "rejected") => {
    if (!space || applicationBusy) return;
    setApplicationBusy(application.id);
    try {
      await api.resolveSpaceApplication(space.id, application.id, status, defaultRole(space.kind));
      await Promise.all([refresh(), queryClient.invalidateQueries({ queryKey: ["space", spaceId, "applications"] })]);
      push(status === "accepted" ? "Solicitud aprobada." : "Solicitud rechazada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo resolver la solicitud.", "error");
    } finally {
      setApplicationBusy(0);
    }
  };

  const changeRole = async (userId: number, role: string) => {
    if (!space || memberBusy) return;
    setMemberBusy(userId);
    try {
      await api.setSpaceRole(space.id, userId, role);
      await refresh();
      push("Rol actualizado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo cambiar el rol.", "error");
    } finally {
      setMemberBusy(0);
    }
  };

  const kickMember = async (userId: number, name: string) => {
    if (!space || memberBusy) return;
    if (!window.confirm(`¿Expulsar a ${name} de ${space.name}?`)) return;
    setMemberBusy(userId);
    try {
      await api.kickSpaceMember(space.id, userId);
      await refresh();
      push("Miembro expulsado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo expulsar al miembro.", "error");
    } finally {
      setMemberBusy(0);
    }
  };

  const invite = async (person: User) => {
    if (!space || inviting) return;
    setInviting(person.id);
    try {
      const result = await api.inviteToSpace(space.id, person.id);
      setInviteQuery("");
      setInviteSubmitted("");
      await queryClient.invalidateQueries({ queryKey: ["space", spaceId, "applications"] });
      push(result.already_pending ? "Ya había una invitación pendiente." : "Invitación enviada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo invitar al jugador.", "error");
    } finally {
      setInviting(0);
    }
  };

  const copyInvite = async (rotate = false) => {
    if (!space || inviteLinkBusy) return;
    if (rotate && !window.confirm("El enlace anterior dejará de funcionar. ¿Rotar el enlace de invitación?")) return;
    setInviteLinkBusy(true);
    try {
      const result = await api.spaceInviteLink(space.id, rotate);
      const url = spaceShareUrl(space, result.invite_code);
      if (navigator.share) {
        try {
          await navigator.share({ title: `Únete a ${space.name}`, text: "Entra con este enlace de invitación.", url });
          return;
        } catch {
          // Compartir cancelado o sin permiso: se ofrece copiar el enlace.
        }
      }
      if (await copyText(url)) {
        push(rotate ? "Enlace rotado y copiado." : "Enlace de invitación copiado.", "success");
      } else {
        window.prompt(rotate ? "Enlace rotado. Cópialo:" : "Copia el enlace de invitación:", url);
      }
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo generar el enlace de invitación.", "error");
    } finally {
      setInviteLinkBusy(false);
    }
  };

  const saveSettings = async () => {
    if (!space || !form || saving) return;
    setSaving(true);
    try {
      const result = await api.updateSpace(space.id, {
        name: form.name,
        tag: form.tag,
        description: form.description,
        category: form.category,
        visibility: form.visibility,
        join_mode: form.join_mode,
        region: form.region,
        min_kd: Number(form.min_kd || 0),
        schedule: form.schedule,
        rules: form.rules,
        member_limit: Number(form.member_limit || 0)
      });
      setForm(formFromSpace(result.space));
      await refresh();
      push("Ajustes guardados.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudieron guardar los ajustes.", "error");
    } finally {
      setSaving(false);
    }
  };

  const update = (key: keyof SpaceForm, value: string) => {
    setForm((current) => current ? { ...current, [key]: value } : current);
  };

  const error = spaceQuery.error ? spaceError(spaceQuery.error, "No se pudo abrir la gestión del espacio.") : "";

  if (spaceQuery.isLoading) {
    return (
      <GriidAppShell
        active="comunidad"
        headerVariant="stack"
        title="Gestión del espacio"
        onBack={back}
      >
        <div className={styles.page} data-testid="space-admin-page">
          <div className={styles.loading} aria-busy="true">
            <GriidSkeleton width="100%" height={110} />
            <GriidSkeleton width="70%" height={24} />
            <GriidSkeleton width="92%" height={80} />
          </div>
        </div>
      </GriidAppShell>
    );
  }

  if (error || !space) {
    return (
      <GriidAppShell
        active="comunidad"
        headerVariant="stack"
        title="Gestión del espacio"
        onBack={back}
      >
        <div className={styles.page} data-testid="space-admin-page">
          <ErrorState message={error || "No se pudo abrir la gestión del espacio."} onRetry={() => void spaceQuery.refetch()} />
        </div>
      </GriidAppShell>
    );
  }

  if (!canManage) {
    return (
      <GriidAppShell active="comunidad" headerVariant="hub">
        <div className={styles.page} data-testid="space-admin-page">
          <div className={styles.topbar}>
            <Link to={spacePath(space)} className={styles.back} aria-label="Volver al espacio"><Icon name="arrow_back" size={20} /></Link>
            <div className={styles.topbarTitle}><strong>Gestión</strong><small>{space.name}</small></div>
          </div>
          <EmptyState icon="lock" title="No tienes permisos de gestión" body="Solo el líder, propietario o moderadores pueden administrar este espacio." action={<Link to={spacePath(space)} className={styles.panelHint}>Volver al espacio →</Link>} />
        </div>
      </GriidAppShell>
    );
  }

  return (
    <GriidAppShell active="comunidad" headerVariant="hub">
      <div className={styles.page} data-testid="space-admin-page">
        <div className={styles.topbar}>
          <Link to={spacePath(space)} className={styles.back} aria-label="Volver al espacio"><Icon name="arrow_back" size={20} /></Link>
          <div className={styles.topbarTitle}><strong>Panel de gestión</strong><small>{space.kind_label} · {space.name}</small></div>
          <div className={styles.topbarActions}>
            <GriidBadge tone={roleTone(space.my_role)}>{space.my_role_label || "Gestión"}</GriidBadge>
            <Link to={spaceChatPath(space)} className={styles.iconButton} aria-label="Abrir chat del espacio"><Icon name="forum" size={19} /></Link>
          </div>
        </div>

        <div className={styles.adminHeader}>
          <img className={styles.spaceCardEmblem} src={space.emblem} alt="" />
          <span className={styles.adminHeaderCopy}>
            <strong>{space.name}</strong>
            <small>{space.tag ? `[${space.tag}] · ` : ""}{space.member_count}/{space.member_limit} miembros · {space.region || "Global"}</small>
          </span>
          <GriidBadge tone={space.kind === "clan" ? "gold" : "cyan"}>{space.kind_label}</GriidBadge>
        </div>

        <SpaceStats space={space} />

        <GriidTabs
          ariaLabel="Gestión del espacio"
          value={tab}
          onChange={(value) => setTab(value as AdminTab)}
          items={[
            { id: "applications", label: "Solicitudes", badge: applications.length },
            { id: "roster", label: "Roster", badge: members.length },
            { id: "roles", label: "Roles" },
            { id: "settings", label: "Ajustes" }
          ]}
          className={styles.tabs}
        />

        {tab === "applications" ? (
          <div className={styles.panel}>
            <div className={styles.panelHead}>
              <h2 className={styles.panelTitle}>Solicitudes pendientes</h2>
              <span className={styles.panelHint}>{applications.length} por revisar</span>
            </div>
            {applicationsQuery.isLoading ? <GriidSkeleton width="100%" height={86} /> : applicationsQuery.error ? (
              <ErrorState message={spaceError(applicationsQuery.error, "No se pudieron cargar las solicitudes.")} onRetry={() => void applicationsQuery.refetch()} />
            ) : applications.length ? (
              <div className={styles.memberList}>
                {applications.map((application) => (
                  <ApplicationRow
                    key={application.id}
                    application={application}
                    kind={space.kind}
                    busy={applicationBusy === application.id}
                    onResolve={(status) => void resolveApplication(application, status)}
                  />
                ))}
              </div>
            ) : (
              <EmptyState icon="how_to_reg" title="Sin solicitudes pendientes" body="Las nuevas solicitudes de ingreso aparecerán aquí." />
            )}
          </div>
        ) : null}

        {tab === "roster" ? (
          <div className={styles.panel}>
            <div className={styles.panelHead}>
              <h2 className={styles.panelTitle}>Roster</h2>
              <span className={styles.panelHint}>{members.length} integrantes</span>
            </div>
            {members.length ? (
              <div className={styles.memberList}>
                {members.map((member) => (
                  <div className={styles.memberRow} key={member.user.id}>
                    <Link to={`/u/${member.user.id}`} aria-label={`Abrir perfil de ${personName(member.user)}`}>
                      <GriidAvatar src={avatarFor(member.user)} alt="" size={38} ring={member.role === "leader" || member.role === "owner" ? "gold" : "muted"} online={member.user.is_online} />
                    </Link>
                    <span className={styles.memberCopy}>
                      <strong>{personName(member.user)}{member.user.is_verified ? <VerifiedMark size={12} /> : null}</strong>
                      <small>{personHandle(member.user)} · {member.role_label}</small>
                    </span>
                    <div className={styles.memberActions}>
                      {canAdmin && member.user.id !== space.owner_id ? (
                        <select
                          value={member.role}
                          disabled={memberBusy === member.user.id}
                          aria-label={`Rol de ${personName(member.user)}`}
                          onChange={(event) => void changeRole(member.user.id, event.target.value)}
                        >
                          {roleOptions(space.kind).map((option) => <option value={option.value} key={option.value}>{option.label}</option>)}
                        </select>
                      ) : (
                        <GriidBadge tone={roleTone(member.role)}>{member.role_label}</GriidBadge>
                      )}
                      {member.user.id !== space.owner_id ? (
                        <GriidButton
                          size="sm"
                          variant="ghost"
                          iconOnly
                          disabled={memberBusy === member.user.id}
                          aria-label={`Expulsar a ${personName(member.user)}`}
                          icon={<Icon name="person_remove" size={18} />}
                          onClick={() => void kickMember(member.user.id, personName(member.user))}
                        />
                      ) : null}
                    </div>
                  </div>
                ))}
              </div>
            ) : (
              <EmptyState icon="group" title="Roster vacío" body="Todavía no hay integrantes." />
            )}

            <div className={styles.inviteBox}>
              <div className={styles.panelHead}>
                <h3 className={styles.panelTitle}>Invitar jugador</h3>
                <span className={styles.panelHint}>La invitación llega a notificaciones</span>
              </div>
              <GriidSearchBar
                value={inviteQuery}
                onChange={setInviteQuery}
                onClear={() => { setInviteQuery(""); setInviteSubmitted(""); }}
                onSubmit={(value) => setInviteSubmitted(value.trim())}
                placeholder="Buscar jugador por nombre..."
                label="Buscar jugador para invitar"
              />
              {inviteResults.length ? (
                <div className={styles.inviteResults}>
                  {inviteResults.slice(0, 6).map((person) => (
                    <div className={styles.inviteRow} key={person.id}>
                      <GriidAvatar src={avatarFor(person)} alt="" size={32} ring="muted" online={person.is_online} profileId={person.id} />
                      <span><strong>{personName(person)}{person.is_verified ? <VerifiedMark size={12} /> : null}</strong><small>{personHandle(person)}</small></span>
                      <GriidButton size="sm" variant="outline" loading={inviting === person.id} onClick={() => void invite(person)} icon={<Icon name="person_add" size={16} />}>Invitar</GriidButton>
                    </div>
                  ))}
                </div>
              ) : inviteSubmitted.length >= 2 && !inviteSearch.isLoading ? (
                <span className={styles.panelHint}>No encontramos jugadores públicos con ese nombre.</span>
              ) : null}
            </div>

            <div className={styles.inviteBox}>
              <div className={styles.panelHead}>
                <h3 className={styles.panelTitle}>Enlace de invitación</h3>
                <span className={styles.panelHint}>Como en WhatsApp: quien tenga el enlace puede unirse</span>
              </div>
              <span className={styles.panelHint}>Compártelo por chat o redes. Puedes rotarlo si se filtró.</span>
              <div className={styles.formActions}>
                <GriidButton variant="outline" loading={inviteLinkBusy} onClick={() => void copyInvite()} icon={<Icon name="link" size={16} />}>Copiar enlace</GriidButton>
                <GriidButton variant="ghost" disabled={inviteLinkBusy} onClick={() => void copyInvite(true)} icon={<Icon name="autorenew" size={16} />}>Rotar enlace</GriidButton>
              </div>
            </div>
          </div>
        ) : null}

        {tab === "roles" ? (
          <div className={styles.panel}>
            <div className={styles.panelHead}>
              <h2 className={styles.panelTitle}>Roles y permisos</h2>
              <span className={styles.panelHint}>Según las reglas reales del backend</span>
            </div>
            <div className={styles.roleLegend}>
              {[space.kind === "clan" ? "leader" : "owner", ...roleOptions(space.kind).map((option) => option.value)].map((role) => {
                const count = members.filter((member) => member.role === role).length;
                const label = role === "leader" ? "Líder" : role === "owner" ? "Propietario" : roleOptions(space.kind).find((option) => option.value === role)?.label || role;
                return (
                  <div className={styles.roleCard} key={role}>
                    <GriidBadge tone={roleTone(role)}>{label}</GriidBadge>
                    <span className={styles.roleCardCopy}>
                      <strong>{count} {count === 1 ? "integrante" : "integrantes"}</strong>
                      <small>{roleDescription(space.kind, role)}</small>
                    </span>
                  </div>
                );
              })}
            </div>
          </div>
        ) : null}

        {tab === "settings" ? (
          <div className={styles.panel}>
            <div className={styles.panelHead}>
              <h2 className={styles.panelTitle}>Ajustes del espacio</h2>
              <span className={styles.panelHint}>Los cambios se guardan en la API real</span>
            </div>
            {form ? (
              <div className={styles.form}>
                <div className={styles.formSection}>
                  <h2>Identidad</h2>
                  <GriidInput label="Nombre" value={form.name} onChange={(event) => update("name", event.target.value)} maxLength={80} />
                  <div className={styles.fieldRow}>
                    <GriidInput label={space.kind === "clan" ? "TAG oficial" : "TAG (opcional)"} value={form.tag} onChange={(event) => update("tag", event.target.value.toUpperCase())} maxLength={8} hint={space.kind === "clan" ? "Letras y números, máximo 8." : undefined} />
                    <GriidSelect label="Categoría" value={form.category} onChange={(event) => update("category", event.target.value)} options={SPACE_CATEGORIES} />
                  </div>
                  <label className={styles.fieldLabel}>
                    <strong>Descripción</strong>
                    <textarea className={styles.textarea} value={form.description} onChange={(event) => update("description", event.target.value)} maxLength={600} />
                  </label>
                </div>

                <div className={styles.formSection}>
                  <h2>Acceso y operación</h2>
                  <div className={styles.fieldRow}>
                    <GriidSelect label="Visibilidad" value={form.visibility} onChange={(event) => update("visibility", event.target.value)} options={[{ value: "public", label: "Público" }, { value: "private", label: "Privado" }]} />
                    <GriidSelect label="Ingreso" value={form.join_mode} onChange={(event) => update("join_mode", event.target.value)} options={[{ value: "open", label: "Abierto" }, { value: "request", label: "Solicitud" }, { value: "invite", label: "Solo invitación" }]} />
                  </div>
                  <div className={styles.fieldRow}>
                    <GriidInput label="Región" value={form.region} onChange={(event) => update("region", event.target.value)} maxLength={32} />
                    <GriidInput label="K/D mínimo" type="number" min="0" step="0.1" value={form.min_kd} onChange={(event) => update("min_kd", event.target.value)} />
                  </div>
                  <div className={styles.fieldRow}>
                    <GriidInput label="Horario / actividad" value={form.schedule} onChange={(event) => update("schedule", event.target.value)} maxLength={120} />
                    <GriidInput label="Límite de miembros" type="number" min="2" max="500" value={form.member_limit} onChange={(event) => update("member_limit", event.target.value)} />
                  </div>
                  <label className={styles.fieldLabel}>
                    <strong>Reglas</strong>
                    <textarea className={styles.textarea} value={form.rules} onChange={(event) => update("rules", event.target.value)} maxLength={2000} />
                  </label>
                </div>

                <div className={styles.formActions}>
                  <GriidButton loading={saving} onClick={() => void saveSettings()} icon={<Icon name="save" size={18} />}>Guardar ajustes</GriidButton>
                  <GriidButton variant="ghost" onClick={() => setForm(formFromSpace(space))} icon={<Icon name="restart_alt" size={18} />}>Restaurar</GriidButton>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </div>
    </GriidAppShell>
  );
}
