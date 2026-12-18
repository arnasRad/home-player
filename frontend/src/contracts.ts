import type { components } from "./desktop-api.generated";

type Schema = components["schemas"];

export type Media = Schema["Media"];
export type Collection = Schema["Collection"];
export type Series = Schema["Series"];
export type RootCategory = Schema["LibraryRoot"]["category"];
export type SearchResult = Schema["SearchResult"];
export type SearchGroup = Schema["SearchGroup"];
export type Library = Schema["Library"];
export type Playback = Schema["Playback"];
export type PlaybackCommand = Schema["PlaybackCommand"];
