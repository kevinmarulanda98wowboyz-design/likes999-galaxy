import { Icon } from "../../components/foundation/Icon";
import { GriidButton } from "../../design-system";
import type { GarenaPoolOrder, GarenaPoolOrderStatus } from "../../lib/api";
import { useToast } from "../../lib/toast";
import styles from "./Boost.module.css";

type Props = {
  userName: string;
  order: GarenaPoolOrder;
  status: GarenaPoolOrderStatus | null;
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

export function LikesReceiptCard({ userName, order, status }: Props) {
  const toast = useToast();
  const entregados = status?.entregados ?? 0;
  const objetivo = status?.objetivo ?? order.objetivo;
  const pendiente = !status || status.estado === "cola";
  const exitoso = Boolean(status && status.estado === "completado" && entregados > 0);
  const parcial = Boolean(status && status.estado === "parcial" && entregados > 0);
  const sinEntrega = Boolean(status && !pendiente && entregados === 0);

  const lines = [
    `🤖 ❤️ LIKES FREE FIRE`,
    ``,
    `👤 ( USUARIO: ${userName} )`,
    `💎 ( PLANO: FREE )`,
    `🏷️ ( NICK: ${status ? "no medido" : "pendiente"} )`,
    `🆔 ( UID: ${status?.target_uid || order.target_uid || "—"} )`,
    `🌎 ( REGIÓN: ${status?.region || order.region || "no disponible"} )`,
    ``,
    `❤️ ( ANTES: ${measured(status?.likes_before)} )`,
    `➕ ( AGREGADOS: ${status ? String(entregados) : "pendiente"} )`,
    `📈 ( DESPUÉS: ${measured(status?.likes_after)} )`,
    ``,
    `📨 ( ENVÍOS: ${status ? `${entregados}/${objetivo}` : `0/${objetivo}`} )`,
    `🎟️ ( DISPONIBLES: ${Math.max(0, objetivo - entregados)} )`,
    `🕛 ( RENUEVA: ${formatCountdown(status?.remaining_seconds)} )`,
    ``,
    exitoso
      ? `❤️ ( ✅ Likes enviados con éxito. )`
      : parcial
        ? `❤️ ( ⚠️ Entrega parcial: ${entregados} de ${objetivo}. )`
        : sinEntrega
          ? `❤️ ( ❌ No se confirmaron likes. )`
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
      </header>

      <div className={styles.receiptGrid}>
        <ReceiptRow icon="👤" label="USUARIO" value={userName} />
        <ReceiptRow icon="💎" label="PLANO" value="FREE" />
        <ReceiptRow icon="🏷️" label="NICK" value={status ? "no medido" : "pendiente"} />
        <ReceiptRow icon="🆔" label="UID" value={status?.target_uid || order.target_uid || "—"} />
        <ReceiptRow icon="🌎" label="REGIÓN" value={status?.region || order.region || "no disponible"} />
        <ReceiptRow icon="❤️" label="ANTES" value={measured(status?.likes_before)} />
        <ReceiptRow icon="➕" label="AGREGADOS" value={status ? String(entregados) : "pendiente"} />
        <ReceiptRow icon="📈" label="DESPUÉS" value={measured(status?.likes_after)} />
        <ReceiptRow icon="📨" label="ENVÍOS" value={status ? `${entregados}/${objetivo}` : `0/${objetivo}`} />
        <ReceiptRow icon="🎟️" label="DISPONIBLES" value={String(Math.max(0, objetivo - entregados))} />
        <ReceiptRow icon="🕛" label="RENUEVA" value={formatCountdown(status?.remaining_seconds)} />
      </div>

      <p className={`${styles.receiptFoot} ${sinEntrega ? styles.receiptFootBad : ""}`.trim()}>
        {exitoso
          ? "❤️ ✅ Likes enviados con éxito."
          : parcial
            ? `❤️ ⚠️ Entrega parcial: ${entregados} de ${objetivo}.`
            : sinEntrega
              ? "❤️ ❌ No se confirmaron likes. Revisa el estado de las cuentas."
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
