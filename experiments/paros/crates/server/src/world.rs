//! What a `GET <base>/world/<file>` gets: a pure function of the store and the request.
//!
//! - `manifest.json` is always revalidated (`no-cache`).
//! - Any other file is `immutable` for a year when requested as `?v=<its hash>` (the client's
//!   form), otherwise `no-cache`: a stale or missing version must not be pinned in a cache.
//! - Every response carries a strong `ETag` per representation; `If-None-Match` with any of the
//!   file's tags (or `*`) answers 304.
//! - JSON goes out as brotli or gzip when the client accepts it (`Vary: Accept-Encoding`).
//! - A name not in the store is 404; names are looked up, never joined to a path, so there is
//!   nothing to traverse.

use bytes::Bytes;

use crate::store::{ContentType, Encoding, MANIFEST, StoredFile, WorldStore};

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub struct WorldRequest<'a> {
    pub file: &'a str,
    pub query: Option<&'a str>,
    pub if_none_match: Option<&'a str>,
    pub accept_encoding: Option<&'a str>,
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Cache {
    /// Cache, but ask the server every time (cheap with the `ETag`).
    Revalidate,
    /// Never changes at this URL.
    Immutable,
}

impl Cache {
    pub fn header_value(self) -> &'static str {
        match self {
            Self::Revalidate => "no-cache",
            Self::Immutable => "public, max-age=31536000, immutable",
        }
    }
}

