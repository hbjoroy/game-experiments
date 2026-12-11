//! Rules for the client's static files (the Vite build in `WEB_DIR`), as the nginx image had them:
//! content-hashed files under `assets/` are cached for good, everything else (`index.html`)
//! revalidates so a deploy shows up at once. Reading the files is left to `tower-http`'s
//! `ServeDir`, which also rejects `..` and other path tricks.

use crate::world::Cache;

/// Pure: the path inside the site for a request path, if it lies under `base` (`/paros/x` → `x`,
/// `/paros/` → the empty path). `None` for anything outside the base path.
pub fn site_path<'a>(base: &str, path: &'a str) -> Option<&'a str> {
    path.strip_prefix(base)?.strip_prefix('/')
}

/// Pure: the world is only ever served from the in-memory store, never from the web directory.
pub fn is_world(site_path: &str) -> bool {
    site_path == "world" || site_path.starts_with("world/")
}

/// Pure: cache policy for a static file by its path inside the site.
pub fn cache_for(site_path: &str) -> Cache {
    if site_path.starts_with("assets/") {
        Cache::Immutable
    } else {
        Cache::Revalidate
    }
}

/// Pure: `ServeDir` sees paths without the base, so an absolute redirect it makes (a directory
/// without its trailing slash) must get the base back. Relative and absolute-URL locations pass.
pub fn rebase_location(base: &str, location: &str) -> String {
    if location.starts_with('/') && !location.starts_with("//") {
        format!("{base}{location}")
    } else {
        location.to_owned()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn paths_under_the_base() {
        assert_eq!(site_path("/paros", "/paros/"), Some(""));
        assert_eq!(
            site_path("/paros", "/paros/assets/x.js"),
            Some("assets/x.js")
        );
        assert_eq!(site_path("/paros", "/paros"), None);
        assert_eq!(site_path("/paros", "/parosx/y"), None);
        assert_eq!(site_path("/paros", "/air-pocket/"), None);
        assert_eq!(site_path("/paros", "/"), None);
    }

    #[test]
    fn world_paths() {
        assert!(is_world("world"));
        assert!(is_world("world/manifest.json"));
        assert!(!is_world("worldly.html"));
        assert!(!is_world("index.html"));
    }

    #[test]
    fn cache_policy() {
        assert_eq!(cache_for("assets/index-HDfHl3ns.js"), Cache::Immutable);
        assert_eq!(cache_for(""), Cache::Revalidate);
        assert_eq!(cache_for("index.html"), Cache::Revalidate);
        assert_eq!(cache_for("favicon.svg"), Cache::Revalidate);
    }

    #[test]
    fn redirects_keep_the_base() {
        assert_eq!(rebase_location("/paros", "/assets/"), "/paros/assets/");
        assert_eq!(rebase_location("/paros", "assets/"), "assets/");
        assert_eq!(
            rebase_location("/paros", "//evil.example/"),
            "//evil.example/"
        );
    }
}
