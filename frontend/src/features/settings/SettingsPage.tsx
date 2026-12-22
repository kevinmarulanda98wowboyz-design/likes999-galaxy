import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, avatarFor, BACKEND_ORIGIN, NATIVE_APP, publicUrl, type ReferralStats } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useBack } from "../../lib/useBack";
import { useTheme, type DensityPreference, type ThemePreference } from "../../lib/theme";
import { useToast } from "../../lib/toast";
import { playMessageSound } from "../../lib/messageSound";
import { disablePush, enablePush, getPushState, type PushState } from "../../lib/push";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge
} from "../../design-system";
import styles from "./Settings.module.css";

const THEMES: Array<{ id: ThemePreference; label: string; body: string; icon: string }> = [
  { id: "dark", label: "Oscuro", body: "Identidad GRIID", icon: "dark_mode" },
  { id: "light", label: "Claro", body: "Limpio y luminoso", icon: "light_mode" },
  { id: "system", label: "Sistema", body: "Sigue al dispositivo", icon: "brightness_auto" }
];

const DENSITIES: Array<{ id: DensityPreference; label: string; body: string; icon: string }> = [
  { id: "comfortable", label: "Cómoda", body: "48 / 52 px", icon: "density_medium" },
  { id: "compact", label: "Compacta", body: "44 / 48 px", icon: "density_small" }
];

type RowProps = {
  icon: string;
  title: string;
  body: string;
  to?: string;
  onClick?: () => void;
  trailing?: ReactNode;
  danger?: boolean;
  disabled?: boolean;
};

function SettingsRow({ icon, title, body, to, onClick, trailing, danger = false, disabled = false }: RowProps) {
  const content = (
    <>
      <span className={`${styles.rowIcon} ${danger ? styles.rowIconDanger : ""}`.trim()}>
        <Icon name={icon} size={20} />
      </span>
      <span className={styles.rowCopy}>
        <strong>{title}</strong>
        <small>{body}</small>
      </span>
      {trailing ?? <Icon name="chevron_right" size={18} className={styles.rowArrow} />}
    </>
  );

  if (to) {
    return <Link to={to} className={styles.row}>{content}</Link>;
  }
  if (disabled) {
    return <div className={`${styles.row} ${styles.rowDisabled}`.trim()}>{content}</div>;
  }
  return (
    <button type="button" className={styles.row} onClick={onClick}>
      {content}
    </button>
  );
}

function Section({ id, title, children }: { id: string; title: string; children: ReactNode }) {
  return (
    <section id={id} className={styles.section} aria-labelledby={`${id}-title`}>
      <h2 id={`${id}-title`} className={styles.sectionTitle}>{title}</h2>
      <div className={styles.group}>{children}</div>
    </section>
  );
}

function pushBody(state: PushState | null, busy: boolean): string {
  if (busy) return "Activando el permiso de este dispositivo…";
  if (!state) return "Comprobando el permiso de este dispositivo…";
  if (NATIVE_APP) {
    if (state.permission === "denied") return "Permiso bloqueado. Actívalo en los ajustes de Android > GRIID > Notificaciones.";
    if (state.permission === "granted") {
      return state.remote
        ? "Permiso concedido. Push remoto activo, incluso con la app cerrada."
        : "Avisos locales activos. Para la app cerrada falta configurar Firebase.";
    }
    return "Toca para pedir permiso de notificaciones y sonido.";
  }
  if (!state.supported) return "Este navegador no admite notificaciones push.";
  if (state.permission === "denied") return "El permiso está bloqueado. Actívalo en los ajustes del navegador.";
  if (!state.serverEnabled) return "El servidor aún no tiene las claves de push configuradas.";
  if (state.subscribed) return "Activadas en este dispositivo. Toca para desactivarlas.";
  return "Toca para activar avisos con sonido en este dispositivo.";
}

