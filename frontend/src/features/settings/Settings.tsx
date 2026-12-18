import { useState } from "react";
import type { Library, RootCategory } from "../../contracts";
import type { NativeDesktop } from "../../native";
import { Modal } from "../../ui";
import type { Run } from "../downloads/Downloads";

export function PlayerSettings({ library, close, run }: { library: Library; close: () => void; run: Run }) {
  return <Modal title="Player settings" close={close}><div className="form">
    <label>Theme<select value={library.settings.theme} onChange={(event) => void run("settings", { theme: event.target.value })}>
      <option value="system">System</option><option value="light">Light</option><option value="dark">Dark</option>
    </select></label>
    <label>Jump interval<select value={library.settings.jump} onChange={(event) => void run("settings", { jump: +event.target.value })}>
      {[5, 10, 15].map((value) => <option key={value} value={value}>{value} seconds</option>)}
    </select></label>
    <label className="check"><input type="checkbox" checked={library.settings.autoplay}
      onChange={(event) => void run("settings", { autoplay: event.target.checked })} />
      Automatically play the next episode</label>
  </div></Modal>;
}

const rootNames: Record<RootCategory, string> = { video: "Videos", audio: "Music", both: "Videos and music" };

export function Folders({ library, native, close, run, showMusic }: {
  library: Library; native: NativeDesktop; close: () => void; run: Run; showMusic: () => void;
}) {
  const [category, setCategory] = useState<RootCategory>("both");
  function add() {
    native.chooseFolder((path) => {
      if (path) void run<boolean>("library/roots", { path, category }).then((music) => { if (music) showMusic(); });
    });
  }
  return <Modal title="Library folders" close={close}><div className="form">
    {library.roots.map((root) => <div key={root.path} className="folder-row">
      <span>{rootNames[root.category]} · {root.path}</span>
      <button onClick={() => void run("library/roots/remove", { path: root.path })}>Remove</button>
    </div>)}
    <label>Include<select value={category} onChange={(event) => setCategory(event.target.value as RootCategory)}>
      {Object.entries(rootNames).map(([key, title]) => <option key={key} value={key}>{title}</option>)}
    </select></label>
    <button className="primary" onClick={add}>Add folder</button>
  </div></Modal>;
}
