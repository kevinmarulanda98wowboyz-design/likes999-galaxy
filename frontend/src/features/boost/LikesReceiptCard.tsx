import { Icon } from "../../components/foundation/Icon";
import { GriidButton } from "../../design-system";
import type { GarenaPoolOrder, GarenaPoolOrderStatus } from "../../lib/api";
import { useToast } from "../../lib/toast";
import styles from "./Boost.module.css";

type Props = {
  order: GarenaPoolOrder;
  status: GarenaPoolOrderStatus | null;
  onClose?: () => void;
};

function formatCountdown(seconds: number | undefined): string {
  if (!seconds || seconds <= 0) return "00h00";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor((seconds % 3600) / 60);
  return `${String(hours).padStart(2, "0")}h${String(minutes).padStart(2, "0")}`;
}

function measured(value: number | null | undefined): string {
  return value === null || value === undefined ? "no medido" : String(value);
}

export function LikesSendingCard({ targetUid }: { targetUid: string }) {
  return (
    <section className={`${styles.receipt} ${styles.receiptSending}`} data-testid="likes-sending" aria-live="polite">
      <div className={styles.receiptGlow} aria-hidden="true" />
      <header className={styles.receiptHead}>
        <span className={styles.receiptRobot} aria-hidden="true">⏳</span>
        <div>
          <span className={styles.receiptKicker}>Solicitud en curso</span>
          <h2 className={styles.receiptTitle}>Enviando likes...</h2>
        </div>
        <span className={`${styles.receiptState} ${styles.receiptStateSending}`.trim()}>ENVIANDO</span>
      </header>

      <div className={styles.receiptGrid}>
        <ReceiptRow icon="🆔" label="UID" value={targetUid || "—"} />
        <ReceiptRow icon="🤖" label="ESTADO" value="Esperando a la API" />
      </div>

      <p className={styles.receiptFoot}>
        ⏳ Estamos enviando los likes. La tarjeta con likes antes y después aparecerá cuando la API responda.
      </p>
    </section>
  );
}

