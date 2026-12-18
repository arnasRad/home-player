import { queryOptions } from "@tanstack/react-query";
import type { Library, Playback, SearchGroup } from "./contracts";
import type { paths } from "./desktop-api.generated";

export async function api<T>(path: string, values?: object): Promise<T> {
  const response = await fetch("/api/" + path, values === undefined ? undefined : {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(values),
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    const detail = payload?.detail;
    const message = Array.isArray(detail) ? detail[0]?.msg : detail;
    throw new Error(typeof message === "string" ? message : "Home Player could not complete this action.");
  }
  return response.json();
}

export const libraryQuery = queryOptions({
  queryKey: ["library"],
  queryFn: () => api<Library>("library"),
});

export const playbackQuery = queryOptions({
  queryKey: ["playback"],
  queryFn: () => api<Playback>("playback"),
});

export const searchQuery = (query: string) => queryOptions({
  queryKey: ["library", "search", query],
  queryFn: () => api<SearchGroup[]>(`search?query=${encodeURIComponent(query)}`),
  enabled: Boolean(query.trim()),
});

type PostPath = {
  [Path in keyof paths]: NonNullable<paths[Path]["post"]> extends never ? never : Path;
}[keyof paths];
type ApiPath<Path> = Path extends `/api/${infer Route}` ? Route : never;
export type ActionPath = ApiPath<PostPath>;

export function action<T = unknown>(path: ActionPath, values: object = {}) {
  return api<T>(path, values);
}