export function SettingsPage() {
  const { user, refresh, logout } = useSession();
  const { preference, theme, setPreference, density, setDensity } = useTheme();
  const { push } = useToast();
  const navigate = useNavigate();
  const back = useBack(user ? `/u/${user.id}` : "/");
  const location = useLocation();
  const [privateBusy, setPrivateBusy] = useState(false);
  const [referral, setReferral] = useState<ReferralStats | null>(null);
  const [referralError, setReferralError] = useState(false);
  const [pushState, setPushState] = useState<PushState | null>(null);
  const [pushBusy, setPushBusy] = useState(false);
  const [soundOn, setSoundOn] = useState(() => {
    try {
      return localStorage.getItem("griid.notify.sound") !== "off";
    } catch {
      return true;
    }
  });

  useEffect(() => {
    if (!user) return;
    let alive = true;
    void getPushState()
      .then((state) => {
        if (alive) setPushState(state);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, [user?.id]);

  useEffect(() => {
    const section = location.pathname.split("/").filter(Boolean).pop() || "";
    if (!section || section === "ajustes") return;
    const node = document.getElementById(section);
    if (node) node.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [location.pathname]);

  useEffect(() => {
    if (!user) return;
    let active = true;
    setReferralError(false);
    api.referrals()
      .then((data) => {
        if (active) setReferral(data);
      })
      .catch(() => {
        if (active) setReferralError(true);
      });
    return () => {
      active = false;
    };
  }, [user?.id]);

  if (!user) return null;

  const referralLink = referral ? publicUrl(`/r/${encodeURIComponent(referral.code)}`) : "";

  const copyReferral = async () => {
    if (!referralLink) return;
    try {
      await navigator.clipboard.writeText(referralLink);
      push("Enlace de invitación copiado.", "success");
    } catch {
      push("No se pudo copiar el enlace. Selecciónalo y cópialo a mano.", "error");
    }
  };

  const shareReferral = async () => {
    if (!referralLink) return;
    if (navigator.share) {
      try {
        await navigator.share({ title: "GRIID", text: "Únete a GRIID y juega con ventaja.", url: referralLink });
        return;
      } catch {
        return;
      }
    }
    await copyReferral();
  };

  const togglePrivate = async () => {
    setPrivateBusy(true);
    try {
      await api.updateAccount({ is_private: !user.is_private });
      await refresh();
      push(user.is_private ? "Tu perfil ahora es público." : "Tu perfil ahora es privado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo cambiar la privacidad.", "error");
    } finally {
      setPrivateBusy(false);
    }
  };

  const togglePush = async (enable: boolean) => {
    setPushBusy(true);
    try {
      if (enable) {
        const result = await enablePush();
        setPushState(result.state);
        push(result.message, result.ok ? "success" : "error");
      } else {
        await disablePush();
        setPushState(await getPushState());
        push("Notificaciones desactivadas en este dispositivo.", "success");
      }
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo cambiar el permiso.", "error");
    } finally {
      setPushBusy(false);
    }
  };

  const closeSession = async () => {
    await logout();
    navigate("/entrar", { replace: true });
  };

  const balance = user.credits_balance ?? 0;

  return (
    <GriidAppShell showHeader={false}>
      <div className={styles.page} data-testid="settings-page">
        <div className={styles.subbar}>
          <button type="button" className={styles.back} onClick={back} aria-label="Volver">
            <Icon name="arrow_back" size={20} />
          </button>
          <div className={styles.subbarCopy}>
            <strong>Ajustes</strong>
            <span>Cuenta, privacidad y servicios</span>
          </div>
          <GriidBadge tone="gold">GRIID 2.0</GriidBadge>
        </div>

        <div className={styles.identity}>
          <GriidAvatar src={avatarFor(user)} alt={`Avatar de ${user.display_name}`} size={64} ring={user.is_verified ? "gold" : "muted"} online={user.is_online} profileId={user.id} frame={user.frame} />
          <div className={styles.identityCopy}>
            <strong>{user.display_name}{user.is_verified ? <Icon name="verified" size={16} filled className={styles.verified} /> : null}</strong>
            <span className={styles.identityHandle}>@{user.handle || user.id}</span>
            <span className={styles.identityEmail}>{user.email || "Cuenta GRIID"}</span>
          </div>
          <div className={styles.balance}>
            <Icon name="monetization_on" size={16} filled />
            <span>{balance.toLocaleString("es-CO")} G</span>
            <small>G Coins</small>
          </div>
        </div>

        <Section id="cuenta" title="Cuenta">
          <SettingsRow
            icon="edit"
            title="Editar perfil"
            body="Nombre público, biografía, avatar, portada y ficha gamer."
            to="/cuenta/editar"
          />
          <SettingsRow
            icon="alternate_email"
            title="Correo de la cuenta"
            body={user.email || "Sin correo asociado"}
            trailing={<span className={styles.readOnly}>Solo lectura</span>}
          />
          <SettingsRow
            icon="logout"
            title="Cerrar sesión"
            body="Desconectar este dispositivo de GRIID."
            onClick={() => void closeSession()}
            danger
          />
        </Section>

        <Section id="referidos" title="Invita y gana">
          {referral ? (
            <div className={styles.referralCard}>
              <div className={styles.referralHead}>
                <span>
                  <strong>Tu código</strong>
                  <small>El invitado recibe el bono al registrarse. Tú cobras cuando hace su primera interacción real.</small>
                </span>
                <code className={styles.referralCode}>{referral.code}</code>
              </div>
              <div className={styles.referralStats}>
                <div><strong>{referral.invited}</strong><span>Invitados</span></div>
                <div><strong>{referral.pending}</strong><span>Pendientes</span></div>
                <div><strong>{referral.activated}</strong><span>Activados</span></div>
                <div><strong>{referral.earned.toLocaleString("es-CO")} G</strong><span>Ganado</span></div>
              </div>
              <div className={styles.referralLink}>
                <code>{referralLink}</code>
                <button type="button" onClick={() => void copyReferral()} className={styles.referralButton}>Copiar</button>
                <button type="button" onClick={() => void shareReferral()} className={styles.referralButton}>Compartir</button>
              </div>
            </div>
          ) : (
            <div className={styles.note}>
              <Icon name={referralError ? "life" : "info"} size={18} />
              <span>{referralError ? "No se pudo cargar tu panel de referidos. Recarga la página." : "Cargando tu código de referido…"}</span>
            </div>
          )}
        </Section>

        <Section id="privacidad" title="Privacidad">
          <div className={styles.row}>
            <span className={styles.rowIcon}><Icon name="lock" size={20} /></span>
            <span className={styles.rowCopy}>
              <strong>Perfil privado</strong>
              <small>Solo tus seguidores y tú podrán ver tus publicaciones y tu ficha.</small>
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={Boolean(user.is_private)}
              aria-label="Perfil privado"
              className={`${styles.switch} ${user.is_private ? styles.switchOn : ""}`.trim()}
              onClick={() => void togglePrivate()}
              disabled={privateBusy}
            >
              <span />
            </button>
          </div>
        </Section>

        <Section id="seguridad" title="Seguridad">
          <SettingsRow
            icon="key"
            title="Cambiar contraseña"
            body="Actualiza tu contraseña con verificación de la contraseña actual."
            to="/ajustes/seguridad/contrasena"
          />
          <div className={styles.note}>
            <Icon name="info" size={18} />
            <span>El backend solo expone la sesión firmada de este navegador. No hay listado ni revocación de otras sesiones desde la API actual.</span>
          </div>
        </Section>

        <Section id="app-android" title="Aplicación Android">
          <SettingsRow
            icon="smartphone"
            title="Descargar GRIID para Android"
            body="Instala el APK oficial. La app carga la web actualizada y avisa cuando hay una versión nueva."
            onClick={() => window.open(`${NATIVE_APP ? BACKEND_ORIGIN : ""}/v2/downloads/griid.apk`, "_blank", "noopener,noreferrer")}
          />
        </Section>

        <Section id="notificaciones" title="Notificaciones">
          <SettingsRow
            icon="notifications"
            title="Centro de notificaciones"
            body="Alertas reales de actividad y mensajes."
            to="/notificaciones"
          />
          <div className={styles.row}>
            <span className={styles.rowIcon}>
              <Icon name="volume_up" size={20} />
            </span>
            <span className={styles.rowCopy}>
              <strong>Sonido de notificaciones</strong>
              <small>Suena al llegar mensajes, seguidores, publicaciones y avisos.</small>
            </span>
            <button
              type="button"
              role="switch"
              aria-checked={soundOn}
              aria-label="Sonido de notificaciones"
              className={`${styles.switch} ${soundOn ? styles.switchOn : ""}`.trim()}
              onClick={() => {
                const next = !soundOn;
                setSoundOn(next);
                try {
                  localStorage.setItem("griid.notify.sound", next ? "on" : "off");
                } catch {
                  // El navegador puede bloquear el almacenamiento.
                }
                if (next) playMessageSound("notification");
              }}
            >
              <span />
            </button>
          </div>
          <SettingsRow
            icon="notifications_active"
            title="Notificaciones del sistema"
            body={pushBody(pushState, pushBusy)}
            onClick={
              pushBusy || !pushState?.supported || pushState.permission === "denied"
                ? undefined
                : pushState.subscribed
                  ? () => void togglePush(false)
                  : pushState.serverEnabled
                    ? () => void togglePush(true)
                    : undefined
            }
            disabled={
              pushBusy ||
              !pushState?.supported ||
              pushState.permission === "denied" ||
              (!pushState.subscribed && !pushState.serverEnabled)
            }
            trailing={pushBusy ? <Icon name="hourglass_top" size={18} /> : undefined}
          />
          <div className={styles.note}>
            <Icon name="info" size={18} />
            <span>
              En Android, GRIID pide el permiso al abrir y muestra avisos locales con sonido.
              {pushState?.remote
                ? " El servidor ya puede entregar avisos con la app completamente cerrada."
                : " Para avisos con la app completamente cerrada falta configurar Firebase en el servidor y en la APK."}
            </span>
          </div>
        </Section>

        <Section id="apariencia" title="Apariencia">
          <SettingsRow
            icon="star"
            title="Marco de perfil"
            body={user.is_verified ? "Elige entre los marcos premium disponibles." : "Los marcos premium se activan con la verificación de cuenta."}
            to="/cuenta/editar"
          />
          <div className={styles.themePicker} role="radiogroup" aria-label="Tema de la interfaz">
            {THEMES.map((item) => {
              const selected = preference === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  className={`${styles.themeOption} ${selected ? styles.themeOptionActive : ""}`.trim()}
                  onClick={() => setPreference(item.id)}
                >
                  <Icon name={item.icon} size={22} filled={selected} />
                  <strong>{item.label}</strong>
                  <small>{item.body}</small>
                </button>
              );
            })}
          </div>
          <div className={styles.note}>
            <Icon name="info" size={18} />
            <span>
              El tema se guarda en este dispositivo. Ahora se muestra en modo {theme === "light" ? "claro" : "oscuro"}
              {preference === "system" ? " según la preferencia del sistema." : "."}
            </span>
          </div>
          <div className={styles.themePicker} role="radiogroup" aria-label="Densidad de la interfaz">
            {DENSITIES.map((item) => {
              const selected = density === item.id;
              return (
                <button
                  key={item.id}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  className={`${styles.themeOption} ${selected ? styles.themeOptionActive : ""}`.trim()}
                  onClick={() => setDensity(item.id)}
                >
                  <Icon name={item.icon} size={22} filled={selected} />
                  <strong>{item.label}</strong>
                  <small>{item.body}</small>
                </button>
              );
            })}
          </div>
          <div className={styles.note}>
            <Icon name="info" size={18} />
            <span>La densidad mueve la cabecera y la barra inferior. Se guarda en este dispositivo.</span>
          </div>
        </Section>

        <Section id="verificacion" title="Cuenta verificada">
          <div className={styles.row}>
            <span className={styles.rowIcon}><Icon name="verified_user" size={20} /></span>
            <span className={styles.rowCopy}>
              <strong>{user.is_verified ? "Cuenta verificada" : "Cuenta sin verificación"}</strong>
              <small>{user.is_verified ? "Tu cuenta ya muestra el sello de GRIID." : "La verificación la concede el equipo de GRIID desde administración."}</small>
            </span>
            <GriidBadge tone={user.is_verified ? "blue" : "neutral"}>{user.is_verified ? "Activa" : "Pendiente"}</GriidBadge>
          </div>
        </Section>

        <Section id="potenciar" title="Potenciar cuenta">
          <SettingsRow
            icon="rocket_launch"
            title="Potenciar cuenta"
            body="Acelerador de rango y sincronización competitiva."
            to="/perfil/potenciador"
          />
        </Section>

        <Section id="servicios" title="VIP y servicios">
          <SettingsRow icon="workspace_premium" title="Planes VIP" body="Beneficios y cuotas reales de los planes GRIID." to="/planes/vip" />
          <SettingsRow icon="favorite" title="Servicios de Likes" body="Portal de solicitudes y capacidad incluida en cada plan." to="/servicios/likes" />
          <SettingsRow icon="vpn_key" title="API Reventa" body="Licencia, claves, pedidos y consumo para revendedores." to="/api-reventa" />
        </Section>

        <Section id="ayuda" title="Ayuda y soporte">
          <SettingsRow icon="support_agent" title="Soporte GRIID" body="Tickets y canales de atención." to="/soporte" />
          <SettingsRow icon="handyman" title="Herramientas" body="Catálogo de utilidades del jugador." to="/herramientas" />
        </Section>

        <footer className={styles.footer}>
          <span>GRIID.online</span>
          <small>Tu comunidad Free Fire oficial · Ajustes de cuenta</small>
        </footer>
      </div>
    </GriidAppShell>
  );
}
