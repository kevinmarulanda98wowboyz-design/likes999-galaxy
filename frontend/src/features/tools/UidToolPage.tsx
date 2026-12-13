import { useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { useToast } from "../../lib/toast";
import { Icon } from "../../components/foundation/Icon";
import {
  GriidAppShell,
  GriidBadge,
  GriidButton,
  GriidCard,
  GriidInput,
  GriidSelect
} from "../../design-system";
import styles from "./Tools.module.css";
import {
  copyText,
  errorMessage,
  fieldAvailable,
  fieldNote,
  fieldText,
  initials,
  type UidLookup,
  type UidProfile
} from "./utils";

const REGIONS = [
  { value: "", label: "Automática" },
  { value: "LATAM", label: "LATAM" },
  { value: "EEUU", label: "EE. UU." },
  { value: "SAC", label: "SAC (Sur)" }
];

const RECENT_KEY = "griid.tools.uid.recent";

type RecentQuery = { uid: string; region: string; nickname: string };

function readRecent(): RecentQuery[] {
  try {
    const raw = window.localStorage.getItem(RECENT_KEY);
    const parsed = raw ? (JSON.parse(raw) as RecentQuery[]) : [];
    return Array.isArray(parsed) ? parsed.slice(0, 5) : [];
  } catch {
    return [];
  }
}

function saveRecent(items: RecentQuery[]) {
  try {
    window.localStorage.setItem(RECENT_KEY, JSON.stringify(items.slice(0, 5)));
  } catch {
    // El navegador puede bloquear el almacenamiento; la consulta sigue funcionando.
  }
}

function Metric({
  label,
  value,
  note
}: {
  label: string;
  value: string;
  note?: string;
}) {
  return (
    <div className={styles.metric}>
      <span>{label}</span>
      <strong>{value}</strong>
      {note ? <small>{note}</small> : null}
    </div>
  );
}

function ProfileCard({ profile, fetchInfo }: { profile: UidProfile; fetchInfo: UidLookup["fetch"] }) {
  const nickname = fieldText(profile, "basic", "nickname");
  const level = fieldText(profile, "basic", "level");
  const likes = fieldText(profile, "basic", "likes");
  const region = fieldText(profile, "basic", "region");
  const clan = fieldText(profile, "clan", "clan_name");
  const brRank = fieldText(profile, "ranks", "br_rank");
  const csRank = fieldText(profile, "ranks", "cs_rank");
  const brPoints = fieldText(profile, "ranks", "br_points");
  const csPoints = fieldText(profile, "ranks", "cs_points");
  const signature = fieldText(profile, "social", "signature");
  const exp = fieldText(profile, "basic", "exp");
  const maxBrRank = fieldText(profile, "ranks", "br_max_rank");
  const maxCsRank = fieldText(profile, "ranks", "cs_max_rank");
  const season = fieldText(profile, "ranks", "season_id");
  const createdAt = fieldText(profile, "basic", "account_created_at");
  const lastLogin = fieldText(profile, "basic", "last_login_at");
  const petLevel = fieldText(profile, "pet", "pet_level");
  const credit = fieldText(profile, "credit", "credit_score");
  const equipped = Array.isArray(profile.equipped) ? profile.equipped.length : 0;
  const date = (value: string) =>
    value === "No disponible" ? value : new Date(value).toLocaleDateString("es-CO");

  return (
    <div className={styles.profile}>
      <div className={styles.profileTop}>
        <span className={styles.profileAvatar}>
          <strong>{initials(nickname)}</strong>
        </span>
        <div className={styles.profileIdentity}>
          <h2>{nickname}</h2>
          <span>UID {profile.reported_uid || profile.uid} · {region}</span>
          <div className={styles.statusRow}>
            <GriidBadge tone={fetchInfo.status === "completa" ? "gold" : "neutral"}>
              {fetchInfo.status}
            </GriidBadge>
            {fetchInfo.region_mismatch ? <GriidBadge tone="danger">Región distinta</GriidBadge> : null}
            {typeof fetchInfo.latency_ms === "number" ? (
              <GriidBadge tone="cyan">{fetchInfo.latency_ms} ms</GriidBadge>
            ) : null}
          </div>
        </div>
      </div>

      <div className={styles.metrics}>
        <Metric label="Nivel" value={level} note={fieldNote(profile, "basic", "level")} />
        <Metric label="Likes FF" value={likes} note={fieldNote(profile, "basic", "likes")} />
        <Metric label="BR" value={brRank} note={brPoints === "No disponible" ? "" : `${brPoints} puntos`} />
        <Metric label="Duelo de escuadras" value={csRank} note={csPoints === "No disponible" ? "" : `${csPoints} puntos`} />
        <Metric label="Clan" value={clan} note={fieldNote(profile, "clan", "clan_name")} />
        <Metric label="EXP" value={exp} />
        <Metric label="Rango máximo BR" value={maxBrRank} />
        <Metric label="Rango máximo CS" value={maxCsRank} />
        <Metric label="Temporada" value={season} />
        <Metric label="Cuenta creada" value={date(createdAt)} />
        <Metric label="Último ingreso" value={date(lastLogin)} />
        <Metric label="Mascota" value={petLevel === "No disponible" ? petLevel : `Nivel ${petLevel}`} />
        <Metric label="Crédito" value={credit} />
        <Metric label="Descripción" value={signature} />
        <Metric label="Objetos equipados" value={String(equipped)} note="Leídos del perfil público" />
      </div>

      {signature !== "No disponible" ? (
        <div className={styles.notice}>
          <Icon name="format_quote" size={16} className={styles.noticeIcon} />
          <span>{signature}</span>
        </div>
      ) : null}

      <div className={styles.kv}>
        <span>Fuente</span>
        <strong>{profile.source || "Configurada en el servidor"}</strong>
      </div>
      <div className={styles.kv}>
        <span>Consultado</span>
        <strong>{profile.fetched_at ? new Date(profile.fetched_at).toLocaleString("es-CO") : "Sin fecha"}</strong>
      </div>
    </div>
  );
}

export function UidToolPage() {
  const toast = useToast();
  const [uid, setUid] = useState("");
  const [region, setRegion] = useState("");
  const [result, setResult] = useState<UidLookup | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [recent, setRecent] = useState<RecentQuery[]>(() => readRecent());

  useEffect(() => {
    setRecent(readRecent());
  }, []);

  const validation = useMemo(() => {
    const value = uid.trim();
    if (!value) return "";
    return /^\d{8,10}$/.test(value) ? "" : "El UID debe tener entre 8 y 10 dígitos.";
  }, [uid]);

  async function lookup(value = uid.trim(), selectedRegion = region) {
    if (!/^\d{8,10}$/.test(value)) {
      setError("El UID debe tener entre 8 y 10 dígitos.");
      return;
    }
    setBusy(true);
    setError("");
    setResult(null);
    try {
      const response = (await api.uid(value, selectedRegion)) as unknown as UidLookup;
      setResult(response);
      const nickname = response.fetch.profile
        ? fieldText(response.fetch.profile, "basic", "nickname")
        : "Sin perfil";
      const next = [
        { uid: value, region: selectedRegion, nickname },
        ...recent.filter((item) => item.uid !== value || item.region !== selectedRegion)
      ].slice(0, 5);
      setRecent(next);
      saveRecent(next);
      if (!response.fetch.profile) {
        toast.push(response.fetch.detail || "La fuente no devolvió un perfil.", "info");
      }
    } catch (reason) {
      setError(errorMessage(reason));
    } finally {
      setBusy(false);
    }
  }

  const source = result?.source;
  const sample = source ? !source.returns_real_data : false;
  const unconfigured = source ? source.configured === false : false;
  const profile = result?.fetch.profile ?? null;

  return (
    <GriidAppShell headerVariant="stack" title="Consultas UID">
      <div className={styles.page}>
        <header className={styles.head}>
          <span className={styles.eyebrow}>Herramientas</span>
          <h1>Consultas UID</h1>
          <p>
            Busca el perfil público de Free Fire. La consulta la hace el servidor
            de GRIID con la fuente que tenga configurada.
          </p>
        </header>

        <GriidCard className={styles.panel}>
          <div className={styles.panelHead}>
            <div>
              <h2>Inspección de jugador</h2>
              <p>Introduce el UID y la región del servidor.</p>
            </div>
            <GriidBadge tone="gold">GRIID 2.0</GriidBadge>
          </div>

          <form
            className={styles.form}
            onSubmit={(event) => {
              event.preventDefault();
              void lookup();
            }}
          >
            <div className={styles.formRow}>
              <GriidInput
                label="UID de Free Fire"
                value={uid}
                onChange={(event) => setUid(event.target.value.replace(/\D/g, "").slice(0, 10))}
                placeholder="12345678"
                inputMode="numeric"
                autoComplete="off"
                maxLength={10}
                error={validation}
                hint="8–10 dígitos, sin espacios ni letras."
              />
              <GriidSelect
                label="Región"
                value={region}
                onChange={(event) => setRegion(event.target.value)}
                options={REGIONS}
              />
            </div>
            <GriidButton type="submit" loading={busy} disabled={!uid.trim() || Boolean(validation)}>
              <Icon name="troubleshoot" size={18} />
              Inspeccionar jugador
            </GriidButton>
          </form>

          {recent.length ? (
            <div className={styles.panel}>
              <span className={styles.eyebrow}>Consultas recientes</span>
              <div className={styles.chipRow}>
                {recent.map((item) => (
                  <button
                    key={`${item.uid}-${item.region}`}
                    type="button"
                    className={styles.chip}
                    onClick={() => {
                      setUid(item.uid);
                      setRegion(item.region);
                      void lookup(item.uid, item.region);
                    }}
                  >
                    <Icon name="history" size={13} />
                    <strong>{item.nickname}</strong>
                    <span>{item.uid}</span>
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {error ? <p className={styles.error} role="alert">{error}</p> : null}
        </GriidCard>

        {source ? (
          <div className={`${styles.notice} ${sample || unconfigured ? styles.noticeGold : ""}`.trim()}>
            <Icon name={sample || unconfigured ? "science" : "verified"} size={16} className={styles.noticeIcon} />
            <span>
              {unconfigured
                ? `La fuente ${source.display_name} no tiene URL ni clave configuradas. No hay un proveedor real conectado y GRIID no inventa perfiles.`
                : sample
                  ? `La fuente ${source.display_name} está en modo de ejemplo. Los datos de esta ficha no son de una cuenta real y no deben usarse como verificación.`
                  : `Fuente ${source.display_name} configurada como real. Aun así, verifica el UID en el juego antes de operar.`}
            </span>
          </div>
        ) : null}

        {result && !profile ? (
          <div className={`${styles.notice} ${styles.noticeDanger}`}>
            <Icon name="error" size={16} className={styles.noticeIcon} />
            <span>
              {result.fetch.detail || "La fuente no devolvió un perfil."}
              {result.fetch.error_code ? ` (${result.fetch.error_code})` : ""}
            </span>
          </div>
        ) : null}

        {result && profile ? (
          <GriidCard className={styles.panel}>
            <div className={styles.panelHead}>
              <div>
                <h2>Resultado</h2>
                <p>Campos que la fuente no devolvió aparecen como «No disponible».</p>
              </div>
              <GriidButton
                variant="secondary"
                size="sm"
                onClick={() => void copyText(profile.reported_uid || profile.uid).then(() => toast.push("UID copiado.", "success"))}
              >
                <Icon name="content_copy" size={15} />
                Copiar UID
              </GriidButton>
            </div>
            <ProfileCard profile={profile} fetchInfo={result.fetch} />
            {fieldAvailable(profile, "ranks", "matches") ? (
              <div className={styles.metrics}>
                <Metric label="Partidas" value={fieldText(profile, "ranks", "matches")} />
                <Metric label="Victorias" value={fieldText(profile, "ranks", "wins")} />
                <Metric label="Eliminaciones" value={fieldText(profile, "ranks", "kills")} />
              </div>
            ) : null}
          </GriidCard>
        ) : null}
      </div>
    </GriidAppShell>
  );
}
