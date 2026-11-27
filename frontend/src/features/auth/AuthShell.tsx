import type { ReactNode } from "react";
import { Link } from "react-router-dom";
import { asset } from "../../lib/api";
import { useTheme } from "../../lib/theme";
import { Icon } from "../../components/foundation/Icon";
import styles from "./auth.module.css";

type AuthShellProps = {
  children: ReactNode;
  backTo?: string;
  backLabel?: string;
};

export function AuthShell({ children, backTo, backLabel = "Volver" }: AuthShellProps) {
  const { theme, setPreference } = useTheme();
  return (
    <div className={styles.page}>
      <aside className={styles.brandPanel} aria-label="GRIID">
        <div className={styles.brandTop}>
          <img src={asset("original/24599ac3baba.jpg")} alt="" className={styles.brandLogo} />
          <span className={styles.brandName}>GRIID<span>.online</span></span>
        </div>
        <div className={styles.brandCopy}>
          <span className={styles.eyebrow}>GRIID Esports &amp; Gaming Ecosystem</span>
          <h1>Tu comunidad competitiva, <em>sin ruido.</em></h1>
          <p>Perfil, torneos, clips y conversaciones reales. Tu identidad de Free Fire, conectada.</p>
          <div className={styles.brandPoints}>
            <span><Icon name="shield" size={16} /> Cuenta real</span>
            <span><Icon name="emoji_events" size={16} /> Torneos</span>
            <span><Icon name="videocam" size={16} /> Clips</span>
          </div>
        </div>
        <span className={styles.brandFoot}>Datos reales · sin cuentas de demostración</span>
      </aside>

      <main className={styles.formPanel}>
        <header className={styles.topbar}>
          <Link to="/" className={styles.mobileBrand} aria-label="Volver al inicio de GRIID">
            <img src={asset("original/24599ac3baba.jpg")} alt="" />
            <span>GRIID<span>.online</span></span>
          </Link>
          <span className={styles.language}>ES LATAM</span>
          <button
            type="button"
            className={styles.themeToggle}
            onClick={() => setPreference(theme === "dark" ? "light" : "dark")}
            aria-label={theme === "dark" ? "Cambiar a tema claro" : "Cambiar a tema oscuro"}
          >
            <Icon name={theme === "dark" ? "light_mode" : "dark_mode"} size={19} />
          </button>
        </header>

        <div className={styles.formColumn}>
          {backTo ? (
            <Link to={backTo} className={styles.backLink}>
              <Icon name="arrow_back" size={18} />
              {backLabel}
            </Link>
          ) : null}
          <div className={styles.content}>{children}</div>
          <footer className={styles.footer}>
            <span>GRIID ESPORTS &amp; GAMING ECOSYSTEM</span>
            <span className={styles.footerLinks}>
              <Link to="/soporte">Soporte</Link>
              <span aria-hidden="true">•</span>
              <Link to="/">Inicio</Link>
            </span>
          </footer>
        </div>
      </main>
    </div>
  );
}
