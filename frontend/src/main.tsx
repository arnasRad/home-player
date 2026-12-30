import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { createRoot } from "react-dom/client";
import { QueryClient, QueryClientProvider, useQuery, useQueryClient } from "@tanstack/react-query";
import { createHashHistory, createRootRoute, createRoute, createRouter, RouterProvider, useNavigate, useRouterState } from "@tanstack/react-router";
import { action, api, libraryQuery, playbackQuery, searchQuery, type ActionPath } from "./api";
import type { Collection, Library, Media, Playback, SearchResult } from "./contracts";
import { desktopChannel, measure, type NativeDesktop } from "./native";
import { ChevronLeft, Download, Clapperboard, Home, Library as LibraryIcon, Maximize, Minimize, Music, Plus, Settings, Play as PlayIcon, PanelLeft, RectangleHorizontal } from "lucide-react";
import { hue, Modal, ModalError } from "./ui";
import { Browse } from "./features/library/Browse";
import { Details, EditDetails } from "./features/library/Details";
import { Tracks } from "./features/collections/Tracks";
import { CollectionPicker } from "./features/collections/CollectionPicker";
import { EditCollection } from "./features/collections/EditCollection";
import { NowPlaying } from "./features/playback/NowPlaying";
import { Transport } from "./features/playback/Transport";
import { AddDownload, Downloads, type Run } from "./features/downloads/Downloads";
import { Preparation, preparationAttention } from "./features/preparation/Preparation";
import { Folders, PlayerSettings } from "./features/settings/Settings";
import "./style.css";

type PageModal = "folders" | "settings" | "preparation" | "addCollection" | "addUrl"
  | "newCollection" | "editCollection" | "deleteCollection" | "details";
type ItemMode = "audio" | "video";
interface ItemMenu { x: number; y: number; item?: Media; mode?: ItemMode; collection?: Collection; ids?: string[] }

