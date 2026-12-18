import type { PropsWithChildren, ReactNode } from "react";
import { createContext, useContext, useEffect, useRef } from "react";
import { ChevronLeft, ChevronRight, Film, Music2, X } from "lucide-react";

export function clock(seconds = 0) {
  const total = Math.max(0, Math.floor(seconds));
  const hours = Math.floor(total / 3600);
  const minutes = Math.floor(total / 60) % 60;
  const remainder = String(total % 60).padStart(2, "0");
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${remainder}` : `${minutes}:${remainder}`;
}

/** A stable hue per item, so fallback artwork is varied but never changes between visits. */
export function hue(id: string) {
  let hash = 0;
  for (const char of id) hash = (hash * 31 + char.charCodeAt(0)) >>> 0;
  return hash % 360;
}

export function Artwork({ id, available, audio = false, className = "" }: {
  id: string; available: boolean; audio?: boolean; className?: string;
}) {
  return <div className={`artwork ${audio ? "square" : ""} ${className}`} aria-hidden="true"
    style={{ "--hue": hue(id) } as React.CSSProperties}>
    <span>{audio ? <Music2 size={26} strokeWidth={1.6} /> : <Film size={26} strokeWidth={1.6} />}</span>
    {available && <img src={`/api/artwork/${id}`} alt="" loading="lazy"
      onError={(event) => { event.currentTarget.hidden = true; }} />}
  </div>;
}

export const ModalError = createContext("");

export function Modal({ title, children, close }: PropsWithChildren<{ title: string; close: () => void }>) {
  const ref = useRef<HTMLDialogElement>(null);
  const error = useContext(ModalError);
  useEffect(() => { ref.current?.showModal(); }, []);
  return <dialog ref={ref} aria-label={title} onCancel={(event) => { event.preventDefault(); close(); }}>
    <header className="dialog-heading"><h2>{title}</h2><button aria-label="Close dialog" onClick={close}><X size={18} /></button></header>
    {error && <p role="alert" className="dialog-notice">{error}</p>}
    {children}
  </dialog>;
}

export function Shelf({ title, children }: { title: string; children: ReactNode }) {
  const row = useRef<HTMLDivElement>(null);
  const previous = useRef<HTMLButtonElement>(null);
  const next = useRef<HTMLButtonElement>(null);
  useEffect(() => {
    const box = row.current;
    if (!box) return;
    function update() {
      if (!box || !previous.current || !next.current) return;
      previous.current.disabled = box.scrollLeft < 2;
      next.current.disabled = box.scrollLeft + box.clientWidth >= box.scrollWidth - 2;
      const overflow = box.scrollWidth > box.clientWidth + 2;
      previous.current.hidden = !overflow;
      next.current.hidden = !overflow;
    }
    const observer = new ResizeObserver(update);
    observer.observe(box);
    box.addEventListener("scroll", update);
    update();
    return () => { observer.disconnect(); box.removeEventListener("scroll", update); };
  }, [children]);
  function page(direction: number) {
    if (row.current) row.current.scrollBy({ left: direction * row.current.clientWidth, behavior: "smooth" });
  }
  return <section className="shelf" aria-label={title}>
    <header><h2>{title}</h2><span className="shelf-buttons">
      <button ref={previous} aria-label={`Previous ${title}`} onClick={() => page(-1)}><ChevronLeft size={18} /></button>
      <button ref={next} aria-label={`More ${title}`} onClick={() => page(1)}><ChevronRight size={18} /></button>
    </span></header>
    <div className="shelf-items" ref={row} onKeyDown={(event) => {
      if (!["ArrowLeft", "ArrowRight"].includes(event.key) || !row.current) return;
      const cards = [...row.current.querySelectorAll<HTMLButtonElement>("button")];
      const index = cards.indexOf(event.target as HTMLButtonElement);
      const next = cards[index + (event.key === "ArrowRight" ? 1 : -1)];
      if (next) { event.preventDefault(); event.stopPropagation(); next.focus(); }
    }}>{children}</div>
  </section>;
}
