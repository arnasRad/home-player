import { useState } from "react";
import { Download, FolderPlus, Play, Plus } from "lucide-react";
import type { ActionPath } from "../../api";
import type { Library, Media } from "../../contracts";
import { Artwork, clock, Modal } from "../../ui";
import { CollectionDestination } from "../collections/CollectionPicker";

export type Run = <T = unknown>(operation: ActionPath, values?: object) => Promise<T | undefined>;
type Filter = "All" | "In progress" | "Completed" | "Failed";

export function AddDownload({ library, collection, close, run, queued }: {
  library: Library; collection: number | null; close: () => void; run: Run; queued: () => void;
}) {
  const [links, setLinks] = useState("");
  const [audio, setAudio] = useState(false);
  const [destination, setDestination] = useState(collection);
  const [saving, setSaving] = useState(false);
  return <Modal title="Add from URL" close={close}>
    <form className="form" onSubmit={(event) => {
      event.preventDefault();
      if (saving || !links.trim()) return;
      setSaving(true);
      void run("downloads", { links, audio, collection: destination }).then((result) => {
        setSaving(false);
        if (result !== undefined) queued();
      });
    }}>
      <label>YouTube links, one per line<textarea autoFocus value={links} disabled={saving}
        onChange={(event) => setLinks(event.target.value)} placeholder="https://www.youtube.com/watch?v=…" /></label>
      <label className="check"><input type="checkbox" checked={audio} disabled={saving}
        onChange={(event) => setAudio(event.target.checked)} /> Audio only</label>
      <CollectionDestination collections={library.collections} value={destination} change={setDestination} run={run} optional disabled={saving} />
      <p className="muted">Finished downloads are added to your library automatically.</p>
      {!library.downloads.owns && <p>Downloads are managed by another Home Player window.</p>}
      <button className="primary" disabled={saving || !library.downloads.owns || !links.trim()}>{saving ? "Adding…" : "Add to queue"}</button>
    </form>
  </Modal>;
}

export function Downloads({ library, run, find, add, play, open, collect }: {
  library: Library; run: Run; find: (id: string) => Media | undefined; add: () => void;
  play: (item: Media, mode: "audio" | "video") => void;
  open: (id: string) => void; collect: (ids: string[]) => void;
}) {
  const [filter, setFilter] = useState<Filter>("All");
  const [selected, select] = useState<string[]>([]);
  const [pending, setPending] = useState<number[]>([]);
  const downloads = library.downloads;
  const busyStates = ["queued", "running", "cancelling"];
  const rows = downloads.rows.filter((row) => filter === "All" || (filter === "In progress" ? busyStates.includes(row.state)
    : filter === "Completed" ? row.state === "complete" : ["failed", "cancelled"].includes(row.state)));
  const available = rows.filter((row) => row.state === "complete" && row.available && row.media).map((row) => row.media!);
  const selection = selected.filter((id) => available.includes(id));
  const allSelected = available.length > 0 && available.every((id) => selection.includes(id));
  async function transfer(operation: "downloads/retry" | "downloads/cancel", id: number) {
    setPending((current) => [...current, id]);
    await run(operation, { id });
    setPending((current) => current.filter((value) => value !== id));
  }
  return <section className="downloads-page" aria-label="Downloads">
    <div className="page-heading"><h1>Downloads</h1><div className="row">
      {downloads.paused && <button disabled={!downloads.owns} onClick={() => void run("downloads/resume")}>Resume downloads</button>}
      <button className="primary" onClick={add}><Plus size={16} />Add from URL</button>
    </div></div>
    {!downloads.owns && <p>Downloads are managed by another Home Player window.</p>}
    <div className="download-toolbar">
      <div className="row" aria-label="Filter downloads">{(["All", "In progress", "Completed", "Failed"] as const).map((value) =>
        <button key={value} aria-pressed={filter === value} onClick={() => { setFilter(value); select([]); }}>{value}</button>)}</div>
      {!!available.length && <div className="row"><label className="check"><input type="checkbox" checked={allSelected}
        onChange={() => select(allSelected ? [] : available)} />Select all available</label>
        <button disabled={!selection.length} onClick={() => collect(selection)}><FolderPlus size={16} />Add to collection{selection.length > 0 && ` (${selection.length})`}</button></div>}
    </div>
    <div className="download-list">
      {rows.map((row) => {
        const item = row.media ? find(row.media) : undefined;
        const playable = row.state === "complete" && row.available && item;
        const missing = row.state === "complete" && !row.available;
        const memberships = library.collections.filter((collection) => row.collections.includes(collection.id));
        const active = pending.includes(row.id);
        return <article key={row.id} className="download-card" aria-label={item?.title || row.title}>
          <label className="download-select"><span className="sr-only">Select {item?.title || row.title}</span>
            <input type="checkbox" disabled={!playable} checked={Boolean(row.media && selection.includes(row.media))}
              onChange={(event) => { if (row.media) select(event.target.checked ? [...selection, row.media] : selection.filter((id) => id !== row.media)); }} /></label>
          <Artwork id={row.media || `download-${row.id}`} available={Boolean(item?.artwork)} audio={row.audio} />
          <div className="download-copy"><h2>{item?.title || row.title}</h2>
            <p className="muted">{[row.audio ? "Audio · MP3" : "Video · MKV", item?.artist, item?.duration ? clock(item.duration) : ""].filter(Boolean).join(" · ")}</p>
            <p className={`download-state ${missing || row.error ? "download-problem" : ""}`} role="status">{missing ? "File unavailable" : row.state === "complete" ? "Completed" : row.state === "queued" && downloads.paused ? "Queued · waiting for resume" : row.state[0].toUpperCase() + row.state.slice(1)}
              {row.progress.some(Boolean) && ` · ${row.progress.filter(Boolean).join(" · ")}`}</p>
            <p className="muted">{memberships.length ? `${row.state === "complete" ? "In" : "Destination"} · ${memberships.map((collection) => collection.name).join(", ")}`
              : row.state === "complete" ? "Library only" : "Destination · Library only"}</p>
            {row.error && <p role="alert" className="download-problem">{row.error}</p>}
            <div className="row download-actions">
              {row.state === "complete" && <>
                <button className="primary" disabled={!playable} onClick={() => { if (playable) play(item, row.audio ? "audio" : "video"); }}><Play size={15} />Play</button>
                <button disabled={!playable} onClick={() => row.media && collect([row.media])}><FolderPlus size={15} />Add to collection</button>
                <button disabled={!item} onClick={() => row.media && open(row.media)}>Show in library</button>
              </>}
              {(missing || ["failed", "cancelled"].includes(row.state)) && <button disabled={!downloads.owns || active}
                onClick={() => void transfer("downloads/retry", row.id)}><Download size={15} />{missing ? "Download again" : "Retry"}</button>}
              {["queued", "running"].includes(row.state) && <button disabled={!downloads.owns || active}
                onClick={() => void transfer("downloads/cancel", row.id)}>Cancel transfer</button>}
            </div>
          </div>
        </article>;
      })}
      {!rows.length && <p className="empty">{downloads.rows.length ? "No downloads match this filter." : "Your downloads will appear here. Use Add from URL to get started."}</p>}
    </div>
  </section>;
}
