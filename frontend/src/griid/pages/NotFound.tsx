import { Link } from "react-router-dom";
import { Empty, Ms } from "../ui";

export function NotFoundPage() {
  return <div className="pad stack" style={{ paddingTop: 48 }}><div className="empty"><Ms name="explore_off" /><strong>Esta pantalla no existe</strong><p style={{ margin: "5px 0 12px" }}>La ruta no forma parte de GRIID 2.0 o fue retirada. No redirigimos a una página falsa.</p><Link className="btn btn-primary btn-sm" to="/">Volver al inicio</Link></div></div>;
}
