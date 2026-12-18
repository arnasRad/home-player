import { useState } from "react";
import type { Collection, Media } from "../../contracts";
import { Artwork, clock } from "../../ui";
import type { OpenMedia } from "../library/Browse";

export function Tracks({ collection, tracks, active, open, add, details, context, reorder, collect, changeMode }: {
  collection?: Collection; tracks: Media[]; active: boolean; open: OpenMedia;
  add: () => void; details: (item: Media, mode: "audio" | "video") => void;
  context: (item: Media, mode: "audio" | "video", x: number, y: number, selection: string[]) => void;
  reorder: (ids: string[]) => void;
  collect: (ids: string[]) => void;
  changeMode: (ids: string[], mode: "audio" | "video") => void;
}) {
  const [selected, select] = useState<string[]>([]);
  const [anchor, setAnchor] = useState<string | null>(null);
  const [dragging, drag] = useState<string | null>(null);
  const current = selected.map((id) => tracks.find((track) => track.id === id)).filter((item): item is Media => Boolean(item));
  const mode = (item: Media) => collection?.modes[item.id] ?? "audio";
  const position = (item: Media) => mode(item) === "video" ? item.videoPosition : item.audioPosition;
  const resume = tracks.find((track) => track.available && position(track));
  function choose(id: string, range: boolean, add: boolean) {
    if (range && anchor) {
      const first = tracks.findIndex((track) => track.id === anchor);
      const last = tracks.findIndex((track) => track.id === id);
      select(tracks.slice(Math.min(first, last), Math.max(first, last) + 1).map((track) => track.id));
    } else {
      select(add ? selected.includes(id) ? selected.filter((item) => item !== id) : [...selected, id] : [id]);
      setAnchor(id);
    }
  }
  return <section>
    <div className="page-heading"><h1>{collection?.name || "Music"}</h1><div className="row">
      {resume && !active && <button className="primary" onClick={() => open(resume, mode(resume), true)}>Resume</button>}
      {current.length === 1 && <button onClick={() => details(current[0], mode(current[0]))}>Details</button>}
      <button disabled={!current.some((item) => item.available)} onClick={() => collect(current.filter((item) => item.available).map((item) => item.id))}>Add to collection</button>
      {collection && <button className="primary" onClick={add}>Add files</button>}
    </div></div>
    {collection && (collection.artwork || collection.description) && <div className="collection-summary">
      {collection.artwork && <Artwork id={`collection-${collection.id}`} available audio />}
      {collection.description && <p>{collection.description}</p>}
    </div>}
    <div className="tracks" aria-label="Tracks and collection order" role="listbox" aria-multiselectable
      data-drop={collection?.id}>
      {tracks.map((item) => <div key={item.id} tabIndex={0} role="option" aria-selected={selected.includes(item.id)}
        draggable={Boolean(collection)} className={`track ${collection ? "collection-track" : ""}`}
        onClick={(event) => { if (!(event.target as HTMLElement).closest("select, button")) choose(item.id, event.shiftKey, event.ctrlKey || event.metaKey); }}
        onDoubleClick={() => open(item, mode(item), true)}
        onKeyDown={(event) => {
          if (event.target !== event.currentTarget) return;
          if (event.key === "Enter") open(item, mode(item), true);
          if (event.key === " ") { event.preventDefault(); choose(item.id, event.shiftKey, event.ctrlKey); }
        }}
        onContextMenu={(event) => {
          event.preventDefault();
          context(item, mode(item), event.clientX, event.clientY, selected.includes(item.id) ? selected : [item.id]);
        }}
        onDragStart={(event) => { drag(item.id); event.dataTransfer.setData("text/x-home-player-track", item.id); }}
        onDragEnd={() => drag(null)}
        onDragOver={(event) => { if (dragging) event.preventDefault(); }}
        onDrop={(event) => {
          if (!dragging || dragging === item.id) return;
          event.preventDefault();
          const ids = tracks.map((track) => track.id);
          const moving = selected.includes(dragging) ? ids.filter((id) => selected.includes(id)) : [dragging];
          if (moving.includes(item.id)) return;
          const remaining = ids.filter((id) => !moving.includes(id));
          remaining.splice(remaining.indexOf(item.id), 0, ...moving);
          reorder(remaining);
          drag(null);
        }}>
        <Artwork id={item.id} available={item.artwork} audio={item.kind === "audio"} /><strong>{item.title}</strong>
        <span>{item.artist || item.name}</span>
        <small>{!item.available ? "Unavailable" : position(item) ? `Resume at ${clock(position(item))}` : clock(item.duration || 0)}{item.prepared === "needs_input" ? " · Needs a hint" : ""}</small>
        {collection && (item.kind === "video" ? <select aria-label={`Playback mode for ${item.title}`} value={mode(item)}
          onDoubleClick={(event) => event.stopPropagation()} onChange={(event) => changeMode([item.id], event.target.value as "audio" | "video")}>
          <option value="video">Watch</option><option value="audio">Listen</option>
        </select> : <span className="muted">Listen</span>)}
      </div>)}
      {!tracks.length && <p className="empty">{collection ? "Add downloaded items with Add to collection, or use Add files." : "Add a music folder or create a collection."}</p>}
    </div>
    {!!tracks.length && <p className="muted">{collection ? "Drop files to add them. Drag tracks to reorder." : `${tracks.length} tracks`}</p>}
  </section>;
}