function App({ native }: { native: NativeDesktop }) {
  const client = useQueryClient();
  const path = useRouterState({ select: (state) => state.location.pathname });
  const library = useQuery({ ...libraryQuery, refetchInterval: path === "/downloads" ? 5000 : false });
  const player = useQuery(playbackQuery);
  const navigate = useNavigate();
  const [detailBack, setDetailBack] = useState("/");
  const [dialog, setDialog] = useState<PageModal | null>(null);
  const [manage, setManage] = useState(false);
  const [menu, setMenu] = useState<ItemMenu | null>(null);
  const [collectionItems, setCollectionItems] = useState<string[]>([]);
  const [edited, setEdited] = useState<Collection>();
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [query, setQuery] = useState("");
  const [searchOpen, setSearchOpen] = useState(false);
  const [searchBack, setSearchBack] = useState(false);
  const [resultIndex, setResultIndex] = useState(0);
  const [peek, setPeek] = useState(false);
  const [dragPeek, setDragPeek] = useState(false);
  const [width, setWidth] = useState<number>();
  const [idle, setIdle] = useState(false);
  const [cinema, setCinema] = useState(false);
  const focusRail = useRef<HTMLButtonElement>(null);
  const searchBox = useRef<HTMLInputElement>(null);
  const resultList = useRef<HTMLDivElement>(null);
  const closePeek = useRef<number | undefined>(undefined);
  const activeDrop = useRef<(paths: string[], collection: number) => void>(() => {});
  const search = useQuery(searchQuery(query));
  const results = search.data?.flatMap((group) => group.rows) || [];
  const page = path === "/" ? "home" : path.slice(1);
  const data = library.data;
  const playback = player.data;
  const collectionId = page.startsWith("collection/") ? Number(page.split("/")[1]) : null;
  const collection = data?.collections.find((item) => item.id === collectionId);
  const byId = new Map(data?.items.map((item) => [item.id, item]));
  const find = (id: string) => byId.get(id);
  const detail = page.startsWith("item/") ? find(page.split("/")[1]) : undefined;
  const detailMode: ItemMode = page.endsWith("/audio") ? "audio" : "video";
  const detailCollection = detailBack.startsWith("/collection/") ? data?.collections.find((item) => item.id === Number(detailBack.split("/")[2])) : undefined;
  const contextCollection = collectionId ?? (detail && detailCollection?.tracks.includes(detail.id) ? detailCollection.id : null);
  const pinned = data?.settings.sidebarPinned ?? true;
  const isVideo = Boolean(playback?.active && playback.mode === "video");
  const isMusic = Boolean(playback?.active && playback.mode === "audio");
  // Cinema mode gives the video or track the whole app window. Full screen gives it the whole monitor.
  const immersive = Boolean(playback?.fullscreen || (cinema && (isVideo || isMusic)));
  const sidebar = !immersive && (pinned || peek);
  const listening = immersive && isMusic;
  const watching = immersive && isVideo;
  const showVideo = isVideo && !searchOpen && !dialog && !menu && !manage;
  const attention = data ? preparationAttention(data.preparation) : "";
  const visible = Boolean(data && playback);

  const run: Run = async <T,>(operation: ActionPath, values: object = {}) => {
    setError("");
    try {
      const result = await action<T>(operation, values);
      await client.invalidateQueries({ queryKey: libraryQuery.queryKey });
      return result;
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : String(reason));
    }
  };

  function withPlayback(request: Promise<Playback>) {
    setError("");
    void request.then((state) => client.setQueryData(playbackQuery.queryKey, state))
      .catch((reason) => setError(String(reason.message || reason)));
  }

  function go(to: string, keepSearch = false) {
    if (isVideo || playback?.upNext) withPlayback(action<Playback>("playback/leave"));
    setMenu(null); setManage(false);
    if (!keepSearch) { setSearchOpen(false); setQuery(""); setSearchBack(false); }
    void navigate({ to });
    if (to === "/music" || to.startsWith("/collection/")) {
      void run("settings", { collection: to === "/music" ? null : Number(to.split("/")[2]) });
    }
  }

  function play(item: Media, mode: ItemMode, restart = false) {
    setSearchOpen(false);
    setMenu(null);
    withPlayback(api<Playback>("playback/start", { id: item.id, mode, restart, collection: contextCollection }));
  }

  function open(item: Media, mode: ItemMode, resume = false) {
    if (resume) play(item, mode);
    else {
      setDetailBack(path);
      go(`/item/${item.id}/${mode}`);
    }
  }

  function collect(ids: string[]) {
    setCollectionItems([...new Set(ids)]);
    setMenu(null);
    setDialog("addCollection");
  }

  function openResult(item: SearchResult, index: number) {
    setResultIndex(index);
    setSearchBack(true);
    setSearchOpen(false);
    if (item.kind === "collection") go(`/collection/${item.id}`, true);
    else if (item.kind === "series") go(`/series/${encodeURIComponent(item.series || item.title)}`, true);
    else { setDetailBack(path); go(`/item/${item.id}/${item.kind}`, true); }
  }

  function addFiles(paths: string[], target?: number) {
    if (!paths.length) return;
    void run<[number, number, number]>(target === undefined ? "library/videos/import" : "collections/tracks",
      { paths, collection: target }).then((counts) => {
        if (counts) setNotice(`Added ${counts[0]}. Already added ${counts[1]}. Unavailable or unsupported ${counts[2]}.`);
      });
  }
  activeDrop.current = addFiles;

  useEffect(() => {
    const changed = () => { void client.invalidateQueries({ queryKey: libraryQuery.queryKey }); };
    const update = (state: Playback) => { client.setQueryData(playbackQuery.queryKey, state); };
    const dropped = (paths: string[], id: number) => activeDrop.current(paths, id);
    const rail = (open: boolean) => { setDragPeek(open); setPeek(open); };
    native.changed.connect(changed);
    native.playback.connect(update);
    native.dropped.connect(dropped);
    native.railDrag.connect(rail);
    return () => {
      native.changed.disconnect(changed);
      native.playback.disconnect(update);
      native.dropped.disconnect(dropped);
      native.railDrag.disconnect(rail);
    };
  }, [client, native]);

  useEffect(() => {
    native.setModal(Boolean(dialog));
  }, [dialog, native]);

  useEffect(() => {
    if (immersive) {
      setPeek(false);
      setDragPeek(false);
    }
  }, [immersive]);

  const finished = Boolean(playback && !playback.active && !playback.upNext);
  useEffect(() => {
    // Cinema mode carries over to the next episode, but not to something opened later.
    if (finished) setCinema(false);
  }, [finished]);

  useEffect(() => {
    // The listening view covers the page, so close anything Escape would otherwise dismiss first.
    if (listening) { setSearchOpen(false); setQuery(""); setMenu(null); setManage(false); }
    if (!listening && !watching) return;
    let timer = 0;
    let onControls = false;
    let last = "";
    const wake = () => {
      setIdle(false);
      window.clearTimeout(timer);
      if (!onControls) timer = window.setTimeout(() => setIdle(true), 3000);
    };
    const pointer = (event: Event) => {
      // Controls appearing under a still pointer also produce a move event.
      const { screenX, screenY, type } = event as PointerEvent;
      const position = `${screenX},${screenY}`;
      if (type === "pointermove" && position === last) return;
      last = position;
      onControls = watching && Boolean((event.target as Element).closest?.(".transport"));
      wake();
    };
    const overVideo = () => { onControls = false; wake(); };
    const keydown = () => { onControls = false; wake(); };
    const events = ["pointermove", "pointerdown"] as const;
    for (const name of events) window.addEventListener(name, pointer);
    window.addEventListener("keydown", keydown);
    native.videoPointer.connect(overVideo);
    if (watching) setIdle(true);
    else wake();
    return () => {
      window.clearTimeout(timer);
      for (const name of events) window.removeEventListener(name, pointer);
      window.removeEventListener("keydown", keydown);
      native.videoPointer.disconnect(overVideo);
    };
  }, [listening, native, watching]);

  useLayoutEffect(() => {
    if (!visible) return;
    let frame = 0;
    function update() {
      cancelAnimationFrame(frame);
      frame = requestAnimationFrame(() => {
        const video = document.querySelector("[data-video]");
        const panel = document.querySelector(".sidebar.peeking");
        const drops = (listening ? [] : [...document.querySelectorAll<HTMLElement>("[data-drop]")]).map((element) => {
          const bounds = measure(element);
          const clip = element.closest(".workspace");
          if (clip) {
            const parent = measure(clip);
            const top = Math.max(bounds.y, parent.y);
            bounds.height = Math.max(0, Math.min(bounds.y + bounds.height, parent.y + parent.height) - top);
            bounds.y = top;
          }
          return { ...bounds, collection: Number(element.dataset.drop) };
        });
        const covers = watching ? [...document.querySelectorAll(idle ? ".notice" : ".notice, .transport")].map(measure) : [];
        native.layout({ video: video ? measure(video) : undefined, sidebar: panel ? measure(panel) : undefined, drops,
          covers, idle: watching && idle });
      });
    }
    const observer = new ResizeObserver(update);
    for (const element of document.querySelectorAll("[data-video], .sidebar, .workspace, .transport, .notice, [data-drop]")) observer.observe(element);
    window.addEventListener("resize", update);
    window.addEventListener("scroll", update, true);
    update();
    return () => {
      observer.disconnect();
      window.removeEventListener("resize", update);
      window.removeEventListener("scroll", update, true);
      cancelAnimationFrame(frame);
    };
  }, [visible, path, sidebar, width, showVideo, listening, watching, idle, notice, error, playback?.error, data, native]);

  useEffect(() => {
    function keyboard(event: KeyboardEvent) {
      const field = event.target as HTMLElement;
      const isEditing = field.matches("input, textarea, select, [contenteditable]");
      if (event.key === "Escape") {
        if (menu || manage) { setMenu(null); setManage(false); }
        else if (dialog) return;
        else if (peek && !pinned) { focusRail.current?.focus(); setPeek(false); }
        else if (searchOpen) { setSearchOpen(false); setQuery(""); }
        else if (playback?.upNext) withPlayback(api<Playback>("playback/command", { action: "cancelUpNext" }));
        else if (playback?.fullscreen) native.fullscreen();
        else if (cinema) setCinema(false);
      } else if (event.key === "F11") {
        event.preventDefault(); native.fullscreen();
      } else if (event.ctrlKey && event.key.toLowerCase() === "f") {
        event.preventDefault();
        if (playback?.fullscreen) native.fullscreen();
        setCinema(false);
        window.requestAnimationFrame(() => { searchBox.current?.focus(); searchBox.current?.select(); });
      } else if (event.key.toLowerCase() === "t" && (isVideo || isMusic) && !playback?.fullscreen && !event.ctrlKey && !event.altKey && !event.metaKey
        && !dialog && !menu && !manage && !searchOpen && !isEditing) {
        setCinema(!cinema);
      } else if (event.key === " " && (isVideo || listening) && !dialog && !menu && !manage && !searchOpen && !isEditing && !field.matches("button")) {
        event.preventDefault();
        withPlayback(api<Playback>("playback/command", { action: "pause" }));
      } else if (!dialog && !menu && !manage && !searchOpen && !isEditing && playback?.seekable && ["ArrowLeft", "ArrowRight"].includes(event.key)) {
        event.preventDefault();
        withPlayback(api<Playback>("playback/command", { action: "jump", value: event.key === "ArrowRight" ? 1 : -1 }));
      }
    }
    window.addEventListener("keydown", keyboard);
    return () => window.removeEventListener("keydown", keyboard);
  }, [cinema, dialog, isMusic, isVideo, listening, manage, menu, native, peek, pinned, playback?.fullscreen, playback?.seekable, playback?.upNext, searchOpen]);

  function openJob(id: string, mode?: ItemMode) {
    setDialog(null);
    const item = find(id);
    setDetailBack(path.startsWith("/item/") ? detailBack : path);
    go(`/item/${id}/${mode ?? (item?.kind === "audio" ? "audio" : "video")}`);
  }

  function context(item: Media, mode: ItemMode, x: number, y: number, ids?: string[]) {
    setMenu({ item, mode, x, y, ids });
  }

  function closeTemporary() {
    window.clearTimeout(closePeek.current);
    closePeek.current = window.setTimeout(() => {
      if (!dragPeek && !menu && !manage && !document.querySelector(".sidebar:hover,.rail:hover,.sidebar:focus-within")) setPeek(false);
    }, 200);
  }

  if (!data || !playback) return <main className="loading" role="status">{library.error?.message || player.error?.message || "Opening your library…"}</main>;
  const content = <div className="workspace" inert={listening}>
    {(searchBack && !searchOpen && !showVideo) && <button className="back" onClick={() => {
      setSearchOpen(true);
      requestAnimationFrame(() => resultList.current?.querySelectorAll<HTMLButtonElement>("button")[resultIndex]?.focus());
    }}><ChevronLeft size={18} />Back to search</button>}
    {searchOpen ? <section ref={resultList} aria-label="Search results">
      <h1>Search results</h1>
      {search.isFetching && !search.data && <p>Searching…</p>}
      {!search.isFetching && !results.length && <p>No matching media or collections.</p>}
      {search.data?.map((group) => <section key={group.name} className="search-group">
        <h2>{group.name}</h2>
        {group.rows.map((item) => <button key={`${item.kind}-${item.id}`}
          onClick={() => openResult(item, results.indexOf(item))}
          onKeyDown={(event) => {
            if (!["ArrowDown", "ArrowUp"].includes(event.key)) return;
            event.preventDefault();
            resultList.current?.querySelectorAll<HTMLButtonElement>("button")[
              results.indexOf(item) + (event.key === "ArrowDown" ? 1 : -1)]?.focus();
          }}><strong>{item.title}</strong>{item.description && <span>{item.description}</span>}</button>)}
      </section>)}
    </section> : isVideo ? <section className="video-page">
      <div className="page-heading">
        <button onClick={() => withPlayback(api<Playback>("playback/command", { action: "stop" }))}><ChevronLeft size={18} />Back to library</button>
        <span className="video-title">{playback.title}</span>
        {!playback.fullscreen && <button onClick={(event) => {
          const rect = event.currentTarget.getBoundingClientRect();
          const item = playback.id ? find(playback.id) : undefined;
          if (item) context(item, "video", rect.left, rect.bottom);
        }}>Open with</button>}
        <button title="Fill the app window (T)" onClick={() => setCinema(true)}><RectangleHorizontal size={16} />Cinema mode</button>
        <button onClick={() => native.fullscreen()}>{playback.fullscreen ? <Minimize size={16} /> : <Maximize size={16} />}{playback.fullscreen ? "Exit fullscreen" : "Fullscreen"}</button>
      </div>
      <div className="video-surface" data-video={showVideo || undefined} aria-label="Native video surface" />
    </section> : playback.upNext ? <section className="up-next">
      <h1>Up Next</h1><h2>{playback.upNext.title}</h2>
      {playback.upNext.seconds !== null && <p role="status">Playing in {playback.upNext.seconds} {playback.upNext.seconds === 1 ? "second" : "seconds"}</p>}
      <div className="row"><button className="primary" onClick={() => withPlayback(action<Playback>("playback/next-episode"))}>Play next</button>
        <button onClick={() => withPlayback(api<Playback>("playback/command", { action: "cancelUpNext" }))}>Cancel</button></div>
    </section> : detail ? <>
      {!searchBack && <button className="back" onClick={() => go(detailBack)}><ChevronLeft size={18} />Back</button>}
      <Details key={detail.id} item={detail} mode={detailMode} native={native} play={() => play(detail, detailMode)} playMode={(mode) => play(detail, mode)}
        collect={() => collect([detail.id])} edit={() => setDialog("details")} prepare={() => void run("preparation/download", { id: detail.id })}
        hint={(hint) => void run("preparation/hint", { id: detail.id, hint })} />
    </> : page === "downloads" ? <Downloads library={data} run={run} find={find} add={() => setDialog("addUrl")}
      play={play} open={openJob} collect={collect} />
    : page === "music" || collection ? <Tracks key={collection?.id || "all"}
      collection={collection} tracks={(collection?.tracks || data.tracks).flatMap((id) => find(id) || [])}
      active={playback.active} open={open} collect={collect}
      changeMode={(ids, mode) => void run("collections/tracks/mode", { collection: collectionId, ids, mode })} add={() => native.chooseFiles((paths) => addFiles(paths, collection?.id))}
      details={open} context={context} reorder={(ids) => void run("collections/tracks/reorder", { collection: collectionId, ids })} />
    : <>
      {page.startsWith("series/") && !searchBack && <button className="back" onClick={() => go("/videos")}><ChevronLeft size={18} />All videos</button>}
      <Browse key={page} library={data} page={page} find={find} open={open} openSeries={(title) => go("/series/" + encodeURIComponent(title))}
        add={() => native.chooseFiles(addFiles)} folders={() => setDialog("folders")} context={context} collect={collect} />
    </>}
  </div>;

  const nowPlaying = playback.id ? find(playback.id) : undefined;
  const menuItem = menu?.item;
  const menuCollection = menu?.collection;
  return <ModalError.Provider value={error}><div className={`shell ${playback.fullscreen ? "fullscreen" : ""} ${listening ? "listening" : ""} ${watching ? "watching" : ""} ${idle && (watching || (listening && playback.playing)) ? "idle" : ""} ${page === "home" ? "cinema" : ""}`}
    style={{ "--sidebar-width": `${width ?? data.settings.sidebarWidth}px` } as React.CSSProperties}>
    {!immersive && <div className="rail" onPointerEnter={() => { if (!pinned) setPeek(true); }} onPointerLeave={closeTemporary}>
      <button ref={focusRail} aria-label={pinned ? "Unpin sidebar" : "Pin sidebar"}
        onFocus={(event) => { if (!pinned && event.currentTarget.matches(":focus-visible")) setPeek(true); }}
        onClick={() => void run("settings", { sidebarPinned: !pinned }).then(() => setPeek(false))}><PanelLeft size={19} /></button>
    </div>}
    {sidebar && <aside className={`sidebar ${pinned ? "pinned" : "peeking"}`}
      onPointerEnter={() => window.clearTimeout(closePeek.current)} onPointerLeave={closeTemporary}
      onBlur={(event) => { if (!event.currentTarget.contains(event.relatedTarget)) closeTemporary(); }}>
      <div className="brand"><span className="brand-mark" aria-hidden="true"><PlayIcon size={14} fill="currentColor" strokeWidth={0} /></span>Home Player</div>
      <nav aria-label="Library">
        {([["/", "Home", Home], ["/videos", "Videos", Clapperboard], ["/music", "Music", Music], ["/downloads", "Downloads", Download]] as const).map(([to, label, Icon]) =>
          <button key={to} aria-current={path === to ? "page" : undefined} onClick={() => go(to)}><Icon size={18} aria-hidden="true" />{label}</button>)}
      </nav>
      <div className="collection-heading"><strong>Collections</strong><button aria-label="New collection" onClick={() => setDialog("newCollection")}><Plus size={15} /></button></div>
      <div className="collection-links">{data.collections.map((item) =>
        <button key={item.id} data-drop={item.id} aria-current={collection?.id === item.id ? "page" : undefined}
          onClick={() => go(`/collection/${item.id}`)} onContextMenu={(event) => {
            event.preventDefault(); setMenu({ collection: item, x: event.clientX, y: event.clientY });
          }}><span className="collection-dot" aria-hidden="true" style={{ "--hue": hue(`collection-${item.id}`) } as React.CSSProperties} />{item.name}</button>)}</div>
      <button className={attention ? "attention" : ""} title={attention} aria-expanded={manage}
        onClick={() => setManage(!manage)}><LibraryIcon size={17} aria-hidden="true" />Manage library{attention && " •"}</button>
      {manage && <div className="manage-menu">
        <button onClick={() => { setManage(false); setDialog("folders"); }}>Library folders</button>
        <button disabled={data.scanning} onClick={() => { setManage(false); void run("library/scan"); }}>{data.scanning ? "Scanning…" : "Rescan"}</button>
        <button onClick={() => { setManage(false); setDialog("preparation"); }}>Library preparation {attention && <small>{attention}</small>}</button>
      </div>}
    </aside>}
    {sidebar && pinned && <div className="divider" title="Resize sidebar" onPointerDown={(event) => event.currentTarget.setPointerCapture(event.pointerId)}
      onPointerMove={(event) => { if (event.currentTarget.hasPointerCapture(event.pointerId)) setWidth(Math.max(170, Math.min(320, event.clientX))); }}
      onPointerUp={() => { if (width) void run("settings", { sidebarWidth: width }); }} />}
    <div className="main">
      {!immersive && <header className="top">
        <input ref={searchBox} type="search" placeholder="Search your library" aria-label="Search your library"
          value={searchOpen ? query : ""} onChange={(event) => {
            if (playback.upNext && event.target.value.trim()) {
              withPlayback(api<Playback>("playback/command", { action: "cancelUpNext" }));
            }
            setQuery(event.target.value); setSearchBack(false); setSearchOpen(Boolean(event.target.value.trim()));
          }} onKeyDown={(event) => {
            if (event.key === "ArrowDown" && results.length) { event.preventDefault(); resultList.current?.querySelector("button")?.focus(); }
            if (event.key === "Enter" && results.length) openResult(results[0], 0);
          }} />
        {page !== "downloads" && <button onClick={() => setDialog("addUrl")}>Add from URL</button>}
        {data.downloads.paused && <button onClick={() => go("/downloads")}>Resume downloads</button>}
        <button className="icon-button" aria-label="Player settings" title="Player settings" onClick={() => setDialog("settings")}><Settings size={18} /></button>
      </header>}
      {content}
      {listening && <NowPlaying state={playback} item={nowPlaying}
        upcoming={playback.upcoming.map(find).filter((track): track is Media => Boolean(track))}
        exit={() => playback.fullscreen ? native.fullscreen() : setCinema(false)} fullscreen={() => native.fullscreen()} />}
      {(error || notice || playback.error || data.scanError) && <div className="notice" role="status">
        {error || playback.error || data.scanError || notice}
        <button aria-label="Dismiss message" onClick={() => { setError(""); setNotice(""); }}>×</button></div>}
      <Transport state={playback} jump={data.settings.jump} fullscreen={() => native.fullscreen()} cinema={cinema} toggleCinema={() => setCinema(!cinema)} subtitle={nowPlaying && (nowPlaying.series
        ? `${nowPlaying.series} · S${nowPlaying.season} E${nowPlaying.episode}` : nowPlaying.artist || nowPlaying.album || undefined)}
        command={(action, value = 0) => withPlayback(api<Playback>("playback/command", { action, value }))} />
    </div>
    {menu && <><div className="menu-dismiss" onClick={() => setMenu(null)} />
      <div className="context-menu" role="menu" style={{ left: Math.max(8, Math.min(menu.x, window.innerWidth - 234)),
        top: Math.max(8, Math.min(menu.y, window.innerHeight - 320)) }}>
        {menuCollection && <>
          <button role="menuitem" onClick={() => { setEdited(menuCollection); setMenu(null); setDialog("editCollection"); }}>Edit collection details</button>
          <button role="menuitem" onClick={() => { setEdited(menuCollection); setMenu(null); setDialog("deleteCollection"); }}>Delete collection</button>
        </>}
        {menuItem && menu.mode && <>
          <button role="menuitem" onClick={() => play(menuItem, menu.mode!)}>Play</button>
          <button role="menuitem" onClick={() => open(menuItem, menu.mode!)}>Details</button>
          <button role="menuitem" onClick={() => play(menuItem, menu.mode!, true)}>Play from beginning</button>
          <button role="menuitem" onClick={() => { native.reveal(menuItem.id); setMenu(null); }}>Show in Files</button>
          {(["mpv", "vlc", "default"] as const).map((kind) => <button key={kind} role="menuitem"
            disabled={kind !== "default" && !data.players[kind]}
            onClick={() => { setMenu(null); withPlayback(action<Playback>("playback/external", { id: menuItem.id, kind })); }}>
            {kind === "mpv" ? "Open with mpv" : kind === "vlc" ? "Open with VLC · external window" : "Open with default application"}</button>)}
          <button role="menuitem" onClick={() => {
            setMenu(null); native.chooseExecutable((program) => {
              if (program) withPlayback(action<Playback>("playback/external", { id: menuItem.id, kind: "custom", program }));
            });
          }}>Choose player executable…</button>
          <button role="menuitem" onClick={() => collect(menu.ids || [menuItem.id])}>Add to collection…</button>
          {menuItem.kind === "video" && <button role="menuitem" onClick={() => play(menuItem, menu.mode === "video" ? "audio" : "video")}>
            {menu.mode === "video" ? "Listen" : "Watch"}</button>}
          {collection && <button role="menuitem" onClick={() => {
            setMenu(null); void run("collections/tracks/remove", { collection: collection.id, ids: menu.ids || [menuItem.id] });
          }}>Remove from collection</button>}
          {menuItem.imported && <button role="menuitem" onClick={() => { setMenu(null); void run("library/videos/remove", { id: menuItem.id }); }}>Remove imported video</button>}
        </>}
      </div></>}
    {dialog === "folders" && <Folders library={data} native={native} close={() => setDialog(null)} run={run} showMusic={() => go("/music")} />}
    {dialog === "settings" && <PlayerSettings library={data} run={run} close={() => setDialog(null)} />}
    {dialog === "preparation" && <Preparation state={data.preparation} run={run} close={() => setDialog(null)} open={openJob} />}
    {dialog === "addUrl" && <AddDownload library={data} collection={contextCollection}
      run={run} close={() => setDialog(null)} queued={() => { setDialog(null); go("/downloads"); setNotice("Added to download queue."); }} />}
    {dialog === "addCollection" && <CollectionPicker collections={data.collections} ids={collectionItems} run={run} close={() => setDialog(null)}
      added={(counts) => { setDialog(null); setNotice(`Added ${counts[0]}. Already added ${counts[1]}. Unavailable or unsupported ${counts[2]}.`); }} />}
    {(dialog === "newCollection" || dialog === "editCollection") && <EditCollection item={dialog === "editCollection" ? edited : undefined}
      native={native} close={() => setDialog(null)} save={(values) => void run<number>("collections", values).then((id) => {
        if (id !== undefined) { setDialog(null); go(`/collection/${id}`); }
      })} />}
    {dialog === "deleteCollection" && edited && <Modal title="Delete collection" close={() => setDialog(null)}>
      <p>Delete “{edited.name}” from Home Player?</p><button className="primary" onClick={() => void run("collections/remove", { id: edited.id })
        .then((result) => { if (result !== undefined) { setDialog(null); if (collection?.id === edited.id) go("/music"); } })}>Delete collection</button>
    </Modal>}
    {dialog === "details" && detail && <EditDetails item={detail} native={native} close={() => setDialog(null)}
      save={(changes) => void run("library/details", { id: detail.id, changes }).then((result) => { if (result !== undefined) setDialog(null); })} />}
  </div></ModalError.Provider>;
}

const client = new QueryClient({ defaultOptions: { queries: { retry: false, staleTime: 800 } } });
const target = document.getElementById("root");
if (!target) throw new Error("Missing desktop mount point.");
const root = createRoot(target);
root.render(<main className="loading">Opening Home Player…</main>);

void desktopChannel().then((native) => {
  const shell = createRootRoute({ component: () => <App native={native} /> });
  const routes = ["/", "/videos", "/music", "/downloads", "/series/$name", "/collection/$id", "/item/$id/$mode"].map((path) =>
    createRoute({ path, getParentRoute: () => shell }));
  const router = createRouter({ routeTree: shell.addChildren(routes), history: createHashHistory() });
  root.render(<QueryClientProvider client={client}><RouterProvider router={router} /></QueryClientProvider>);
}).catch((error: Error) => root.render(<main className="loading" role="alert">{error.message}</main>));
