import { useEffect, useState } from "react";
import { api, ApiError } from "../../lib/api";
import { MAX_VIDEO_SECONDS } from "../../features/media/video";
import { GriidAppShell } from "../../design-system";
import { useBack } from "../../lib/useBack";
import { PageHeader } from "../ui";

type Policy = Awaited<ReturnType<typeof api.copyrightPolicy>>;

export function RightsPage() {
  const back = useBack("/");
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [targetType, setTargetType] = useState<"post" | "story">("post");
  const [targetId, setTargetId] = useState("");
  const [name, setName] = useState("");
  const [contact, setContact] = useState("");
  const [reason, setReason] = useState("");
  const [goodFaith, setGoodFaith] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [sent, setSent] = useState<number | null>(null);

  useEffect(() => {
    void api
      .copyrightPolicy()
      .then(setPolicy)
      .catch(() => setPolicy(null));
  }, []);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    setBusy(true);
    setError("");
    setSent(null);
    try {
      const result = await api.fileCopyrightClaim({
        target_type: targetType,
        target_id: Number(targetId),
        claimant_name: name,
        claimant_contact: contact,
        reason,
        good_faith: goodFaith
      });
      setSent(result.claim.id);
      setReason("");
      setGoodFaith(false);
    } catch (failure) {
      setError(failure instanceof ApiError ? failure.message : "No se pudo enviar la reclamación.");
    } finally {
      setBusy(false);
    }
  };

  return (
    <GriidAppShell headerVariant="stack" title="Derechos de autor" onBack={back}>
      <div className="pad stack">
      <PageHeader
        eyebrow="Contenido"
        title="Derechos de autor"
        description="Cómo tratamos el video propio y su música, y cómo reclamar."
      />

      <div className="card card-pad stack">
        <strong className="small">
          Video propio de hasta {Math.round((policy?.max_clip_seconds ?? MAX_VIDEO_SECONDS) / 60)} minutos
        </strong>
        <p className="tiny muted" style={{ margin: 0 }}>
          Puedes subir un video ya editado con su audio o música incorporada. La biblioteca musical de
          GRIID es opcional: no se sustituye ni se elimina tu pista original; el audio del archivo se
          conserva.
        </p>
        <p className="tiny muted" style={{ margin: 0 }}>
          No bloqueamos un video automáticamente por contener música comercial, ni afirmamos tener
          licencia sobre la música que tú incorporaste. Lo que sí pedimos es que declares que tienes
          autorización para usarla.
        </p>
        {policy ? (
          <div className="alert" data-testid="rights-statement">
            {policy.statement}
          </div>
        ) : null}
      </div>

      <form className="card card-pad stack" onSubmit={submit}>
        <strong className="small">Presentar una reclamación</strong>
        <p className="tiny muted" style={{ margin: 0 }}>
          Una reclamación no retira el contenido por sí sola: la revisa una persona y la decisión queda
          registrada.
        </p>

        <label className="tiny">
          Tipo de contenido
          <select value={targetType} onChange={(event) => setTargetType(event.target.value as "post" | "story")}>
            <option value="post">Publicación</option>
            <option value="story">Historia</option>
          </select>
        </label>
        <label className="tiny">
          Identificador del contenido
          <input
            inputMode="numeric"
            value={targetId}
            onChange={(event) => setTargetId(event.target.value.replace(/\D/g, ""))}
            placeholder="Número que aparece en la publicación"
          />
        </label>
        <label className="tiny">
          Tu nombre
          <input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} />
        </label>
        <label className="tiny">
          Medio de contacto
          <input
            value={contact}
            onChange={(event) => setContact(event.target.value)}
            maxLength={200}
            placeholder="Correo o teléfono"
          />
        </label>
        <label className="tiny">
          Motivo
          <textarea
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            maxLength={1000}
            rows={4}
            placeholder="Qué obra se usa, dónde aparece y por qué no está autorizada."
          />
        </label>
        <label className="tiny" style={{ display: "flex", gap: 8, alignItems: "flex-start" }}>
          <input type="checkbox" checked={goodFaith} onChange={(event) => setGoodFaith(event.target.checked)} />
          Declaro que esta reclamación es de buena fe y que la información es correcta.
        </label>

        {error ? <div className="alert">{error}</div> : null}
        {sent !== null ? (
          <div className="alert" data-testid="rights-claim-sent">
            Reclamación #{sent} recibida. Estado: en revisión por una persona.
          </div>
        ) : null}

        <button type="submit" className="btn btn-primary" disabled={busy}>
          {busy ? "Enviando…" : "Enviar reclamación"}
        </button>
      </form>

      <div className="card card-pad stack">
        <strong className="small">Qué puede pasar con el contenido denunciado</strong>
        <ul className="tiny muted" style={{ margin: 0, paddingLeft: 18 }}>
          <li>Desestimar la reclamación si el uso está autorizado.</li>
          <li>Silenciar el audio del video sin borrar el contenido.</li>
          <li>Restringir la difusión mientras se revisa.</li>
          <li>Retirar el contenido, de forma reversible y auditada.</li>
        </ul>
        <p className="tiny muted" style={{ margin: 0 }}>
          Cada decisión queda en el registro de moderación con fecha, responsable y motivo.
        </p>
      </div>
      </div>
    </GriidAppShell>
  );
}
