import { useState } from "react";
import type { Library, Media } from "../../contracts";
import { Play, Plus } from "lucide-react";
import { Artwork, clock, Shelf } from "../../ui";

export type OpenMedia = (item: Media, mode: "audio" | "video", resume?: boolean) => void;

export function Browse({ library, page, find, open, openSeries, add, folders, context, collect }: {
  library: Library; page: string; find: (id: string) => Media | undefined; open: OpenMedia;
  openSeries: (title: string) => void; add: () => void; folders: () => void;
  collect: (ids: string[]) => void;
  context: (item: Media, mode: "audio" | "video", x: number, y: number) => void;
}) {
  const [selected, select] = useState<string[]>([]);
  function toggle(id: string) {
    select((current) => current.includes(id) ? current.filter((value) => value !== id) : [...current, id]);
  }
  const selection = selected.filter((id) => find(id)?.available);
  const selectionAction = <button disabled={!selection.length} onClick={() => collect(selection)}>Add to collection{selection.length > 0 && ` (${selection.length})`}</button>;
  const featured = library.featured && find(library.featured);
  function card(id: string, label?: string, audio = false, resume = false, series?: string | null) {
    const item = find(id);
    if (!item) return null;
    const position = audio ? item.audioPosition : item.videoPosition;
    const secondary = series ? "Browse episodes" : !item.available ? "File unavailable"
      : resume && position ? `Resume at ${clock(position)}` : resume && item.series ? "Next episode"
      : audio ? item.artist || item.album : item.watched ? "Watched" : item.duration ? clock(item.duration) : "";
    const status = item.prepared === "needs_input" ? "Needs a hint"
      : item.prepared === "processing" ? "Preparing…" : item.prepared === "queued" ? "Queued" : "";
    const button = <button key={id} className={`card ${audio ? "music-card" : ""}`} title={label || item.title}
      onClick={() => series ? openSeries(series) : open(item, audio ? "audio" : "video", resume)}
      onContextMenu={(event) => { event.preventDefault(); context(item, audio ? "audio" : "video", event.clientX, event.clientY); }}>
      <Artwork id={id} available={item.artwork} audio={audio} />
      <strong>{label || item.title}</strong>
      <small>{[secondary, status].filter(Boolean).join(" · ")}</small>
    </button>;
    if (page !== "videos" || series) return button;
    return <div key={id} className="selectable-card">
      <label className="media-select"><span className="sr-only">Select {label || item.title}</span>
        <input type="checkbox" disabled={!item.available} checked={selected.includes(id)} onChange={() => toggle(id)} /></label>
      {button}
    </div>;
  }
  if (page === "home") {
    const watching = library.watching.filter((item) => item.id !== library.featured);
    return <>
      <h1 className="sr-only">Home</h1>
      {featured && <section className="featured" aria-label="Continue watching">
        <button className="hero" aria-label={`${featured.videoPosition ? "Resume" : "Play next episode"} ${featured.title}`}
          onClick={() => open(featured, "video", true)} onContextMenu={(event) => {
            event.preventDefault(); context(featured, "video", event.clientX, event.clientY);
          }}>
          {featured.artwork && <img src={`/api/artwork/${featured.id}?variant=hero`} alt="" onError={(event) => { event.currentTarget.hidden = true; }} />}
          <div className="hero-copy">
            <span className="hero-eyebrow">Continue watching</span>
            <strong>{featured.series || featured.title}</strong>
            {featured.series && <span>{featured.title} · S{featured.season} E{featured.episode}</span>}
            <span className="hero-play"><Play size={16} fill="currentColor" strokeWidth={0} />{featured.videoPosition ? `Resume at ${clock(featured.videoPosition)}` : "Play next episode"}</span>
            {!!(featured.videoPosition && featured.duration) && <progress max={featured.duration!} value={featured.videoPosition} />}
          </div>
        </button>
      </section>}
      {!!watching.length && <Shelf title={featured ? "More to continue" : "Continue watching"}>
        {watching.map(({ id, label }) => card(id, label, false, true))}</Shelf>}
      {!!library.listening.length && <Shelf title="Continue listening">
        {library.listening.map((id) => card(id, undefined, true, true))}</Shelf>}
      {!!library.recentVideos.length && <Shelf title="Recently added videos">
        {library.recentVideos.map(({ id, label, series }) => card(id, label, false, false, series))}</Shelf>}
      {!!library.recentMusic.length && <Shelf title="Recently added music">
        {library.recentMusic.map((id) => card(id, undefined, true))}</Shelf>}
      {!library.items.length && <div className="empty">
        <p>{library.scanning ? "Scanning your library…" : "Add videos or a library folder to get started."}</p>
        {!library.scanning && <div className="row"><button className="primary" onClick={add}>Add videos</button><button onClick={folders}>Library folders</button></div>}
      </div>}
    </>;
  }
  if (page === "videos") {
    return <>
      <div className="page-heading"><h1>Videos</h1><div className="row">{selectionAction}<button className="primary" onClick={add}><Plus size={16} />Add files</button></div></div>
      {!!library.watchingAll.length && <Shelf title="Continue watching">{library.watchingAll.map(({ id, label }) => card(id, label, false, true))}</Shelf>}
      {!!library.series.length && <Shelf title="Series">{library.series.map(({ art, name }) => card(art, name, false, false, name))}</Shelf>}
      {!!library.videos.length && <Shelf title="Movies and videos">{library.videos.map((id) => card(id))}</Shelf>}
      {!library.videos.length && !library.series.length && <div className="empty">
        <p>Add a folder to see your videos here.</p><button onClick={folders}>Add a library folder</button>
      </div>}
    </>;
  }
  const name = decodeURIComponent(page.slice("series/".length));
  const series = library.series.find((group) => group.name === name);
  if (!series) return <p>No episodes are available in this series.</p>;
  const seasons = [...new Set(series.episodes.map((episode) => episode.season))];
  const next = series.continue ? find(series.continue) : series.episodes.map(({ id }) => find(id)).find((item) => item && !item.watched);
  const target = next || find(series.episodes[0].id);
  const label = (id: string) => series.episodes.find((episode) => episode.id === id)?.label;
  return <>
    <div className="row library-selection">{selectionAction}</div>
    <section className="series-hero">
      <img src={`/api/artwork/${series.art}?variant=hero`} alt="" onError={(event) => { event.currentTarget.hidden = true; }} />
      <div className="series-hero-copy">
        <span className="hero-eyebrow">Series · {seasons.length} {seasons.length === 1 ? "season" : "seasons"} · {series.episodes.length} episodes</span>
        <h1>{series.name}</h1>
        {series.description && <p className="summary">{series.description}</p>}
        {target && <div className="row"><button className="primary" onClick={() => open(target, "video", true)}>
          <Play size={16} fill="currentColor" strokeWidth={0} />{target.videoPosition ? "Continue watching" : "Play"}
          {target.season != null && target.episode != null && ` S${target.season} E${target.episode}`}</button></div>}
      </div>
    </section>
    {seasons.map((season) => <section key={season} className="season" aria-label={`Season ${season}`}>
      <h2>Season {season}</h2>
      <div className="episodes">
        {series.episodes.filter((episode) => episode.season === season).map(({ id }) => {
          const item = find(id);
          if (!item) return null;
          const progress = item.videoPosition && item.duration ? Math.min(100, item.videoPosition / item.duration * 100) : item.watched ? 100 : 0;
          return <div key={id} className="selectable-episode"><label className="check"><span className="sr-only">Select {item.title}</span>
            <input type="checkbox" disabled={!item.available} checked={selected.includes(id)} onChange={() => toggle(id)} /></label>
            <button className="episode" aria-current={target?.id === id ? "true" : undefined}
            onClick={() => open(item, "video", true)}
            onContextMenu={(event) => { event.preventDefault(); context(item, "video", event.clientX, event.clientY); }}>
            <span className="episode-number">{item.episode ?? ""}</span>
            <span className="episode-art"><Artwork id={id} available={item.artwork} />
              {progress > 0 && <span className="episode-progress" style={{ width: `${progress}%` }} />}</span>
            <span className="episode-copy"><strong>{item.title || label(id)}</strong>
              {item.description && <small>{item.description}</small>}</span>
            <small className="episode-status">{!item.available ? "File unavailable" : item.watched ? "Watched"
              : item.videoPosition ? `Resume at ${clock(item.videoPosition)}` : item.duration ? clock(item.duration) : ""}</small>
          </button></div>;
        })}
      </div>
    </section>)}
  </>;
}
