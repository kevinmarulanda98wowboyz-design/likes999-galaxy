import { useCallback, useEffect, useMemo, useState } from "react";
import { api } from "../../lib/api";
import { EmptyState, ErrorState, Skeleton } from "../../components/feedback/Feedback";
import { Icon } from "../../components/foundation/Icon";
import { GriidAppShell, GriidBadge, GriidButton, GriidModal, GriidTabs } from "../../design-system";
import {
  filterLedger,
  formatCredits,
  formatDateTime,
  ledgerDirection,
  ledgerLabel,
  type LedgerFilter,
  type LedgerRow
} from "./walletMath";
import styles from "./Wallet.module.css";

const PAGE_SIZE = 20;

const FILTERS: Array<{ id: LedgerFilter; label: string }> = [
  { id: "all", label: "Todos" },
  { id: "income", label: "Ganados" },
  { id: "expense", label: "Gastados" }
];

type LedgerDetail = {
  id: number;
  reason: string;
  amount: number;
  balance_after: number;
  reference: string;
  created_at: string | null;
};

function errorMessage(error: unknown): string {
  const message = error instanceof Error ? error.message : "";
  if (!message || /failed to fetch|networkerror|load failed/i.test(message)) {
    return "No se pudo conectar con el servidor. Revisa tu conexión y vuelve a intentarlo.";
  }
  if (/^HTTP \d{3}$/.test(message)) return "El servidor no está disponible en este momento.";
  return message;
}

function mergeRows(previous: LedgerRow[], next: LedgerRow[]): LedgerRow[] {
  const seen = new Set(previous.map((row) => row.id));
  return [...previous, ...next.filter((row) => !seen.has(row.id))];
}

