//! Pages Maku opens in the browser. The window can't open addresses itself: it asks for one of
//! these by name, or gives a web address (a link the owner keeps with a title, or a model's or
//! tool's own page in Settings), which opens only if it is one. Only http and https addresses
//! to a named host go out, so the window can never start a program or open a file.

use tauri::{AppHandle, Url};
use tauri_plugin_opener::OpenerExt;

/// Every released version, newest first, with what changed and its installer.
/// Built by scripts/downloads-page.mjs; see docs/releasing.md.
pub const DOWNLOADS_PAGE: &str = "https://frankgrobbelaar.github.io/maku/";

/// Where a TMDB account's keys are, for the TMDB key in Setup.
pub const TMDB_API_PAGE: &str = "https://www.themoviedb.org/settings/api";

/// The longest web address Maku opens, as the engine keeps them (maku/core/links.py).
const LONGEST_ADDRESS: usize = 2000;

/// Opens the downloads page in the default browser.
#[tauri::command]
pub fn open_downloads_page(app: AppHandle) -> Result<(), String> {
    open(&app, DOWNLOADS_PAGE)
}

/// Opens TMDB's page with the account's API keys in the default browser.
#[tauri::command]
pub fn open_tmdb_api_page(app: AppHandle) -> Result<(), String> {
    open(&app, TMDB_API_PAGE)
}

/// Opens a show's or a film's page on TMDB ("tv" or "movie"), by its number there.
#[tauri::command]
pub fn open_tmdb_page(app: AppHandle, kind: String, id: u64) -> Result<(), String> {
    open(&app, &tmdb_page(&kind, id)?)
}

/// Opens a web page in the default browser: a link the owner keeps with a title, or a model's
/// or tool's own page. Anything but a web address is refused.
#[tauri::command]
pub fn open_link(app: AppHandle, address: String) -> Result<(), String> {
    open(&app, &web_page(&address)?)
}

/// A show's or a film's page on TMDB: only its kind, one of two words, and a number go in.
fn tmdb_page(kind: &str, id: u64) -> Result<String, String> {
    match kind {
        "tv" | "movie" => Ok(format!("https://www.themoviedb.org/{kind}/{id}")),
        _ => Err(format!("TMDB has no pages of kind {kind:?}")),
    }
}

/// A web address, as the engine keeps the owner's links: http or https, to a host with a dot in
/// its name, without spaces. Nothing else opens: no file, and no other program's address.
fn web_page(address: &str) -> Result<String, String> {
    let refused = || format!("{address:?} isn't a web address");
    if address.len() > LONGEST_ADDRESS
        || address.chars().any(|c| c.is_whitespace() || c.is_control())
    {
        return Err(refused());
    }
    let page = Url::parse(address).map_err(|_| refused())?;
    let named = page
        .host_str()
        .is_some_and(|host| host.trim_matches('.').contains('.'));
    if matches!(page.scheme(), "http" | "https") && named {
        Ok(page.into())
    } else {
        Err(refused())
    }
}

fn open(app: &AppHandle, address: &str) -> Result<(), String> {
    app.opener()
        .open_url(address, None::<&str>)
        .map_err(|error| error.to_string())
}

#[cfg(test)]
mod tests {
    use super::{DOWNLOADS_PAGE, TMDB_API_PAGE, tmdb_page, web_page};

    #[test]
    fn the_downloads_page_is_makus_own_secure_site() {
        assert!(DOWNLOADS_PAGE.starts_with("https://frankgrobbelaar.github.io/maku"));
    }

    #[test]
    fn the_tmdb_page_is_tmdbs_own_secure_site() {
        assert!(TMDB_API_PAGE.starts_with("https://www.themoviedb.org/"));
    }

    #[test]
    fn a_show_or_film_opens_on_tmdb_and_nothing_else_does() {
        assert_eq!(
            tmdb_page("tv", 4101).as_deref(),
            Ok("https://www.themoviedb.org/tv/4101")
        );
        assert_eq!(
            tmdb_page("movie", 7101).as_deref(),
            Ok("https://www.themoviedb.org/movie/7101")
        );
        assert!(tmdb_page("../settings", 1).is_err());
    }

    #[test]
    fn a_web_page_opens() {
        assert_eq!(
            web_page("https://en.wikipedia.org/wiki/The_Harbour_Line").as_deref(),
            Ok("https://en.wikipedia.org/wiki/The_Harbour_Line")
        );
        assert_eq!(
            web_page("http://example.com/page").as_deref(),
            Ok("http://example.com/page")
        );
        assert_eq!(
            web_page("https://huggingface.co/pyannote/segmentation-3.0").as_deref(),
            Ok("https://huggingface.co/pyannote/segmentation-3.0")
        );
    }

    #[test]
    fn nothing_but_a_web_page_opens() {
        for address in [
            "",
            "file:///C:/Windows/System32/calc.exe",
            "C:\\Windows\\System32\\calc.exe",
            "javascript:alert(1)",
            "ms-settings:display",
            "mailto:someone@example.com",
            "ftp://example.com/files",
            "https://localhost/harbour",
            "https://exa mple.com",
            "https://example.com/\nharbour",
            "imdb.com/title",
        ] {
            assert!(web_page(address).is_err(), "{address:?} opened");
        }
        assert!(web_page(&format!("https://example.com/{}", "a".repeat(2000))).is_err());
    }
}
