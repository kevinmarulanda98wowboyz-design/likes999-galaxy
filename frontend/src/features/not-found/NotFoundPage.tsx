import { Link } from "react-router-dom";
import { Icon } from "../../components/foundation/Icon";
import styles from "./NotFoundPage.module.css";

export function NotFoundPage() {
  return (
    <section className={styles.wrap} data-testid="not-found">
      <span className={styles.code}>404</span>
      <h1 className={styles.title}>Esa ruta no existe en GRIID 2.0</h1>
      <p className={styles.body}>Puede que el enlace haya cambiado o que el módulo todavía no esté publicado.</p>
      <Link to="/" className={styles.action}>
        <Icon name="home" size={18} />
        Volver al inicio
      </Link>
    </section>
  );
}
