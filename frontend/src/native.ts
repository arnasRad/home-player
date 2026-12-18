import type { Playback } from "./contracts";

interface Signal<T extends unknown[]> {
  connect(callback: (...values: T) => void): void;
  disconnect(callback: (...values: T) => void): void;
}

export interface Bounds {
  x: number;
  y: number;
  width: number;
  height: number;
}

export interface NativeDesktop {
  changed: Signal<[]>;
  playback: Signal<[Playback]>;
  dropped: Signal<[string[], number]>;
  railDrag: Signal<[boolean]>;
  layout(bounds: { video?: Bounds; sidebar?: Bounds; covers: Bounds[]; idle: boolean; drops: (Bounds & { collection: number })[] }): void;
  chooseFiles(callback: (paths: string[]) => void): void;
  chooseFolder(callback: (path: string) => void): void;
  chooseImage(callback: (path: string) => void): void;
  chooseExecutable(callback: (path: string) => void): void;
  reveal(id: string): void;
  source(url: string): void;
  fullscreen(): void;
  videoPointer: Signal<[]>;
  setModal(active: boolean): void;
}

declare global {
  interface Window {
    qt?: { webChannelTransport: object };
    QWebChannel?: new (transport: object, callback: (channel: { objects: { desktop: NativeDesktop } }) => void) => object;
  }
}

export function desktopChannel(): Promise<NativeDesktop> {
  return new Promise((resolve, reject) => {
    if (!window.qt) {
      reject(new Error("Start Home Player in its desktop window."));
      return;
    }
    const transport = window.qt.webChannelTransport;
    const script = document.createElement("script");
    script.src = "/native/qwebchannel.js";
    script.addEventListener("load", () => {
      if (!window.QWebChannel) {
        reject(new Error("The native desktop bridge did not load."));
        return;
      }
      new window.QWebChannel(transport, (channel) => resolve(channel.objects.desktop));
    }, { once: true });
    script.addEventListener("error", () => reject(new Error("The native desktop bridge could not load.")), { once: true });
    document.head.appendChild(script);
  });
}

export function measure(element: Element): Bounds {
  const bounds = element.getBoundingClientRect();
  return { x: bounds.x, y: bounds.y, width: bounds.width, height: bounds.height };
}
