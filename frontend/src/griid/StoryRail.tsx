import { useState } from "react";
import { api, avatarFor, relative, type Story } from "../lib/api";
import { Ms } from "./ui";

export function StoryRail({ stories, onCreate }: { stories: Story[]; onCreate?: () => void }) {
  const [open, setOpen] = useState<Story | null>(null);
  const view = (story: Story) => {
    setOpen(story);
    void api.viewStory(story.id).catch(() => undefined);
  };
  return (
    <>
      <div className="scroll-x">
        <button type="button" className="story" onClick={onCreate}>
          <span className="avatar-ring" style={{ background: "var(--surface-high)", padding: 2 }}><span className="avatar" style={{ width: 52, height: 52, display: "grid", placeItems: "center", background: "var(--surface)" }}><Ms name="add" size={22} /></span></span>
          <small>Tu historia</small>
        </button>
        {stories.map((story) => (
          <button type="button" className="story" key={story.id} onClick={() => view(story)}>
            <span className="avatar-ring"><img className="avatar" src={story.media_url || avatarFor(story.author)} alt="" style={{ width: 52, height: 52 }} /></span>
            <small>{story.author.display_name}</small>
          </button>
        ))}
        {!stories.length ? <div className="card-soft" style={{ minWidth: 210, padding: 12, fontSize: 11, color: "var(--muted)" }}>Aún no hay historias activas. Comparte una jugada real.</div> : null}
      </div>
      {open ? (
        <div className="modal-backdrop" onClick={() => setOpen(null)}>
          <div className="modal" onClick={(event) => event.stopPropagation()} style={{ background: "#08080a" }}>
            <div className="modal-head"><div className="row"><img className="avatar" src={avatarFor(open.author)} alt="" width={34} height={34} /><div><strong style={{ display: "block", fontSize: 13 }}>{open.author.display_name}</strong><small style={{ color: "var(--muted-2)", fontSize: 10 }}>{relative(open.created_at)}</small></div></div><button type="button" className="icon-btn" onClick={() => setOpen(null)}><Ms name="close" size={18} /></button></div>
            <div className="modal-body">{open.media_url ? <div className="media-frame"><img src={open.media_url} alt="" /></div> : null}{open.body ? <p className="lead" style={{ marginTop: 12 }}>{open.body}</p> : null}</div>
          </div>
        </div>
      ) : null}
    </>
  );
}
