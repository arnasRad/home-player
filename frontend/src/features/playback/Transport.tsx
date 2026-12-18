import { useState } from "react";
import { Film, Maximize, Minimize, Music2, Pause, Play, RectangleHorizontal, RotateCcw, RotateCw, SkipBack, SkipForward, Square, Volume2 } from "lucide-react";
import type { Playback } from "../../contracts";
import { clock } from "../../ui";

export type Command = (action: string, value?: number) => void;

export function Transport({ state, jump, subtitle, command, fullscreen, cinema, toggleCinema }: {
  state: Playback; jump: number; subtitle?: string; command: Command; fullscreen: () => void;
  cinema: boolean; toggleCinema: () => void;
}) {
  const [preview, setPreview] = useState<number | null>(null);
  if (!state.active) return null;
  const external = state.mode === "external";
  const shown = preview ?? state.position;
  const view = cinema ? "Exit cinema mode" : "Cinema mode";
  const summary = <>
    {state.id && <span className="thumb" aria-hidden="true">
      {state.mode === "audio" ? <Music2 size={20} /> : <Film size={20} />}
      <img key={state.id} src={`/api/artwork/${state.id}`} alt="" onError={(event) => { event.currentTarget.hidden = true; }} />
    </span>}
    <span className="now-playing-copy">
      <strong title={state.title}>{state.title}</strong>
      {external ? <small>Playing in mpv {state.duration > 0 && `· ${clock(state.position)} / ${clock(state.duration)}`}</small>
        : subtitle && <small>{subtitle}</small>}
    </span>
  </>;
  return <footer className="transport" aria-label="Playback controls">
    {state.mode === "audio" && !cinema && !state.fullscreen
      ? <button className="now-playing" aria-label={`Open cinema mode: ${state.title}`} title="Cinema mode (T)" onClick={toggleCinema}>{summary}</button>
      : <div className="now-playing">{summary}</div>}
    <div className="transport-center">
      {!external && <div className="transport-row">
        {(state.mode === "audio" || state.collection !== null) && <button aria-label={state.mode === "audio" ? "Previous track" : "Previous item"} disabled={!state.previous} onClick={() => command("previous")}>
          <SkipBack size={18} /></button>}
        <button className="jump" aria-label={`Back ${jump} seconds`} disabled={!state.seekable} onClick={() => command("jump", -1)}>
          <RotateCcw size={22} strokeWidth={1.6} /><b aria-hidden="true">{jump}</b></button>
        <button className="play" aria-label={state.playing ? "Pause" : "Play"} onClick={() => command("pause")}>
          {state.playing ? <Pause size={18} fill="currentColor" strokeWidth={0} /> : <Play size={18} fill="currentColor" strokeWidth={0} />}</button>
        <button className="jump" aria-label={`Forward ${jump} seconds`} disabled={!state.seekable} onClick={() => command("jump", 1)}>
          <RotateCw size={22} strokeWidth={1.6} /><b aria-hidden="true">{jump}</b></button>
        {(state.mode === "audio" || state.collection !== null) && <button aria-label={state.mode === "audio" ? "Next track" : "Next item"} disabled={!state.next} onClick={() => command("next")}>
          <SkipForward size={18} /></button>}
      </div>}
      {!external && <div className="timeline"><time>{clock(shown)}</time>
        <input aria-label="Timeline" type="range" min="0" max={state.duration || 1} step="0.1"
          disabled={!state.seekable} value={Math.min(shown, state.duration || 1)}
          onPointerDown={(event) => { event.currentTarget.setPointerCapture(event.pointerId); setPreview(+event.currentTarget.value); }}
          onPointerUp={(event) => { command("seek", +event.currentTarget.value); setPreview(null); }}
          onPointerCancel={() => setPreview(null)}
          onChange={(event) => {
            const value = +event.target.value;
            if (preview === null) command("seek", value);
            else setPreview(value);
          }}
        />
        <time>{(state.fullscreen || cinema) && state.mode === "audio" ? `-${clock(Math.max(0, state.duration - shown))}` : clock(state.duration)}</time></div>}
    </div>
    <div className="transport-side">
      {!external && <label className="volume"><Volume2 size={18} aria-hidden="true" /><span className="sr-only">Volume</span>
        <input type="range" min="0" max="100" value={state.volume} onChange={(event) => command("volume", +event.target.value)} /></label>}
      {!external && !state.fullscreen && <button aria-label={view} title={`${view} (T)`} aria-pressed={cinema} onClick={toggleCinema}>
        <RectangleHorizontal size={16} /></button>}
      {state.mode === "audio" && !state.fullscreen && <button aria-label="Full screen" title="Full screen (F11)" onClick={fullscreen}>
        <Maximize size={16} /></button>}
      {state.mode === "video" && <button aria-label={state.fullscreen ? "Exit full screen" : "Full screen"}
        title={state.fullscreen ? "Exit full screen (Esc)" : "Full screen (F11)"} onClick={fullscreen}>
        {state.fullscreen ? <Minimize size={16} /> : <Maximize size={16} />}</button>}
      <button aria-label="Stop" title="Stop" onClick={() => command("stop")}><Square size={15} fill="currentColor" strokeWidth={0} /></button>
    </div>
  </footer>;
}
