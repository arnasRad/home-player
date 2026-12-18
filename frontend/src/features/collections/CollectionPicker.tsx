import { useState } from "react";
import type { Collection } from "../../contracts";
import { Modal } from "../../ui";
import type { Run } from "../downloads/Downloads";

export function CollectionDestination({ collections, value, change, run, optional = false, ids = [], disabled = false }: {
  collections: Collection[]; value: number | null; change: (id: number | null) => void; run: Run;
  optional?: boolean; ids?: string[]; disabled?: boolean;
}) {
  const [name, setName] = useState("");
  const [creating, setCreating] = useState(false);
  async function create() {
    setCreating(true);
    const id = await run<number>("collections", { name });
    if (id !== undefined) { change(id); setName(""); }
    setCreating(false);
  }
  return <div className="collection-destination">
    <label>Destination collection
      <select value={value ?? ""} disabled={disabled || creating} onChange={(event) => change(event.target.value ? Number(event.target.value) : null)}>
        <option value="">{optional ? "Library only" : "Choose a collection"}</option>
        {collections.map((collection) => {
          const count = ids.filter((id) => collection.tracks.includes(id)).length;
          return <option key={collection.id} value={collection.id}>{collection.name}{count ? ` · ${count} of ${ids.length} already added` : ""}</option>;
        })}
      </select>
    </label>
    <div className="row">
      <label className="grow">New collection name<input value={name} disabled={disabled || creating}
        onChange={(event) => setName(event.target.value)} placeholder="Create a collection" /></label>
      <button type="button" disabled={disabled || creating || !name.trim()} onClick={() => void create()}>
        {creating ? "Creating…" : "Create collection"}</button>
    </div>
  </div>;
}

export function CollectionPicker({ collections, ids, run, close, added }: {
  collections: Collection[]; ids: string[]; run: Run; close: () => void;
  added: (counts: [number, number, number]) => void;
}) {
  const [destination, setDestination] = useState<number | null>(null);
  const [saving, setSaving] = useState(false);
  const unique = [...new Set(ids)];
  return <Modal title="Add to collection" close={close}>
    <form className="form" onSubmit={(event) => {
      event.preventDefault();
      if (destination === null || saving) return;
      setSaving(true);
      void run<[number, number, number]>("collections/tracks", { collection: destination, ids: unique }).then((counts) => {
        setSaving(false);
        if (counts) added(counts);
      });
    }}>
      <p>{unique.length} {unique.length === 1 ? "item" : "items"} selected</p>
      <CollectionDestination collections={collections} value={destination} change={setDestination} ids={unique} run={run} disabled={saving} />
      <div className="row"><button className="primary" disabled={destination === null || saving}>{saving ? "Adding…" : "Add to collection"}</button>
        <button type="button" disabled={saving} onClick={close}>Cancel</button></div>
    </form>
  </Modal>;
}
