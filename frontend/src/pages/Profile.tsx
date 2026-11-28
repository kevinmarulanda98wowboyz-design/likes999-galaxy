import { useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import { api, coverFor, type User } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { PostCard } from "../components/PostCard";
import { StoryRail } from "../components/StoryRail";
import { Icon } from "../components/Icon";
import { Avatar, Button, Card, Empty, ErrorBox, Spinner, useAsync } from "../components/UI";

export function ProfilePage() {
  const { id } = useParams();
  const userId = Number(id);
  const { user } = useSession();
  const { push } = useToast();
  const navigate = useNavigate();
  const { data, loading, error, reload } = useAsync(() => api.profile(userId), [userId, user?.id]);
  const [following, setFollowing] = useState(false);
  const [busy, setBusy] = useState(false);

  if (loading) return <Spinner label="Cargando perfil..." />;
  if (error || !data) return <ErrorBox message={error || "No se pudo cargar el perfil."} onRetry={reload} />;

  const person = data.profile;
  const isFollowing = following || data.is_following;

  const toggleFollow = async () => {
    if (!user) { navigate("/entrar"); return; }
    setBusy(true);
    try {
      if (isFollowing) await api.unfollow(person.id);
      else await api.follow(person.id);
      setFollowing(!isFollowing);
      push(isFollowing ? "Dejaste de seguir a este jugador." : "Ahora sigues a este jugador.", "success");
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo actualizar.", "error");
    } finally {
      setBusy(false);
    }
  };

  const openChat = async () => {
    if (!user) { navigate("/entrar"); return; }
    try {
      const result = await api.startConversation(person.id);
      navigate(`/chat/${result.conversation.id}`);
    } catch (reason) {
      push(reason instanceof Error ? reason.message : "No se pudo abrir el chat.", "error");
    }
  };

  return (
    <div className="profile-page">
      <section className="profile-cover" style={{ backgroundImage: `url(${coverFor(person)})` }}>
        <div className="profile-cover-shade" />
        <div className="profile-identity">
          <Avatar user={person} size={112} />
          <div>
            <span className="eyebrow">Perfil GRIID</span>
            <h1>{person.display_name}{person.is_verified ? <Icon name="check" size={18} className="verified" /> : null}</h1>
            <p>{person.bio || "Jugador de Free Fire construyendo su historia en GRIID."}</p>
            <div className="profile-meta">
              <span><Icon name="globe" size={15} /> {person.country || "LATAM"}</span>
              <span><Icon name="gamepad" size={15} /> {person.main_mode || "Battle Royale"}</span>
              <span><Icon name="shield" size={15} /> {person.squad || "Sin escuadra"}</span>
            </div>
          </div>
        </div>
        <div className="profile-actions">
          {data.is_owner ? <Link to="/ajustes" className="btn btn-secondary btn-md"><Icon name="settings" size={16} /> Editar perfil</Link> : (
            <>
              <Button variant={isFollowing ? "secondary" : "primary"} loading={busy} onClick={() => void toggleFollow()}>{isFollowing ? "Siguiendo" : "Seguir"}</Button>
              <Button variant="secondary" icon="chat" onClick={() => void openChat()}>Mensaje</Button>
            </>
          )}
        </div>
      </section>

      <div className="profile-stats">
        <div><strong>{person.followers_count}</strong><span>Seguidores</span></div>
        <div><strong>{person.following_count}</strong><span>Siguiendo</span></div>
        <div><strong>{person.likes_received_count}</strong><span>Me gusta</span></div>
        <div><strong>{data.activity?.posts || 0}</strong><span>Publicaciones</span></div>
      </div>

      <div className="profile-layout">
        <div className="profile-main">
          {data.restricted ? <Empty icon="lock" title="Perfil privado" body="Sigue a este jugador para ver sus publicaciones." /> : (
            <>
              <StoryRail stories={data.stories} onCreated={reload} />
              <div className="section-head"><div><span className="eyebrow">Actividad</span><h2>Publicaciones</h2></div></div>
              {data.posts.length ? data.posts.map((post) => <PostCard key={post.id} post={post} />) : <Empty icon="message" title="Sin publicaciones todavia" body="Cuando publique algo, aparecera aqui." />}
            </>
          )}
        </div>
        <aside className="profile-rail">
          <Card>
            <div className="rail-head"><span className="eyebrow">Ficha</span><Icon name="user" size={18} /></div>
            <dl className="profile-facts">
              <div><dt>UID</dt><dd>{person.game_uid || "No declarado"}</dd></div>
              <div><dt>Estilo</dt><dd>{person.play_style || "No declarado"}</dd></div>
              <div><dt>Modo</dt><dd>{person.main_mode || "No declarado"}</dd></div>
              <div><dt>Desde</dt><dd>{person.created_at ? new Date(person.created_at).toLocaleDateString("es-CO") : "GRIID 2.0"}</dd></div>
            </dl>
          </Card>
          <Card>
            <div className="rail-head"><span className="eyebrow">Actividad</span></div>
            <div className="mini-stats">
              <span><strong>{data.activity?.posts || 0}</strong> posts</span>
              <span><strong>{data.activity?.comments || 0}</strong> comentarios</span>
              <span><strong>{data.activity?.likes_given || 0}</strong> reacciones</span>
            </div>
          </Card>
        </aside>
      </div>
    </div>
  );
}
