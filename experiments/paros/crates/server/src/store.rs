//! The streamed world held in memory: every file of the stream directory, its content hash, and
//! (for JSON) gzip and brotli variants compressed once at start. Immutable after construction and
//! shared by all connections (`Arc<WorldStore>`; bodies are `Bytes`, so a response is a
//! reference-count bump, never a copy).

use std::collections::HashMap;
use std::io::Write;
use std::path::{Path, PathBuf};

use bytes::Bytes;
use sha2::{Digest, Sha256};

/// The manifest: always revalidated, never requested by hash.
pub const MANIFEST: &str = "manifest.json";

/// First 10 hex characters of the SHA-256 of a file, as `chunk_world.py` writes into the manifest.
const HEX: &[u8; 16] = b"0123456789abcdef";

#[derive(Debug, Clone, PartialEq, Eq, Hash)]
pub struct ContentHash(String);

impl ContentHash {
    pub fn of(data: &[u8]) -> Self {
        Self(
            Sha256::digest(data)
                .iter()
                .take(5)
                .flat_map(|b| [HEX[usize::from(b >> 4)], HEX[usize::from(b & 0xf)]])
                .map(char::from)
                .collect(),
        )
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }
}

#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum ContentType {
    Json,
    GltfBinary,
    Png,
}

impl ContentType {
    /// The type of a stream file by extension; `None` for anything the stream does not contain.
    pub fn of_name(name: &str) -> Option<Self> {
        match Path::new(name).extension()?.to_str()? {
            "json" => Some(Self::Json),
            "glb" => Some(Self::GltfBinary),
            "png" => Some(Self::Png),
            _ => None,
        }
    }

    pub fn mime(self) -> &'static str {
        match self {
            Self::Json => "application/json",
            Self::GltfBinary => "model/gltf-binary",
            Self::Png => "image/png",
        }
    }
}

/// How a body may be sent.
#[derive(Debug, Clone, Copy, PartialEq, Eq)]
pub enum Encoding {
    Identity,
    Brotli,
    Gzip,
}

impl Encoding {
    pub fn token(self) -> &'static str {
        match self {
            Self::Identity => "identity",
            Self::Brotli => "br",
            Self::Gzip => "gzip",
        }
    }

    fn etag_suffix(self) -> &'static str {
        match self {
            Self::Identity => "",
            Self::Brotli => "-br",
            Self::Gzip => "-gz",
        }
    }
}

/// A file's bytes: as is (binary formats, already compressed) or with precompressed variants.
#[derive(Debug, Clone, PartialEq, Eq)]
pub enum Body {
    Plain(Bytes),
    Compressed {
        identity: Bytes,
        brotli: Bytes,
        gzip: Bytes,
    },
}

#[derive(Debug, Clone, PartialEq, Eq)]
pub struct StoredFile {
    pub hash: ContentHash,
    pub content_type: ContentType,
    pub body: Body,
}

impl StoredFile {
    /// Encodings this file can be sent in, server preference first.
    pub fn encodings(&self) -> &'static [Encoding] {
        match self.body {
            Body::Plain(_) => &[Encoding::Identity],
            Body::Compressed { .. } => &[Encoding::Brotli, Encoding::Gzip, Encoding::Identity],
        }
    }

    pub fn bytes(&self, encoding: Encoding) -> Option<&Bytes> {
        match (&self.body, encoding) {
            (Body::Plain(b) | Body::Compressed { identity: b, .. }, Encoding::Identity)
            | (Body::Compressed { brotli: b, .. }, Encoding::Brotli)
            | (Body::Compressed { gzip: b, .. }, Encoding::Gzip) => Some(b),
            (Body::Plain(_), Encoding::Brotli | Encoding::Gzip) => None,
        }
    }

    /// Strong `ETag` of one representation: the content hash, plus the encoding.
    pub fn etag(&self, encoding: Encoding) -> String {
        format!("\"{}{}\"", self.hash.as_str(), encoding.etag_suffix())
    }
}

#[derive(Debug, Default)]
pub struct WorldStore {
    files: HashMap<String, StoredFile>,
}

#[derive(Debug, thiserror::Error)]
pub enum StoreError {
    #[error("cannot read the world directory {path}: {source}")]
    Read {
        path: PathBuf,
        source: std::io::Error,
    },
    #[error("{0} has no {MANIFEST}: is WORLD_DIR the stream directory (web/dist/world)?")]
    NoManifest(PathBuf),
    #[error("compressing {name}: {source}")]
    Compress {
        name: String,
        source: std::io::Error,
    },
}

impl WorldStore {
    /// Pure: hash and precompress the given `(file name, bytes)` pairs. Names with an extension
    /// the stream does not use are left out.
    pub fn from_files(
        files: impl IntoIterator<Item = (String, Bytes)>,
    ) -> Result<Self, StoreError> {
        files
            .into_iter()
            .filter_map(|(name, data)| ContentType::of_name(&name).map(|t| (name, t, data)))
            .map(|(name, content_type, data)| {
                let hash = ContentHash::of(&data);
                let body = match content_type {
                    ContentType::Json => precompress(&name, data)?,
                    ContentType::GltfBinary | ContentType::Png => Body::Plain(data),
                };
                Ok((
                    name,
                    StoredFile {
                        hash,
                        content_type,
                        body,
                    },
                ))
            })
            .collect::<Result<HashMap<_, _>, _>>()
            .map(|files| Self { files })
    }

