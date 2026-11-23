import { useState } from "react";
import { Link } from "react-router-dom";
import { api, asset, formatDate, type Story } from "../lib/api";
import { useSession } from "../lib/session";
import { useToast } from "../lib/toast";
import { Icon } from "./Icon";
import { Avatar, Button, Input, Modal, Textarea } from "./UI";

export function StoryRail({ stories, onCreated }: { stories: Story[]; onCreated?: () => void }) {
  const { user } = useSession();
  const { push } = useToast();
  const [active, setActive] = useState<Story | null>(null);
  const [creating, setCreating] = useState(false);
  const [body, setBody] = useState("");
  const [busy, setBusy] = useState(false);

  const open = async (story: Story) => {
    setActive(story);
    if (user && !story.viewed) {
      try { await api.viewStory(story.id); } catch { /* viewing is best effort */ }
    }
  };

  const create = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!body.trim()) return;
    setBusy(true);
    try {
      await api.createStory({ body: body.trim() });
      setBody("");
      setCreating(false);
      push("Historia publicada por 24 horas.", "success");
      onCreated?.();
    } catch (error) {
      push(error instanceof Error ? error.message : "No se pudo publicar la historia.", "error");
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className="story-section">
      <div className="section-head">
        <div><span className="eyebrow">Ahora</span><h2>Historias de la comunidad</h2></div>
        {user ? <Button size="sm" variant="secondary" icon="plus" onClick={() => setCreating(true)}>Tu historia</Button> : null}
      </div>
      <div className="story-rail">
        {user ? (
          <button className="story-item story-create" type="button" onClick={() => setCreating(true)}>
            <span className="story-ring"><Avatar user={user} size={58} /></span>
            <span className="story-name">Crear</span>
          </button>
        ) : null}
        {stories.map((story) => (
          <button className={`story-item ${story.viewed ? "viewed" : ""}`} type="button" key={story.id} onClick={() => void open(story)}>
            <span className="story-ring"><Avatar user={story.author} size={58} /></span>
            <span className="story-name">{story.author.display_name.split(" ")[0]}</span>
          </button>
        ))}
        {!stories.length && !user ? <p className="muted small">Las historias apareceran aqui.</p> : null}
      </div>

      <Modal open={creating} onClose={() => setCreating(false)} title="Nueva historia">
        <form onSubmit={create} className="stack">
          <Textarea value={body} onChange={(event) => setBody(event.target.value)} maxLength={280} placeholder="¿Que esta pasando en tu lobby?" rows={4} />
          <p className="muted small">La historia dura 24 horas. Puedes subir una imagen desde la comunidad y pegarla como URL.</p>
          <Button type="submit" loading={busy}>Publicar historia</Button>
        </form>
      </Modal>

      <Modal open={Boolean(active)} onClose={() => setActive(null)} title={active ? `Historia de ${active.author.display_name}` : "Historia"}>
        {active ? (
          <div className="story-view">
            <div className="story-view-head"><Avatar user={active.author} size={42} /><div><strong>{active.author.display_name}</strong><small>{formatDate(active.created_at)}</small></div></div>
            {active.media_url ? <img src={active.media_url} alt="" /> : <div className="story-text">{active.body}</div>}
            <Link to={`/u/${active.author.id}`} className="btn btn-secondary btn-sm" onClick={() => setActive(null)}>Ver perfil <Icon name="arrow" size={15} /></Link>
          </div>
        ) : null}
      </Modal>
    </section>
  );
}

