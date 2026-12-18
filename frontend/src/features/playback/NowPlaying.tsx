import { Minimize, Music2 } from "lucide-react";
import type { Media, Playback } from "../../contracts";
import { hue } from "../../ui";

/** Listening view that fills the app window or the monitor. The transport stays visible below it. */
export function NowPlaying({ state, item, upcoming, exit, fullscreen }: {
  state: Playback; item?: Media; upcoming: Media[]; exit: () => void; fullscreen: () => void;
}) {
  const id = state.id ?? "";
  const source = `/api/artwork/${id}`;
  const credits = [item?.artist, item?.album, item?.year].filter(Boolean).join(" · ");
  return <section className="listening-view" aria-label="Now playing" style={{ "--hue": hue(id) } as React.CSSProperties}>
    <img key={`backdrop-${id}`} className="listening-backdrop" src={source} alt=""
      onError={(event) => { event.currentTarget.hidden = true; }} />
    <button className="listening-exit" onClick={exit}><Minimize size={16} />{state.fullscreen ? "Exit full screen" : "Exit cinema mode"}</button>
    <div className="listening-art" aria-hidden="true" onDoubleClick={fullscreen}>
      <img key={id} src={source} alt="" onError={(event) => { event.currentTarget.hidden = true; }} />
      <span><Music2 size={96} strokeWidth={1} /></span>
    </div>
    <div className="listening-copy">
      <h1>{state.title}</h1>
      {credits && <p>{credits}</p>}
    </div>
    {upcoming.length > 0 && <div className="listening-next"><h2>Up next</h2>
      <ol>{upcoming.map((track) => <li key={track.id}><span>{track.title}</span>{track.artist && <small>{track.artist}</small>}</li>)}</ol>
    </div>}
  </section>;
}
