import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, coverFor, type User } from "../lib/api";
import { Icon } from "../components/Icon";
import { Avatar, Card, Empty, ErrorBox, Input, PageHeader, Spinner } from "../components/UI";

export function DirectoryPage() {
  const [query, setQuery] = useState("");
  const [verified, setVerified] = useState(false);
  const [items, setItems] = useState<User[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    setError("");
    const timer = window.setTimeout(() => {
      api.directory(query, verified).then((data) => setItems(data.items)).catch((reason) => setError(reason?.message || "No se pudo cargar.")).finally(() => setLoading(false));
    }, 220);
    return () => window.clearTimeout(timer);
  }, [query, verified]);

  return (
    <div>
      <PageHeader eyebrow="Directorio" title="Jugadores de la comunidad" description="Perfiles publicos de GRIID. Filtra por nombre, equipo o cuentas verificadas." />
      <Card className="directory-toolbar">
        <div className="input-icon"><Icon name="search" size={18} /><Input value={query} onChange={(event) => setQuery(event.target.value)} placeholder="Nombre, equipo..." /></div>
        <label className="check-row"><input type="checkbox" checked={verified} onChange={(event) => setVerified(event.target.checked)} /> Solo verificados</label>
        <span className="muted small">{items.length} perfiles</span>
      </Card>
      {loading ? <Spinner label="Cargando directorio..." /> : error ? <ErrorBox message={error} /> : items.length ? (
        <div className="directory-grid">
          {items.map((person) => (
            <Link to={`/u/${person.id}`} className="directory-card" key={person.id}>
              <div className="directory-cover" style={{ backgroundImage: `url(${coverFor(person)})` }} />
              <Avatar user={person} size={58} />
              <strong>{person.display_name}{person.is_verified ? <Icon name="check" size={13} className="verified" /> : null}</strong>
              <small>{person.squad || "Jugador GRIID"}</small>
              <span>{person.country || "LATAM"} · {person.followers_count} seguidores</span>
            </Link>
          ))}
        </div>
      ) : <Empty icon="users" title="Sin perfiles" body="Prueba con otro nombre o desactiva el filtro de verificados." />}
    </div>
  );
}