/// Headers every answer for an existing file carries.
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Meta {
    pub etag: String,
    pub cache: Cache,
    /// Whether the body depends on `Accept-Encoding`.
    pub vary_encoding: bool,
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub enum WorldReply {
    NotFound,
    NotModified(Meta),
    Found {
        meta: Meta,
        content_type: ContentType,
        encoding: Encoding,
        body: Bytes,
    },
}

/// Pure: the answer to one world request.
pub fn reply(store: &WorldStore, request: &WorldRequest<'_>) -> WorldReply {
    let Some(file) = store.get(request.file) else {
        return WorldReply::NotFound;
    };
    let cache = cache_policy(request.file, file, request.query);
    let encoding = negotiate(file.encodings(), request.accept_encoding);
    let meta = Meta {
        etag: file.etag(encoding),
        cache,
        vary_encoding: file.encodings().len() > 1,
    };
    let fresh = request
        .if_none_match
        .is_some_and(|header| etag_matches(header, file));
    match (fresh, file.bytes(encoding)) {
        (true, _) => WorldReply::NotModified(meta),
        (false, Some(body)) => WorldReply::Found {
            meta,
            content_type: file.content_type,
            encoding,
            body: body.clone(),
        },
        // `negotiate` only picks encodings the file has; kept total rather than panicking.
        (false, None) => WorldReply::NotFound,
    }
}

fn cache_policy(name: &str, file: &StoredFile, query: Option<&str>) -> Cache {
    match (name == MANIFEST, version(query)) {
        (false, Some(v)) if v == file.hash.as_str() => Cache::Immutable,
        _ => Cache::Revalidate,
    }
}

/// The `v` parameter of a query string (hashes are hex: no percent-decoding needed).
pub fn version(query: Option<&str>) -> Option<&str> {
    query?.split('&').find_map(|pair| pair.strip_prefix("v="))
}

/// Pure: the first of `offered` (server preference order) the `Accept-Encoding` header allows.
/// Identity is the fallback whatever the header says.
pub fn negotiate(offered: &[Encoding], accept_encoding: Option<&str>) -> Encoding {
    offered
        .iter()
        .copied()
        .find(|e| match e {
            Encoding::Identity => false,
            Encoding::Brotli | Encoding::Gzip => {
                accept_encoding.is_some_and(|header| accepts(header, e.token()))
            }
        })
        .unwrap_or(Encoding::Identity)
}

/// Whether an `Accept-Encoding` header allows `coding` (explicitly or by `*`, with q > 0).
fn accepts(header: &str, coding: &str) -> bool {
    let entries: Vec<(&str, f32)> = header
        .split(',')
        .filter_map(|entry| {
            let (name, params) = entry.split_once(';').unwrap_or((entry, ""));
            let name = Some(name.trim()).filter(|n| !n.is_empty())?;
            let q = params
                .split(';')
                .map(str::trim)
                .find_map(|p| p.strip_prefix("q=").or_else(|| p.strip_prefix("Q=")))
                .map_or(Some(1.0), |q| q.parse::<f32>().ok())
                .unwrap_or(0.0);
            Some((name, q))
        })
        .collect();
    let quality = |wanted: &str| {
        entries
            .iter()
            .find(|(name, _)| name.eq_ignore_ascii_case(wanted))
            .map(|(_, q)| *q)
    };
    quality(coding)
        .or_else(|| quality("*"))
        .is_some_and(|q| q > 0.0)
}

/// Whether an `If-None-Match` header names any representation of `file` (weak comparison).
fn etag_matches(header: &str, file: &StoredFile) -> bool {
    header.split(',').map(str::trim).any(|tag| {
        tag == "*"
            || file
                .encodings()
                .iter()
                .any(|e| tag.trim_start_matches("W/") == file.etag(*e))
    })
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::store::ContentHash;

    const CHUNK: &[u8] = b"{\"buildings\":[],\"trees\":[]}";
    const MODEL: &[u8] = b"glTF-binary";

    fn store() -> WorldStore {
        WorldStore::from_files([
            ("manifest.json".into(), Bytes::from_static(b"{}")),
            ("c_0_0.json".into(), Bytes::from_static(CHUNK)),
            ("c_0_0.glb".into(), Bytes::from_static(MODEL)),
            ("map.png".into(), Bytes::from_static(b"\x89PNG")),
        ])
        .unwrap()
    }

    fn get(file: &str) -> WorldRequest<'_> {
        WorldRequest {
            file,
            query: None,
            if_none_match: None,
            accept_encoding: None,
        }
    }

    fn meta(reply: &WorldReply) -> &Meta {
        match reply {
            WorldReply::NotModified(meta) | WorldReply::Found { meta, .. } => meta,
            WorldReply::NotFound => panic!("not found"),
        }
    }

    #[test]
    fn manifest_is_never_immutable() {
        let store = store();
        let hash = store.get("manifest.json").unwrap().hash.as_str().to_owned();
        let query = format!("v={hash}");
        let reply = reply(
            &store,
            &WorldRequest {
                query: Some(&query),
                ..get("manifest.json")
            },
        );
        assert_eq!(meta(&reply).cache, Cache::Revalidate);
    }

    #[test]
    fn versioned_file_is_immutable_only_with_its_own_hash() {
        let store = store();
        let hash = ContentHash::of(MODEL);
        let right = format!("x=1&v={}", hash.as_str());
        let cache = |query| {
            meta(&reply(
                &store,
                &WorldRequest {
                    query,
                    ..get("c_0_0.glb")
                },
            ))
            .cache
        };
        assert_eq!(cache(Some(&right)), Cache::Immutable);
        assert_eq!(cache(Some("v=0123456789")), Cache::Revalidate);
        assert_eq!(cache(Some("v=")), Cache::Revalidate);
        assert_eq!(cache(None), Cache::Revalidate);
    }

    #[test]
    fn content_types() {
        let store = store();
        let content_type = |file| match reply(&store, &get(file)) {
            WorldReply::Found { content_type, .. } => content_type.mime(),
            other => panic!("{other:?}"),
        };
        assert_eq!(content_type("c_0_0.json"), "application/json");
        assert_eq!(content_type("c_0_0.glb"), "model/gltf-binary");
        assert_eq!(content_type("map.png"), "image/png");
    }

    #[test]
    fn unknown_and_traversal_names_are_not_found() {
        let store = store();
        for f in [
            "c_9_9.json",
            "../Cargo.toml",
            "/etc/passwd",
            "",
            "world/manifest.json",
        ] {
            assert_eq!(reply(&store, &get(f)), WorldReply::NotFound, "{f}");
        }
    }

    #[test]
    fn etag_and_if_none_match() {
        let store = store();
        let etag = format!("\"{}\"", ContentHash::of(CHUNK).as_str());
        let found = reply(&store, &get("c_0_0.json"));
        assert_eq!(meta(&found).etag, etag);
        let revalidate = |inm: &str| {
            reply(
                &store,
                &WorldRequest {
                    if_none_match: Some(inm),
                    ..get("c_0_0.json")
                },
            )
        };
        assert!(matches!(revalidate(&etag), WorldReply::NotModified(_)));
        assert!(matches!(
            revalidate(&format!("\"x\", W/{etag}")),
            WorldReply::NotModified(_)
        ));
        assert!(matches!(revalidate("*"), WorldReply::NotModified(_)));
        let gz_tag = etag.replace('"', "") + "-gz";
        assert!(matches!(
            revalidate(&format!("\"{gz_tag}\"")),
            WorldReply::NotModified(_)
        ));
        assert!(matches!(
            revalidate("\"0000000000\""),
            WorldReply::Found { .. }
        ));
    }

    #[test]
    fn json_negotiates_compression_binary_does_not() {
        let store = store();
        let encoding = |file, accept| match reply(
            &store,
            &WorldRequest {
                accept_encoding: accept,
                ..get(file)
            },
        ) {
            WorldReply::Found { encoding, meta, .. } => (encoding, meta.vary_encoding),
            other => panic!("{other:?}"),
        };
        assert_eq!(
            encoding("c_0_0.json", Some("gzip, deflate, br, zstd")),
            (Encoding::Brotli, true)
        );
        assert_eq!(encoding("c_0_0.json", Some("gzip")), (Encoding::Gzip, true));
        assert_eq!(
            encoding("c_0_0.json", Some("br;q=0, gzip;q=0.5")),
            (Encoding::Gzip, true)
        );
        assert_eq!(encoding("c_0_0.json", Some("*")), (Encoding::Brotli, true));
        assert_eq!(
            encoding("c_0_0.json", Some("*, br;q=0")),
            (Encoding::Gzip, true)
        );
        assert_eq!(
            encoding("c_0_0.json", Some("identity")),
            (Encoding::Identity, true)
        );
        assert_eq!(encoding("c_0_0.json", None), (Encoding::Identity, true));
        assert_eq!(
            encoding("c_0_0.glb", Some("gzip, br")),
            (Encoding::Identity, false)
        );
    }

    #[test]
    fn version_parameter() {
        assert_eq!(version(Some("v=abc")), Some("abc"));
        assert_eq!(version(Some("a=1&v=abc&b=2")), Some("abc"));
        assert_eq!(version(Some("vv=abc")), None);
        assert_eq!(version(None), None);
    }
}