    pub fn get(&self, name: &str) -> Option<&StoredFile> {
        self.files.get(name)
    }

    pub fn len(&self) -> usize {
        self.files.len()
    }

    pub fn is_empty(&self) -> bool {
        self.files.is_empty()
    }

    /// Bytes held, all variants counted.
    pub fn held_bytes(&self) -> usize {
        self.files
            .values()
            .map(|f| match &f.body {
                Body::Plain(b) => b.len(),
                Body::Compressed {
                    identity,
                    brotli,
                    gzip,
                } => identity.len() + brotli.len() + gzip.len(),
            })
            .sum()
    }
}

fn precompress(name: &str, data: Bytes) -> Result<Body, StoreError> {
    let error = |source| StoreError::Compress {
        name: name.to_owned(),
        source,
    };
    // Local writers: the compressors are streaming APIs.
    let gzip = {
        let mut encoder = flate2::write::GzEncoder::new(Vec::new(), flate2::Compression::best());
        encoder.write_all(&data).map_err(error)?;
        encoder.finish().map_err(error)?
    };
    let brotli = {
        let mut encoder = brotli::CompressorWriter::new(Vec::new(), 4096, 11, 22);
        encoder.write_all(&data).map_err(error)?;
        encoder.flush().map_err(error)?;
        encoder.into_inner()
    };
    Ok(Body::Compressed {
        identity: data,
        brotli: Bytes::from(brotli),
        gzip: Bytes::from(gzip),
    })
}

/// Read every regular file directly inside `dir` and build the store (the only I/O here).
pub fn load_dir(dir: &Path) -> Result<WorldStore, StoreError> {
    let read_error = |path: &Path| {
        let path = path.to_path_buf();
        move |source| StoreError::Read { path, source }
    };
    let files = std::fs::read_dir(dir)
        .map_err(read_error(dir))?
        .map(|entry| entry.map_err(read_error(dir)))
        .filter_map(|entry| {
            entry
                .and_then(|e| {
                    let path = e.path();
                    let is_file = e.file_type().map_err(read_error(&path))?.is_file();
                    let name = e.file_name().into_string().ok();
                    match (is_file, name) {
                        (true, Some(name)) => std::fs::read(&path)
                            .map(|data| Some((name, Bytes::from(data))))
                            .map_err(read_error(&path)),
                        _ => Ok(None),
                    }
                })
                .transpose()
        })
        .collect::<Result<Vec<_>, _>>()?;
    let store = WorldStore::from_files(files)?;
    match store.get(MANIFEST) {
        Some(_) => Ok(store),
        None => Err(StoreError::NoManifest(dir.to_path_buf())),
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::io::Read;

    fn store() -> WorldStore {
        WorldStore::from_files([
            (
                "manifest.json".into(),
                Bytes::from_static(b"{\"tile\":128}"),
            ),
            ("c_0_0.glb".into(), Bytes::from_static(b"glTF....")),
            ("notes.txt".into(), Bytes::from_static(b"ignored")),
        ])
        .unwrap()
    }

    #[test]
    fn hash_is_first_ten_hex_of_sha256() {
        // sha256("abc") = ba7816bf8f01cfea...
        assert_eq!(ContentHash::of(b"abc").as_str(), "ba7816bf8f");
    }

    #[test]
    fn content_types_by_extension() {
        assert_eq!(ContentType::of_name("c_-1_2.json"), Some(ContentType::Json));
        assert_eq!(
            ContentType::of_name("far.glb"),
            Some(ContentType::GltfBinary)
        );
        assert_eq!(ContentType::of_name("map.png"), Some(ContentType::Png));
        assert_eq!(ContentType::of_name("README"), None);
        assert_eq!(ContentType::of_name("x.html"), None);
    }

    #[test]
    fn json_is_precompressed_and_binary_is_not() {
        let store = store();
        assert_eq!(store.len(), 2, "unknown types are left out");
        let manifest = store.get("manifest.json").unwrap();
        let gzip = manifest.bytes(Encoding::Gzip).unwrap();
        let text = {
            let mut out = String::new();
            flate2::read::GzDecoder::new(&gzip[..])
                .read_to_string(&mut out)
                .unwrap();
            out
        };
        assert_eq!(text, "{\"tile\":128}");
        let brotli = manifest.bytes(Encoding::Brotli).unwrap();
        let text = {
            let mut out = String::new();
            brotli::Decompressor::new(&brotli[..], 4096)
                .read_to_string(&mut out)
                .unwrap();
            out
        };
        assert_eq!(text, "{\"tile\":128}");
        let glb = store.get("c_0_0.glb").unwrap();
        assert_eq!(glb.encodings(), &[Encoding::Identity]);
        assert_eq!(glb.bytes(Encoding::Gzip), None);
    }

    #[test]
    fn etags_differ_per_encoding() {
        let store = store();
        let f = store.get("manifest.json").unwrap();
        let h = f.hash.as_str();
        assert_eq!(f.etag(Encoding::Identity), format!("\"{h}\""));
        assert_eq!(f.etag(Encoding::Brotli), format!("\"{h}-br\""));
        assert_eq!(f.etag(Encoding::Gzip), format!("\"{h}-gz\""));
    }
}
