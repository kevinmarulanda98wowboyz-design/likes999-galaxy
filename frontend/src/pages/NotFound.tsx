import { Link } from "react-router-dom";
import { Icon } from "../components/Icon";

export function NotFoundPage() {
  return (
    <div className="not-found">
      <span className="eyebrow">404</span>
      <h1>Esa ruta no existe en GRIID 2.0</h1>
      <p>Puede que el enlace haya cambiado o que el modulo aun no este publicado.</p>
      <Link to="/" className="btn btn-primary btn-md"><Icon name="home" size={16} /> Volver al inicio</Link>
    </div>
  );
}
