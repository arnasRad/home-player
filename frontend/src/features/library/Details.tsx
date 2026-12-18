import { useState } from "react";
import type { Media } from "../../contracts";
import type { NativeDesktop } from "../../native";
import { Play } from "lucide-react";
import { Artwork, Modal } from "../../ui";

export function Details({ item, mode, native, play, playMode, collect, edit, prepare, hint }: {
  item: Media; mode: "audio" | "video"; native: NativeDesktop; play: () => void; playMode: (mode: "audio" | "video") => void;
  collect: () => void; edit: () => void; prepare: () => void; hint: (value: string) => void;
}) {
  const [clue, setClue] = useState("");
  return <section className="details">
    {mode === "video" && item.artwork && <img className="details-backdrop" src={`/api/artwork/${item.id}?variant=hero`} alt=""
      onError={(event) => { event.currentTarget.hidden = true; }} />}
    <Artwork id={item.id} available={item.artwork} audio={mode === "audio"} />
    <div><h1>{item.title}</h1>
      <p className="muted">{[
        item.series && `${item.series} · S${item.season}E${item.episode}`, item.year, item.artist, item.album,
      ].filter(Boolean).join(" · ")}</p>
      {item.description && <p className="summary">{item.description}</p>}
      <div className="row">
        <button className="primary" disabled={!item.available} onClick={play}>
          <Play size={16} fill="currentColor" strokeWidth={0} />{(mode === "audio" ? item.audioPosition : item.videoPosition) ? "Resume" : "Play"}</button>
        {item.kind === "video" && <button disabled={!item.available} onClick={() => playMode(mode === "video" ? "audio" : "video")}>{mode === "video" ? "Listen" : "Watch"}</button>}
        <button disabled={!item.available} onClick={collect}>Add to collection</button>
        <button onClick={edit}>Edit details</button><button onClick={() => native.reveal(item.id)}>Show in Files</button>
        {item.source && <button onClick={() => native.source(item.source!)}>Open source</button>}
        {item.youtube && !item.prepared && <button onClick={prepare}>Prepare with Codex</button>}
      </div>
      <p className="muted">{item.name}{!item.available && " · File unavailable"}</p>
      {item.prepared === "queued" && <p>Waiting for Codex preparation.</p>}
      {item.prepared === "processing" && <p>Codex is preparing this file.</p>}
      {item.prepared === "failed" && <p role="alert">{item.preparationMessage}</p>}
      {item.prepared === "needs_input" && <form onSubmit={(event) => { event.preventDefault(); hint(clue); }}>
        <label>What is this file?<input value={clue} onChange={(event) => setClue(event.target.value)} /></label>
        <div className="row"><button disabled={!clue.trim()}>Send hint</button><button type="button" onClick={() => hint("")}>Skip</button></div>
      </form>}
    </div>
  </section>;
}

export function EditDetails({ item, native, close, save }: {
  item: Media; native: NativeDesktop; close: () => void; save: (values: Record<string, unknown>) => void;
}) {
  const [art, setArt] = useState<string | null>();
  return <Modal title="Edit details" close={close}><form className="form" onSubmit={(event) => {
    event.preventDefault();
    const changes: Record<string, unknown> = {};
    for (const [key, raw] of new FormData(event.currentTarget).entries()) {
      const value = String(raw).trim();
      const next = ["year", "season", "episode"].includes(key) ? value ? Number(value) : null
        : value || (key === "description" ? "" : null);
      const previous = item[key as keyof Media];
      if ((previous ?? null) !== next && !(previous == null && next === "")) changes[key] = next;
    }
    if (art !== undefined) changes.artwork = art;
    save(changes);
  }}>
    <label>Display title<input name="title" defaultValue={item.title} required /></label>
    <label>Description<textarea name="description" defaultValue={item.description || ""} /></label>
    <label>Year<input name="year" type="number" min="1800" max="2200" defaultValue={item.year ?? ""} /></label>
    {item.kind === "video" ? <>
      <label>Series<input name="series" defaultValue={item.series || ""} /></label>
      <div className="row"><label>Season<input name="season" type="number" min="0" max="9999" defaultValue={item.season ?? ""} /></label>
        <label>Episode<input name="episode" type="number" min="0" max="9999" defaultValue={item.episode ?? ""} /></label></div>
    </> : <>
      <label>Artist<input name="artist" defaultValue={item.artist || ""} /></label>
      <label>Album<input name="album" defaultValue={item.album || ""} /></label>
    </>}
    <div className="row"><button type="button" onClick={() => native.chooseImage((path) => path && setArt(path))}>Choose image</button>
      <button type="button" onClick={() => setArt(null)}>Use fallback</button>
      {art !== undefined && <span>{art ? "Image selected" : "Using fallback"}</span>}</div>
    <button className="primary">Save</button>
  </form></Modal>;
}