export function LikesReceiptCard({ order, status, onClose }: Props) {
  const toast = useToast();
  const entregados = status?.entregados ?? 0;
  const objetivo = status?.objetivo ?? order.objetivo;
  const pendiente = !status || status.estado === "cola";
  const exitoso = Boolean(status && status.estado === "completado" && entregados > 0);
  const parcial = Boolean(status && status.estado === "parcial" && entregados > 0);
  const sinEntrega = Boolean(status && !pendiente && entregados === 0);
  const reembolsado = Math.max(0, status?.reembolsado ?? 0);
  const neto = Math.max(0, status?.net_cost ?? Math.max(0, (status?.cost ?? order.cost) - reembolsado));
  const targetUid = status?.target_uid || order.target_uid || "—";
  const region = status?.region || order.region || "no disponible";

  const lines = [
    `🤖 ❤️ LIKES FREE FIRE`,
    ``,
    `🆔 ( UID: ${targetUid} )`,
    `🌎 ( REGIÓN: ${region} )`,
    ``,
    `❤️ ( ANTES: ${measured(status?.likes_before)} )`,
    `➕ ( AGREGADOS: ${status ? String(entregados) : "pendiente"} )`,
    `📈 ( DESPUÉS: ${measured(status?.likes_after)} )`,
    ``,
    `🎯 ( OBJETIVO: ${objetivo} )`,
    `📨 ( ENVÍOS: ${status ? `${entregados}/${objetivo}` : `0/${objetivo}`} )`,
    ...(reembolsado
      ? [
          `💳 ( DEVUELTOS: ${reembolsado} créditos )`,
          `💰 ( COSTO NETO: ${neto} créditos )`,
        ]
      : []),
    `🕛 ( RENUEVA: ${formatCountdown(status?.remaining_seconds)} )`,
    `🧾 ( PEDIDO: #${order.order_id} )`,
    ``,
    exitoso
      ? `❤️ ( ✅ Likes enviados con éxito. )`
      : parcial
        ? `❤️ ( ⚠️ Entrega parcial: ${entregados} de ${objetivo}.${
            reembolsado ? ` Devueltos ${reembolsado} créditos.` : ""
          } )`
        : sinEntrega
          ? reembolsado
            ? `❤️ ( ❌ Garena no confirmó likes. Se devolvieron ${reembolsado} créditos. )`
            : `❤️ ( ❌ No se confirmaron likes. )`
          : `❤️ ( ⏳ Pedido en cola. La tarjeta se actualiza sola. )`
  ];
  const plain = lines.join("\n");

  return (
    <section className={styles.receipt} data-testid="likes-receipt">
      <div className={styles.receiptGlow} aria-hidden="true" />
      <header className={styles.receiptHead}>
        <span className={styles.receiptRobot} aria-hidden="true">🤖</span>
        <div>
          <span className={styles.receiptKicker}>Comprobante de entrega</span>
          <h2 className={styles.receiptTitle}>𝙻𝙸𝙺𝙴𝚂 𝙵𝚁𝙴𝙴 𝙵𝙸𝚁𝙴</h2>
        </div>
        <span className={`${styles.receiptState} ${exitoso || parcial ? styles.receiptStateOk : sinEntrega ? styles.receiptStateBad : ""}`.trim()}>
          {pendiente ? "EN COLA" : exitoso ? "COMPLETADO" : parcial ? "PARCIAL" : "SIN ENTREGA"}
        </span>
        {onClose ? (
          <button
            type="button"
            className={styles.receiptClose}
            onClick={onClose}
            aria-label="Cerrar comprobante"
            title="Cerrar comprobante"
          >
            <Icon name="close" size={18} />
          </button>
        ) : null}
      </header>

      <div className={styles.receiptGrid}>
        <ReceiptRow icon="🆔" label="UID" value={targetUid} />
        <ReceiptRow icon="🌎" label="REGIÓN" value={region} />
        <ReceiptRow icon="❤️" label="ANTES" value={measured(status?.likes_before)} />
        <ReceiptRow icon="➕" label="AGREGADOS" value={status ? String(entregados) : "pendiente"} />
        <ReceiptRow icon="📈" label="DESPUÉS" value={measured(status?.likes_after)} />
        <ReceiptRow icon="🎯" label="OBJETIVO" value={String(objetivo)} />
        <ReceiptRow icon="📨" label="ENVÍOS" value={status ? `${entregados}/${objetivo}` : `0/${objetivo}`} />
        {reembolsado ? <ReceiptRow icon="💳" label="DEVUELTOS" value={`${reembolsado} créditos`} /> : null}
        {reembolsado ? <ReceiptRow icon="💰" label="COSTO NETO" value={`${neto} créditos`} /> : null}
        <ReceiptRow icon="🕛" label="RENUEVA" value={formatCountdown(status?.remaining_seconds)} />
      </div>

      <p className={`${styles.receiptFoot} ${sinEntrega ? styles.receiptFootBad : ""}`.trim()}>
        {exitoso
          ? "❤️ ✅ Likes enviados con éxito."
          : parcial
            ? `❤️ ⚠️ Entrega parcial: ${entregados} de ${objetivo}.${
                reembolsado ? ` Se devolvieron ${reembolsado} créditos.` : ""
              }`
            : sinEntrega
              ? reembolsado
                ? `❤️ ❌ Garena no confirmó likes. Se devolvieron ${reembolsado} créditos; no se cobró el pedido.`
                : "❤️ ❌ No se confirmaron likes. Revisa el estado de las cuentas."
              : "❤️ ⏳ Pedido en cola. La tarjeta se actualiza sola."}
      </p>

      <div className={styles.receiptActions}>
        <span className={styles.receiptOrder}>Pedido #{order.order_id}</span>
        <GriidButton
          variant="secondary"
          size="sm"
          onClick={() =>
            void navigator.clipboard
              .writeText(plain)
              .then(() => toast.push("Tarjeta copiada.", "success"))
              .catch(() => toast.push("El navegador no permitió copiar.", "error"))
          }
        >
          <Icon name="content_copy" size={15} />
          Copiar tarjeta
        </GriidButton>
      </div>
    </section>
  );
}

function ReceiptRow({ icon, label, value }: { icon: string; label: string; value: string }) {
  return (
    <div className={styles.receiptRow}>
      <span className={styles.receiptIcon} aria-hidden="true">{icon}</span>
      <span className={styles.receiptLabel}>{label}</span>
      <strong className={styles.receiptValue}>{value}</strong>
    </div>
  );
}
