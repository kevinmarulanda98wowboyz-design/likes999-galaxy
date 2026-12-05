import { useState } from "react";
import { Link } from "react-router-dom";
import { useMutation, useQuery } from "@tanstack/react-query";
import { api } from "../../lib/api";
import {
  campaignStatusLabel,
  formatCredits
} from "./promoMath";
import { GriidAppShell } from "../../design-system";
import styles from "./Promo.module.css";

function PromoAdminContent() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  const sessionQuery = useQuery({
    queryKey: ["promo", "admin", "session"],
    queryFn: () => api.adminSession(),
    retry: false
  });

  const login = useMutation({
    mutationFn: () => api.adminLogin({ username, password }),
    onSuccess: () => {
      setError("");
      void sessionQuery.refetch();
    },
    onError: () => setError("No se pudo iniciar sesión como operador.")
  });

  const overviewQuery = useQuery({
    queryKey: ["promo", "admin", "campaigns"],
    queryFn: () => api.promoAdminCampaigns(),
    enabled: Boolean(sessionQuery.data?.authenticated)
  });

  if (!sessionQuery.data?.authenticated) {
    return (
      <div className={styles.page}>
        <header className={styles.hero}>
          <span className={styles.eyebrow}>Administración</span>
          <h1>Promociones</h1>
          <p>Solo un operador con sesión de administración puede ver todas las campañas.</p>
        </header>
        <form
          className={styles.form}
          onSubmit={(event) => {
            event.preventDefault();
            login.mutate();
          }}
        >
          <div className={styles.field}>
            <label htmlFor="promo-admin-user">Operador</label>
            <input
              id="promo-admin-user"
              value={username}
              onChange={(event) => setUsername(event.target.value)}
              autoComplete="username"
              required
            />
          </div>
          <div className={styles.field}>
            <label htmlFor="promo-admin-pass">Contraseña</label>
            <input
              id="promo-admin-pass"
              type="password"
              value={password}
              onChange={(event) => setPassword(event.target.value)}
              autoComplete="current-password"
              required
            />
          </div>
          {error ? <div className={styles.error}>{error}</div> : null}
          <div className={styles.actions}>
            <button className={styles.button} type="submit" disabled={login.isPending}>
              {login.isPending ? "Entrando…" : "Entrar"}
            </button>
            <Link className={styles.buttonGhost} to="/promociones">Volver</Link>
          </div>
        </form>
      </div>
    );
  }

  const data = overviewQuery.data;

  return (
    <div className={styles.page}>
      <header className={styles.hero}>
        <span className={styles.eyebrow}>Administración</span>
        <h1>Promociones</h1>
        <p>
          Cifras agregadas de campañas reales. El dinero mostrado sale de los movimientos de
          escrow, no de una estimación.
        </p>
      </header>

      <section className={styles.metrics} aria-label="Totales">
        <div className={styles.metric}>
          <span>Campañas</span>
          <strong>{data?.totals.total_campaigns ?? 0}</strong>
        </div>
        <div className={styles.metric}>
          <span>Activas</span>
          <strong>{data?.totals.active ?? 0}</strong>
        </div>
        <div className={styles.metric}>
          <span>Reservado</span>
          <strong>{formatCredits(data?.totals.reserved_credits ?? 0)}</strong>
        </div>
        <div className={styles.metric}>
          <span>Gastado</span>
          <strong>{formatCredits(data?.totals.spent_credits ?? 0)}</strong>
        </div>
        <div className={styles.metric}>
          <span>Verificadas</span>
          <strong>{data?.totals.verified ?? 0}</strong>
        </div>
      </section>

      {overviewQuery.isLoading ? (
        <div className={styles.empty}>Cargando campañas…</div>
      ) : overviewQuery.isError ? (
        <div className={styles.error}>No se pudieron cargar las campañas.</div>
      ) : (data?.items || []).length === 0 ? (
        <div className={styles.empty}>No hay campañas registradas.</div>
      ) : (
        <table className={styles.table}>
          <thead>
            <tr>
              <th>Campaña</th>
              <th>Creador</th>
              <th>Estado</th>
              <th>Presupuesto</th>
              <th>Gastado</th>
              <th>Verificadas</th>
            </tr>
          </thead>
          <tbody>
            {(data?.items || []).map((item) => (
              <tr key={item.id}>
                <td>
                  <Link to={`/promociones/${item.id}`}>{item.title}</Link>
                </td>
                <td>{item.owner.display_name || `#${item.owner.id}`}</td>
                <td>{campaignStatusLabel(item.status)}</td>
                <td>{formatCredits(item.budget_credits)}</td>
                <td>{formatCredits(item.spent_credits)}</td>
                <td>{item.metrics.verified}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      <div className={styles.note}>
        <span>
          Esta vista solo lee. Verificar o rechazar una participación corresponde al creador de
          la campaña; el operador no puede pagar por su cuenta.
        </span>
      </div>
    </div>
  );
}

export function PromoAdminPage() {
  return (
    <GriidAppShell active="vip" headerVariant="hub">
      <PromoAdminContent />
    </GriidAppShell>
  );
}
