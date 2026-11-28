import { useEffect, useState } from "react";
import { api } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Avatar, Button, Card, ErrorBox, Field, Input, PageHeader, Select, Spinner, Tabs, Textarea, useAsync } from "../components/UI";

type Tab = "profile" | "player" | "privacy" | "security";

export function SettingsPage() {
  const { user, refresh } = useSession();
  const { push } = useToast();
  const options = useAsync(() => api.accountOptions(), []);
  const [tab, setTab] = useState<Tab>("profile");
  const [form, setForm] = useState({ display_name: "", bio: "", avatar: "", cover: "", frame: "", country: "", play_style: "", main_mode: "", squad: "", game_uid: "" });
  const [privateProfile, setPrivateProfile] = useState(false);
  const [saving, setSaving] = useState(false);
  const [passwords, setPasswords] = useState({ current_password: "", new_password: "" });

  useEffect(() => {
    if (!user) return;
    setForm({
      display_name: user.display_name || "",
      bio: user.bio || "",
      avatar: user.avatar || "",
      cover: user.cover || "",
      frame: user.frame || "",
      country: user.country || "",
      play_style: user.play_style || "",
      main_mode: user.main_mode || "",
      squad: user.squad || "",
      game_uid: user.game_uid || ""
    });
    setPrivateProfile(Boolean(user.is_private));
  }, [user]);

  if (!user) return null;
  if (options.loading) return <Spinner label="Cargando opciones..." />;
  if (options.error || !options.data) return <ErrorBox message={options.error || "No se pudieron cargar las opciones."} onRetry={options.reload} />;

  const update = (key: keyof typeof form, value: string) => setForm((current) => ({ ...current, [key]: value }));

  const save = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await api.updateAccount({ ...form, is_private: privateProfile });
      await refresh();
      push("Perfil actualizado.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo guardar.", "error");
    } finally {
      setSaving(false);
    }
  };

  const savePassword = async (event: React.FormEvent) => {
    event.preventDefault();
    setSaving(true);
    try {
      await api.changePassword(passwords);
      setPasswords({ current_password: "", new_password: "" });
      push("Contrasena actualizada.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo cambiar la contrasena.", "error");
    } finally {
      setSaving(false);
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Cuenta" title="Ajustes de identidad" description="Lo que cambias aca se refleja en tu perfil publico y en toda la comunidad." />
      <Tabs value={tab} onChange={setTab} items={[{ value: "profile", label: "Perfil" }, { value: "player", label: "Jugador" }, { value: "privacy", label: "Privacidad" }, { value: "security", label: "Seguridad" }]} />
      <div className="settings-layout">
        <Card className="settings-preview">
          <span className="eyebrow">Vista previa</span>
          <Avatar user={{ ...user, ...form }} size={96} />
          <h2>{form.display_name || user.display_name}</h2>
          <p>{form.bio || "Tu descripcion aparecera aca."}</p>
          <div className="profile-meta"><span>{form.country || "LATAM"}</span><span>{form.main_mode || "Battle Royale"}</span><span>{form.squad || "Sin escuadra"}</span></div>
        </Card>

        <Card className="settings-form">
          {tab === "profile" ? (
            <form className="stack" onSubmit={save}>
              <Field label="Nombre publico"><Input value={form.display_name} onChange={(event) => update("display_name", event.target.value)} maxLength={40} /></Field>
              <Field label="Descripcion" hint="Maximo 280 caracteres. La moderacion revisa el texto."><Textarea value={form.bio} onChange={(event) => update("bio", event.target.value)} maxLength={280} rows={4} /></Field>
              <div className="form-grid">
                <Field label="Avatar"><Select value={form.avatar} onChange={(event) => update("avatar", event.target.value)}><option value="">Predeterminado</option>{options.data.avatars.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}</Select></Field>
                <Field label="Marco"><Select value={form.frame} onChange={(event) => update("frame", event.target.value)}><option value="">Sin marco</option>{options.data.frames.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}</Select></Field>
              </div>
              <Field label="Portada"><Select value={form.cover} onChange={(event) => update("cover", event.target.value)}><option value="">Predeterminada</option>{options.data.covers.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}</Select></Field>
              <Button type="submit" loading={saving}>Guardar perfil</Button>
            </form>
          ) : null}

          {tab === "player" ? (
            <form className="stack" onSubmit={save}>
              <div className="form-grid">
                <Field label="Pais"><Select value={form.country} onChange={(event) => update("country", event.target.value)}><option value="">Sin declarar</option>{options.data.countries.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}</Select></Field>
                <Field label="Estilo de juego"><Select value={form.play_style} onChange={(event) => update("play_style", event.target.value)}><option value="">Sin declarar</option>{options.data.play_styles.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}</Select></Field>
              </div>
              <div className="form-grid">
                <Field label="Modo principal"><Select value={form.main_mode} onChange={(event) => update("main_mode", event.target.value)}><option value="">Sin declarar</option>{options.data.main_modes.map((item) => <option value={item.key} key={item.key}>{item.label}</option>)}</Select></Field>
                <Field label="Escuadra"><Input value={form.squad} onChange={(event) => update("squad", event.target.value)} maxLength={40} placeholder="Nombre de tu equipo" /></Field>
              </div>
              <Field label="UID de Free Fire" hint="Solo se usa para mostrar tu ficha; no se inventa ningun dato."><Input value={form.game_uid} onChange={(event) => update("game_uid", event.target.value)} maxLength={12} placeholder="123456789" /></Field>
              <Button type="submit" loading={saving}>Guardar ficha</Button>
            </form>
          ) : null}

          {tab === "privacy" ? (
            <form className="stack" onSubmit={save}>
              <div className="toggle-row">
                <div><strong>Perfil privado</strong><p className="muted small">Oculta tus publicaciones e historias a quien no te sigue. Tu nombre y avatar siguen visibles.</p></div>
                <button type="button" className={`switch ${privateProfile ? "on" : ""}`} onClick={() => setPrivateProfile((value) => !value)} aria-pressed={privateProfile}><span /></button>
              </div>
              <div className="info-box"><Icon name="shield" size={18} /><p>Los reportes de moderacion se revisan desde la consola. Tu cuenta no se borra por un reporte automatico.</p></div>
              <Button type="submit" loading={saving}>Guardar privacidad</Button>
            </form>
          ) : null}

          {tab === "security" ? (
            <form className="stack" onSubmit={savePassword}>
              <Field label="Contrasena actual"><Input type="password" value={passwords.current_password} onChange={(event) => setPasswords((current) => ({ ...current, current_password: event.target.value }))} autoComplete="current-password" /></Field>
              <Field label="Contrasena nueva" hint="Minimo 8 caracteres."><Input type="password" value={passwords.new_password} onChange={(event) => setPasswords((current) => ({ ...current, new_password: event.target.value }))} autoComplete="new-password" /></Field>
              <Button type="submit" loading={saving}>Cambiar contrasena</Button>
              <div className="info-box"><Icon name="lock" size={18} /><p>Si no recuerdas tu contrasena, cierra sesion y usa el acceso con Google cuando este configurado.</p></div>
            </form>
          ) : null}
        </Card>
      </div>
    </div>
  );
}
