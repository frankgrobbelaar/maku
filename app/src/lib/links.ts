import { invoke } from "@tauri-apps/api/core";

/**
 * Opens the downloads page in the browser: every version, newest first, with what changed.
 * The shell holds the address (src-tauri/src/links.rs), so the window can't open anything else.
 */
export function openDownloadsPage() {
  return invoke<void>("open_downloads_page");
}

/** Opens TMDB's page with the account's API keys, where the key for Maku is. */
export function openTmdbApiPage() {
  return invoke<void>("open_tmdb_api_page");
}

/** Opens a show's or a film's page on TMDB, by its number there: themoviedb.org/tv/{id} or
 * /movie/{id}. */
export function openTmdbPage(kind: "tv" | "movie", id: number) {
  return invoke<void>("open_tmdb_page", { kind, id });
}

/** Opens a web page in the browser: a link the owner keeps with a title, or a model's or tool's
 * own page in Settings. The shell opens nothing but http and https addresses. */
export function openLink(address: string) {
  return invoke<void>("open_link", { address });
}

/** The site a web address is on, as a link without a name is called: "imdb.com". */
export function siteOf(address: string): string {
  try {
    return new URL(address).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
}

/** A web address as typed, with https:// in front when it has no scheme ("imdb.com/title"), or
 * null when it isn't one: http or https, to a host with a dot in its name, as the engine keeps
 * them (maku/core/links.py). */
export function webAddress(typed: string): string | null {
  const text = typed.trim();
  if (!text || /\s/.test(text)) return null;
  const address = /^[a-z][a-z0-9+-]*:/i.test(text) ? text : `https://${text}`;
  if (address.length > 2000) return null;
  try {
    const found = new URL(address);
    const host = found.hostname.replace(/^\.+|\.+$/g, "");
    return (found.protocol === "https:" || found.protocol === "http:") && host.includes(".")
      ? address
      : null;
  } catch {
    return null;
  }
}
