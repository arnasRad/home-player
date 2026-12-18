import { useState } from "react";
import type { Collection } from "../../contracts";
import type { NativeDesktop } from "../../native";
import { Modal } from "../../ui";

export function EditCollection({ item, native, close, save }: {
  item?: Collection; native: NativeDesktop; close: () => void; save: (values: object) => void;
}) {
  const [art, setArt] = useState<string | null>();
  return <Modal title={item ? "Edit collection" : "New collection"} close={close}><form className="form" onSubmit={(event) => {
    event.preventDefault();
    const values = Object.fromEntries(new FormData(event.currentTarget).entries());
    save({ ...values, id: item?.id, ...(art === undefined ? {} : { artwork: art }) });
  }}>
    <label>Collection name<input name="name" defaultValue={item?.name} required autoFocus /></label>
    <label>Description<textarea name="description" defaultValue={item?.description || ""} /></label>
    <div className="row">
      <button type="button" onClick={() => native.chooseImage((path) => { if (path) setArt(path); })}>Choose image</button>
      <button type="button" onClick={() => setArt(null)}>Use fallback</button>
      {art !== undefined && <span>{art ? "Image selected" : "Using fallback"}</span>}
    </div>
    <button className="primary">Save</button>
  </form></Modal>;
}