export function HistoryPage() {
  const [rows, setRows] = useState<LedgerRow[]>([]);
  const [balance, setBalance] = useState<number | null>(null);
  const [hasMore, setHasMore] = useState(false);
  const [offset, setOffset] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [filter, setFilter] = useState<LedgerFilter>("all");
  const [detailRow, setDetailRow] = useState<LedgerRow | null>(null);
  const [detail, setDetail] = useState<LedgerDetail | null>(null);
  const [detailError, setDetailError] = useState<string | null>(null);

  const load = useCallback(async (nextOffset: number) => {
    setLoading(true);
    setError(null);
    try {
      const page = await api.historyPage(PAGE_SIZE, nextOffset);
      setBalance(page.balance);
      setRows((previous) => (nextOffset === 0 ? page.ledger : mergeRows(previous, page.ledger)));
      setHasMore(Boolean(page.page?.has_more));
      setOffset(nextOffset + page.ledger.length);
    } catch (caught) {
      setError(errorMessage(caught));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load(0);
  }, [load]);

  const filtered = useMemo(() => filterLedger(rows, filter), [rows, filter]);

  const openDetail = useCallback((row: LedgerRow) => {
    setDetailRow(row);
    setDetail(null);
    setDetailError(null);
    void api
      .walletLedger(row.id)
      .then((payload) => setDetail(payload))
      .catch((caught: unknown) => setDetailError(errorMessage(caught)));
  }, []);

  const closeDetail = useCallback(() => {
    setDetailRow(null);
    setDetail(null);
    setDetailError(null);
  }, []);

  const initialLoading = loading && rows.length === 0;
  const shown = detail ?? (detailRow ? { ...detailRow, reference: detailRow.reference || "" } : null);

  return (
    <GriidAppShell headerVariant="stack" title="Historial">
      <div className={styles.page}>
        <section className={styles.hero} aria-labelledby="history-balance-title">
          <p id="history-balance-title" className={styles.balanceLabel}>
            Saldo disponible
          </p>
          <div className={styles.balance}>
            {balance === null ? <Skeleton width={170} height={54} /> : <strong>{formatCredits(balance)}</strong>}
            <span>GRIID</span>
          </div>
          <p className={styles.updated}>
            {rows.length} movimiento{rows.length === 1 ? "" : "s"} cargado{rows.length === 1 ? "" : "s"}
            {hasMore ? " · hay más" : ""}
          </p>
        </section>

        <div className={styles.sectionHead}>
          <div>
            <span className={styles.eyebrow}>CreditLedger</span>
            <h2 id="history-list-title">Todos los movimientos</h2>
          </div>
        </div>

        <GriidTabs
          items={FILTERS.map((item) => ({ id: item.id, label: item.label }))}
          value={filter}
          onChange={(value) => setFilter(value as LedgerFilter)}
          ariaLabel="Filtrar movimientos"
          className={styles.tabs}
        />

        {initialLoading ? (
          <div className={styles.ledgerList} aria-busy="true" aria-label="Cargando movimientos">
            <Skeleton height={64} />
            <Skeleton height={64} />
            <Skeleton height={64} />
          </div>
        ) : error ? (
          <ErrorState message={error} onRetry={() => void load(0)} />
        ) : filtered.length === 0 ? (
          <EmptyState
            icon="receipt_long"
            title={rows.length === 0 ? "Sin movimientos todavía" : "Nada en este filtro"}
            body={
              rows.length === 0
                ? "Cuando ganes o gastes GRIID, cada movimiento aparecerá aquí con su saldo resultante."
                : "Cambia el filtro para ver los movimientos del otro signo."
            }
          />
        ) : (
          <div className={styles.ledgerList} aria-labelledby="history-list-title">
            {filtered.map((row) => {
              const direction = ledgerDirection(row.amount);
              const income = direction === "income";
              const neutral = direction === "neutral";
              return (
                <button
                  type="button"
                  className={`${styles.ledgerRow} ${styles.ledgerButton}`.trim()}
                  key={row.id}
                  onClick={() => openDetail(row)}
                  aria-label={`Ver detalle de ${ledgerLabel(row.reason)}`}
                >
                  <span
                    className={`${styles.ledgerIcon} ${income ? styles.income : neutral ? "" : styles.expense}`.trim()}
                    aria-hidden="true"
                  >
                    <Icon name={income ? "add_circle" : neutral ? "trending_flat" : "remove_circle"} size={20} />
                  </span>
                  <div className={styles.ledgerCopy}>
                    <strong>{ledgerLabel(row.reason)}</strong>
                    <small>{formatDateTime(row.created_at)}</small>
                  </div>
                  <span className={`${styles.ledgerAmount} ${income ? styles.income : neutral ? "" : styles.expense}`.trim()}>
                    {income ? "+" : ""}
                    {formatCredits(row.amount)}
                  </span>
                </button>
              );
            })}
          </div>
        )}

        {hasMore && !error ? (
          <div className={styles.heroActions}>
            <GriidButton variant="outline" loading={loading} onClick={() => void load(offset)} disabled={loading}>
              Cargar más movimientos
            </GriidButton>
          </div>
        ) : null}

        <GriidModal
          open={Boolean(detailRow)}
          onClose={closeDetail}
          title="Detalle del movimiento"
          footer={<GriidButton variant="secondary" onClick={closeDetail}>Cerrar</GriidButton>}
        >
          {detailError ? (
            <p className={styles.warning}>{detailError}</p>
          ) : !shown ? (
            <Skeleton height={96} />
          ) : (
            <div className={styles.stack}>
              <div className={styles.sectionHead}>
                <div>
                  <span className={styles.eyebrow}>
                    {ledgerDirection(shown.amount) === "income"
                      ? "Ingreso"
                      : ledgerDirection(shown.amount) === "expense"
                        ? "Gasto"
                        : "Neutral"}
                  </span>
                  <h3>{ledgerLabel(shown.reason)}</h3>
                </div>
                <GriidBadge
                  tone={
                    ledgerDirection(shown.amount) === "income"
                      ? "cyan"
                      : ledgerDirection(shown.amount) === "expense"
                        ? "danger"
                        : "neutral"
                  }
                >
                  {ledgerDirection(shown.amount) === "income" ? "+" : ""}
                  {formatCredits(shown.amount)} G
                </GriidBadge>
              </div>
              <dl className={styles.detailList}>
                <div>
                  <dt>Saldo resultante</dt>
                  <dd>{formatCredits(shown.balance_after)} G</dd>
                </div>
                <div>
                  <dt>Fecha</dt>
                  <dd>{formatDateTime(shown.created_at)}</dd>
                </div>
                <div>
                  <dt>Referencia</dt>
                  <dd>{shown.reference || "Sin referencia"}</dd>
                </div>
                <div>
                  <dt>Identificador</dt>
                  <dd>#{shown.id}</dd>
                </div>
              </dl>
              <p className={styles.heroNote}>
                Este detalle sale del CreditLedger de tu cuenta. No crea ni modifica movimientos.
              </p>
            </div>
          )}
        </GriidModal>
      </div>
    </GriidAppShell>
  );
}
