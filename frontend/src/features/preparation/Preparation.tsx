import type { Library } from "../../contracts";
import { Modal } from "../../ui";
import type { Run } from "../downloads/Downloads";

const labels: Record<string, string> = {
  queued: "Queued", processing: "Preparing…", needs_input: "Needs a hint",
  complete: "Prepared", skipped: "Skipped", failed: "Failed",
};

export function preparationAttention(state: Library["preparation"]) {
  const reasons = [];
  if (state.counts.needs_input) reasons.push(`${state.counts.needs_input} need a hint`);
  if (state.counts.failed) reasons.push(`${state.counts.failed} failed`);
  if (state.error) reasons.push(state.error);
  else if (state.paused && state.counts.queued) reasons.push("Processing paused");
  return reasons.join(" · ");
}

export function Preparation({ state, close, open, run }: {
  state: Library["preparation"]; close: () => void; open: (id: string) => void; run: Run;
}) {
  return <Modal title="Library preparation" close={close}>
    {state.error && <p role="alert">{state.error}</p>}
    {!state.owns && <p>Another Home Player window is handling preparation.</p>}
    {state.active && <p>Codex is preparing a batch. You can keep using Home Player.</p>}
    <div className="row">
      <button disabled={!state.owns} onClick={() => void run("preparation/existing")}>Prepare existing library</button>
      {state.paused && !!state.counts.queued && <button disabled={!state.owns} onClick={() => void run("preparation/resume")}>Resume processing</button>}
      {!!state.counts.failed && <button disabled={!state.owns} onClick={() => void run("preparation/retry")}>Retry failed</button>}
    </div>
    <div className="job-list">
      {state.rows.map((row) => <button key={row.id} onClick={() => open(row.id)}>
        <strong>{row.title}</strong><span>{labels[row.state] || row.state}</span>{row.message && <small>{row.message}</small>}
      </button>)}
      {!state.rows.length && <p className="muted">New files will appear here as they are added.</p>}
    </div>
  </Modal>;
}
