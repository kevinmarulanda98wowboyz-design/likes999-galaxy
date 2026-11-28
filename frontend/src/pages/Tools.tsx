import { useState } from "react";
import { api } from "../lib/api";
import { useToast } from "../lib/toast";
import { Icon } from "../components/Icon";
import { Button, Card, ErrorBox, Field, Input, PageHeader, Spinner, useAsync } from "../components/UI";

export function ToolsPage() {
  const { push } = useToast();
  const { data, loading, error, reload } = useAsync(() => api.tools(), []);
  const [uid, setUid] = useState("");
  const [region, setRegion] = useState("CO");
  const [lookup, setLookup] = useState<{ status: string; detail: string; error_code: string | null; profile: Record<string, unknown> | null } | null>(null);
  const [busy, setBusy] = useState(false);
  const [nickBase, setNickBase] = useState("GRIID");
  const [nickStyle, setNickStyle] = useState("competitive");
  const [nick, setNick] = useState("");
  const [latency, setLatency] = useState<number | null>(null);

  if (loading) return <Spinner label="Cargando herramientas..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudieron cargar las herramientas."} onRetry={reload} />;

  const runUid = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setLookup(null);
    try {
      const result = await api.uid(uid.trim(), region.trim());
      setLookup(result.fetch);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo consultar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const generateNick = () => {
    const suffixes = ["FF", "X", "Pro", "Alpha", "GG", "07", "99"];
    const styles = { competitive: ["Sniper", "Rush", "Clutch", "Ace"], creative: ["Nova", "Pixel", "Vibe", "Neon"], squad: ["Squad", "Duo", "Team", "Lobby"] } as Record<string, string[]>;
    const words = styles[nickStyle] || styles.competitive;
    setNick(`${nickBase.replace(/\s+/g, "")}${words[Math.floor(Math.random() * words.length)]}${suffixes[Math.floor(Math.random() * suffixes.length)]}`);
  };

  const measure = async () => {
    const start = performance.now();
    try {
      await api.ping();
      setLatency(Math.round(performance.now() - start));
    } catch {
      push("No se pudo medir la latencia.", "error");
    }
  };

  const clearCache = async () => {
    try {
      localStorage.clear();
      sessionStorage.clear();
      if ("caches" in window) {
        const keys = await caches.keys();
        await Promise.all(keys.map((key) => caches.delete(key)));
      }
      push("Cache local borrado. La sesion se mantiene.", "success");
    } catch {
      push("El navegador no permitio borrar el cache.", "error");
    }
  };

  return (
    <div>
      <PageHeader eyebrow="Herramientas" title="Utilidades del jugador" description="Consulta UID, genera nicks y mide el servidor. Lo que no depende de un proveedor externo se ejecuta localmente." />
      <div className="tools-grid">
        <Card className="tool-card">
          <div className="tool-head"><span className="tool-icon"><Icon name="search" size={22} /></span><div><h3>Consultar UID</h3><p>Perfil publico de Free Fire con la fuente configurada.</p></div></div>
          <form className="stack" onSubmit={runUid}>
            <div className="form-grid"><Field label="UID"><Input value={uid} onChange={(event) => setUid(event.target.value)} placeholder="123456789" maxLength={12} /></Field><Field label="Region"><Input value={region} onChange={(event) => setRegion(event.target.value.toUpperCase())} maxLength={4} /></Field></div>
            <Button type="submit" loading={busy} disabled={!uid.trim()}>Consultar</Button>
          </form>
          {lookup ? (
            <div className="tool-result">
              <span className={`status-pill ${lookup.status === "ok" ? "ok" : "off"}`}><span /> {lookup.status}</span>
              <p>{lookup.detail || lookup.error_code || "Sin detalle."}</p>
              {lookup.profile ? <pre>{JSON.stringify(lookup.profile, null, 2)}</pre> : null}
            </div>
          ) : null}
        </Card>

        <Card className="tool-card">
          <div className="tool-head"><span className="tool-icon"><Icon name="sparkles" size={22} /></span><div><h3>Generador de nicks</h3><p>Combinaciones listas para tu proximo nombre.</p></div></div>
          <div className="stack">
            <Field label="Base"><Input value={nickBase} onChange={(event) => setNickBase(event.target.value)} maxLength={16} /></Field>
            <Field label="Estilo"><select className="input select" value={nickStyle} onChange={(event) => setNickStyle(event.target.value)}><option value="competitive">Competitivo</option><option value="creative">Creativo</option><option value="squad">Escuadra</option></select></Field>
            <Button variant="secondary" onClick={generateNick}>Generar nick</Button>
            {nick ? <div className="nick-result"><span>{nick}</span><button type="button" className="icon-btn" onClick={() => void navigator.clipboard.writeText(nick).then(() => push("Nick copiado.", "success"))}><Icon name="share" size={17} /></button></div> : null}
          </div>
        </Card>

        <Card className="tool-card">
          <div className="tool-head"><span className="tool-icon"><Icon name="zap" size={22} /></span><div><h3>Latencia del servidor</h3><p>Tiempo de respuesta de GRIID, no ping del juego.</p></div></div>
          <div className="latency-box"><strong>{latency === null ? "--" : latency}</strong><span>ms</span></div>
          <Button variant="secondary" onClick={() => void measure()}>Medir ahora</Button>
        </Card>

        <Card className="tool-card">
          <div className="tool-head"><span className="tool-icon"><Icon name="settings" size={22} /></span><div><h3>Limpiar cache local</h3><p>Borra datos temporales sin cerrar tu sesion.</p></div></div>
          <p className="muted small">Util si la interfaz se ve desactualizada despues de un despliegue.</p>
          <Button variant="danger" onClick={() => void clearCache()}>Limpiar cache</Button>
        </Card>
      </div>
    </div>
  );
}
