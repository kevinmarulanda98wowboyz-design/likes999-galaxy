import { useState } from "react";
import { asset } from "../../lib/api";
import {
  GriidAppShell,
  GriidAvatar,
  GriidBadge,
  GriidBottomSheet,
  GriidButton,
  GriidCard,
  GriidChip,
  GriidInput,
  GriidMatchCard,
  GriidModal,
  GriidRankBadge,
  GriidSearchBar,
  GriidSelect,
  GriidSkeleton,
  GriidTabs,
  GriidToast,
  GriidToggle
} from "../../design-system";
import styles from "./ShowcasePage.module.css";

const AVATAR = asset("original/0ad60c3c7a48c1298434.jpg");

export function DesignSystemShowcase() {
  const [search, setSearch] = useState("ZETA_ELITE_99");
  const [toggle, setToggle] = useState(true);
  const [tab, setTab] = useState("todo");
  const [chip, setChip] = useState("destacados");
  const [modalOpen, setModalOpen] = useState(false);
  const [sheetOpen, setSheetOpen] = useState(false);

  return (
    <GriidAppShell active="inicio" headerVariant="hub">
      <div className={styles.page}>
        <section className={styles.intro}>
          <span className={styles.eyebrow}>FASE 3 · Design System</span>
          <h1 className={styles.title}>GRIID 2.0 · Componentes compartidos</h1>
          <p className={styles.body}>
            Showcase interno para inspeccionar tokens, estados y variantes. La fuente visual son los maestros Stitch del catálogo.
            No hay datos de backend ni operaciones simuladas.
          </p>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Tokens de superficie</h2>
            <span className={styles.sectionMeta}>Stitch / P1-A</span>
          </div>
          <div className={styles.swatches}>
            <div className={styles.swatch} style={{ background: "var(--griid-surface)" }}>surface<small>#131315</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-surface-lowest)" }}>lowest<small>#0E0E10</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-surface-low)" }}>low<small>#1C1B1D</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-surface-container)" }}>container<small>#201F21</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-surface-high)" }}>high<small>#2A2A2C</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-surface-highest)" }}>highest<small>#353437</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-primary-container)", color: "#251a08" }}>primary CTA<small>#e8b04b</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-primary)", color: "#251a08" }}>primary<small>#e8b04b</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-secondary)" }}>secondary<small>#b8a7d9</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-tertiary)" }}>tertiary<small>#4fb8e8</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-error)" }}>error<small>#FFB4AB</small></div>
            <div className={styles.swatch} style={{ background: "var(--griid-text-muted)" }}>muted<small>#8E8A93</small></div>
          </div>
          <p className={styles.note}>
            `#8E8A93` es provisional P1-A. Los breakpoints 480/768/1024 son defaults de arquitectura, no valores Stitch.
          </p>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Botones</h2>
            <span className={styles.sectionMeta}>48 px · focus visible</span>
          </div>
          <div className={styles.row}>
            <GriidButton>Acción principal</GriidButton>
            <GriidButton variant="secondary">Secundario</GriidButton>
            <GriidButton variant="outline">Outline</GriidButton>
            <GriidButton variant="ghost">Ghost</GriidButton>
            <GriidButton variant="destructive">Eliminar</GriidButton>
            <GriidButton loading>Guardando</GriidButton>
            <GriidButton disabled>Deshabilitado</GriidButton>
            <GriidButton size="sm">Compacto</GriidButton>
            <GriidButton iconOnly aria-label="Compartir" icon={<span className="material-symbols-outlined">share</span>} />
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Formularios</h2>
            <span className={styles.sectionMeta}>normal · focus · error · disabled</span>
          </div>
          <div className={styles.grid}>
            <GriidInput label="UID de Free Fire" placeholder="12345678" hint="8–10 dígitos" />
            <GriidInput label="Nick táctico" defaultValue="ZETA_ELITE_99" error="Este nick ya está en uso" />
            <GriidInput label="Campo deshabilitado" placeholder="No editable" disabled />
            <GriidSelect
              label="Servidor"
              defaultValue="latam"
              options={[
                { value: "latam", label: "LATAM" },
                { value: "br", label: "Brasil" },
                { value: "na", label: "Norteamérica" }
              ]}
            />
            <GriidToggle checked={toggle} onChange={setToggle} label="Notificaciones" description="Alertas de actividad y salas" />
            <GriidSearchBar value={search} onChange={setSearch} onSubmit={() => undefined} />
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Tabs y chips</h2>
            <span className={styles.sectionMeta}>selección y conteo</span>
          </div>
          <GriidTabs
            value={tab}
            onChange={setTab}
            items={[
              { id: "todo", label: "Todo" },
              { id: "amigos", label: "Amigos", badge: 12 },
              { id: "siguiendo", label: "Siguiendo" },
              { id: "clanes", label: "Clanes", badge: 4 }
            ]}
          />
          <div className={styles.row}>
            {["destacados", "escuadras", "clips", "reclutamiento"].map((item) => (
              <GriidChip key={item} selected={chip === item} onClick={() => setChip(item)}>
                {item}
              </GriidChip>
            ))}
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Badges y rangos</h2>
            <span className={styles.sectionMeta}>semántica</span>
          </div>
          <div className={styles.row}>
            <GriidBadge tone="gold">Elite</GriidBadge>
            <GriidBadge tone="cyan">En vivo</GriidBadge>
            <GriidBadge tone="violet">Staff</GriidBadge>
            <GriidBadge tone="danger">Reportado</GriidBadge>
            <GriidBadge>Neutral</GriidBadge>
          </div>
          <div className={styles.row}>
            {(["bronce", "plata", "oro", "platino", "diamante", "heroico", "gran-maestro"] as const).map((rank) => (
              <GriidRankBadge key={rank} rank={rank} />
            ))}
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Avatares</h2>
            <span className={styles.sectionMeta}>32 · 40 · 64 · ring</span>
          </div>
          <div className={styles.row}>
            <GriidAvatar src={AVATAR} size={32} ring="muted" alt="Avatar 32" />
            <GriidAvatar src={AVATAR} size={40} ring="gold" alt="Avatar 40" />
            <GriidAvatar src={AVATAR} size={64} ring="violet" alt="Avatar 64" />
            <GriidAvatar src={AVATAR} size={64} ring="cyan" alt="Avatar cian" />
            <GriidAvatar src={AVATAR} size={64} ring="plain" alt="Avatar plano" />
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Cards y match 4v4</h2>
            <span className={styles.sectionMeta}>default · featured · interactive</span>
          </div>
          <div className={styles.grid}>
            <GriidCard>
              <div className={styles.mediaCard}>
                <img src={AVATAR} alt="" />
                <div>
                  <h3 className={styles.cardTitle}>ZETA_ELITE_99</h3>
                  <p className={styles.cardBody}>Líder de clan · Gran Maestro</p>
                </div>
              </div>
            </GriidCard>
            <GriidCard featured interactive>
              <h3 className={styles.cardTitle}>Copa Booyah</h3>
              <p className={styles.cardBody}>Sala 4v4 · Pochinok · 20:00</p>
              <div className={styles.row} style={{ marginTop: 12 }}>
                <GriidBadge tone="gold">Inscripción abierta</GriidBadge>
                <GriidBadge tone="cyan">$10,000 MXN</GriidBadge>
              </div>
            </GriidCard>
            <GriidCard>
              <GriidSkeleton height={12} width="42%" />
              <div style={{ height: 8 }} />
              <GriidSkeleton height={18} width="86%" />
              <div style={{ height: 8 }} />
              <GriidSkeleton height={12} width="64%" />
            </GriidCard>
          </div>
          <GriidMatchCard
            teamA="Los Reyes de Pochinok"
            teamB="TeamElite"
            scoreA={2}
            scoreB={1}
            status="en-vivo"
            time="14:32"
            action={<GriidButton variant="outline" size="sm">Ver sala</GriidButton>}
          />
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Overlays y feedback</h2>
            <span className={styles.sectionMeta}>modal · sheet · toast</span>
          </div>
          <div className={styles.row}>
            <GriidButton onClick={() => setModalOpen(true)}>Abrir modal</GriidButton>
            <GriidButton variant="secondary" onClick={() => setSheetOpen(true)}>Abrir bottom sheet</GriidButton>
          </div>
          <div className={styles.toastPreview}>
            <GriidToast tone="success" title="Sala copiada" message="El código se guardó en el portapapeles." />
            <GriidToast tone="error" title="No se pudo conectar" message="Revisa tu conexión e inténtalo de nuevo." />
          </div>
        </section>

        <section className={styles.section}>
          <div className={styles.sectionHead}>
            <h2 className={styles.sectionTitle}>Navegación global</h2>
            <span className={styles.sectionMeta}>única · cinco destinos</span>
          </div>
          <p className={styles.note}>
            El Header y BottomNav de esta página son los componentes globales. No se crean barras por módulo.
            Las rutas aún no migradas conservan StitchFrame hasta su fase.
          </p>
        </section>
      </div>

      <GriidModal
        open={modalOpen}
        onClose={() => setModalOpen(false)}
        title="Confirmar inscripción 4v4"
        footer={
          <>
            <GriidButton variant="ghost" onClick={() => setModalOpen(false)}>Cancelar</GriidButton>
            <GriidButton onClick={() => setModalOpen(false)}>Confirmar</GriidButton>
          </>
        }
      >
        ¿Deseas inscribir a tu escuadra en la Copa Booyah? Se reservarán 200 GRIID Coins del fondo del clan.
      </GriidModal>

      <GriidBottomSheet
        open={sheetOpen}
        onClose={() => setSheetOpen(false)}
        title="Acciones de publicación"
        footer={<GriidButton fullWidth onClick={() => setSheetOpen(false)}>Cerrar</GriidButton>}
      >
        <div className={styles.stack}>
          <GriidButton variant="ghost">Guardar publicación</GriidButton>
          <GriidButton variant="ghost">Copiar enlace</GriidButton>
          <GriidButton variant="destructive">Reportar contenido</GriidButton>
        </div>
      </GriidBottomSheet>
    </GriidAppShell>
  );
}
