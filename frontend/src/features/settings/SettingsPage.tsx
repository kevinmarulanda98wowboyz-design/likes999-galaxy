import { useEffect, useState, type ReactNode } from "react";
import { Link, useLocation, useNavigate } from "react-router-dom";
import { api, avatarFor } from "../../lib/api";
import { useSession } from "../../lib/session";
import { useTheme, type ThemePreference } from "../../lib/theme";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidButton
} from "../../design-system";
import styles from "./Settings.module.css";

const THEMES: Array<{ id: ThemePreference; label: string; body: string; icon: string }> = [
  { id: "dark", label: "Oscuro", body: "Identidad GRIID", icon: "dark_mode" },
  { id: "light", label: "Claro", body: "Limpio y luminoso", icon: "light_mode" },
  { id: "system", label: "Sistema", body: "Sigue al dispositivo", icon: "brightness_auto" }
];

type RowProps = {
  icon: string;
  title: string;
  body: string;
  to?: string;
  onClick?: () => void;
  trailing?: ReactNode;
  danger?: boolean;
};

function SettingsRow({ icon, title, body, to, onClick, trailing, danger = false }: RowProps) {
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

export function SettingsPage() {
  const { user, refresh, logout } = useSession();
  const { preference, theme, setPreference } = useTheme();
  const { push } = useToast();
  const navigate = useNavigate();
  const location = useLocation();
  const [privateBusy, setPrivateBusy] = useState(false);
  const [passwordBusy, setPasswordBusy] = useState(false);
  const [passwordError, setPasswordError] = useState("");
  const [passwordOk, setPasswordOk] = useState(false);
  const [passwords, setPasswords] = useState({ current: "", next: "", confirm: "" });

  useEffect(() => {
    const section = location.pathname.split("/").filter(Boolean).pop() || "";
    if (!section || section === "ajustes") return;
    const node = document.getElementById(section);
    if (node) node.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [location.pathname]);

  if (!user) return null;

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

  const changePassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setPasswordError("");
    setPasswordOk(false);
    if (passwords.next !== passwords.confirm) {
      setPasswordError("La confirmación no coincide con la nueva contraseña.");
      return;
    }
    setPasswordBusy(true);
    try {
      await api.changePassword({ current_password: passwords.current, new_password: passwords.next });
      setPasswords({ current: "", next: "", confirm: "" });
      setPasswordOk(true);
      push("Contraseña actualizada.", "success");
    } catch (reason) {
      setPasswordError(reason instanceof Error ? reason.message : "No se pudo cambiar la contraseña.");
    } finally {
      setPasswordBusy(false);
    }
  };

  const closeSession = async () => {
    await logout();
    navigate("/entrar", { replace: true });
  };

  const balance = user.credits_balance ?? 0;

  return (
    <GriidAppShell headerVariant="hub">
      <div className={styles.page} data-testid="settings-page">
        <div className={styles.subbar}>
          <Link to={`/u/${user.id}`} className={styles.back} aria-label="Volver al perfil">
            <Icon name="arrow_back" size={20} />
          </Link>
          <div className={styles.subbarCopy}>
            <strong>Ajustes</strong>
            <span>Cuenta, privacidad y servicios</span>
          </div>
          <GriidBadge tone="gold">GRIID 2.0</GriidBadge>
        </div>

        <div className={styles.identity}>
          <GriidAvatar src={avatarFor(user)} alt={`Avatar de ${user.display_name}`} size={64} ring={user.is_verified ? "gold" : "muted"} />
          <div className={styles.identityCopy}>
            <strong>{user.display_name}{user.is_verified ? <Icon name="verified" size={16} filled className={styles.verified} /> : null}</strong>
            <span>@{user.handle || user.id} · {user.email || "Cuenta GRIID"}</span>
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
          <form className={styles.passwordForm} onSubmit={changePassword}>
            <div className={styles.passwordHead}>
              <span className={styles.rowIcon}><Icon name="key" size={20} /></span>
              <span className={styles.rowCopy}>
                <strong>Cambiar contraseña</strong>
                <small>La sesión actual seguirá activa después del cambio.</small>
              </span>
            </div>
            <label className={styles.field}>
              <span>Contraseña actual</span>
              <input
                type="password"
                autoComplete="current-password"
                value={passwords.current}
                onChange={(event) => setPasswords((current) => ({ ...current, current: event.target.value }))}
                required
              />
            </label>
            <label className={styles.field}>
              <span>Nueva contraseña</span>
              <input
                type="password"
                autoComplete="new-password"
                value={passwords.next}
                onChange={(event) => setPasswords((current) => ({ ...current, next: event.target.value }))}
                minLength={8}
                required
              />
            </label>
            <label className={styles.field}>
              <span>Confirmar nueva contraseña</span>
              <input
                type="password"
                autoComplete="new-password"
                value={passwords.confirm}
                onChange={(event) => setPasswords((current) => ({ ...current, confirm: event.target.value }))}
                minLength={8}
                required
              />
            </label>
            {passwordError ? <p className={styles.formError} role="alert">{passwordError}</p> : null}
            {passwordOk ? <p className={styles.formOk} role="status">Contraseña actualizada correctamente.</p> : null}
            <GriidButton type="submit" loading={passwordBusy} fullWidth>Guardar nueva contraseña</GriidButton>
          </form>
          <div className={styles.note}>
            <Icon name="info" size={18} />
            <span>El backend solo expone la sesión firmada de este navegador. No hay listado ni revocación de otras sesiones desde la API actual.</span>
          </div>
        </Section>

        <Section id="notificaciones" title="Notificaciones">
          <SettingsRow
            icon="notifications"
            title="Centro de notificaciones"
            body="Alertas reales de actividad, torneos y mensajes."
            to="/notificaciones"
          />
          <div className={styles.note}>
            <Icon name="info" size={18} />
            <span>Las preferencias por tipo de alerta todavía no tienen endpoint. No mostramos interruptores que no guarden nada.</span>
          </div>
        </Section>

        <Section id="apariencia" title="Apariencia">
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
        </Section>

        <Section id="verificacion" title="Cuenta verificada">
          <div className={styles.row}>
            <span className={styles.rowIcon}><Icon name="verified_user" size={20} /></span>
            <span className={styles.rowCopy}>
              <strong>{user.is_verified ? "Cuenta verificada" : "Cuenta sin verificación"}</strong>
              <small>{user.is_verified ? "Tu cuenta ya muestra el sello de GRIID." : "La verificación la concede el equipo de GRIID desde administración."}</small>
            </span>
            <GriidBadge tone={user.is_verified ? "gold" : "neutral"}>{user.is_verified ? "Activa" : "Pendiente"}</GriidBadge>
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
