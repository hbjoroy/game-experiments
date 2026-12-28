//! Gamer tags: the only name other players ever see.

use serde::Serialize;

pub const MIN: usize = 3;
pub const MAX: usize = 20;

/// A valid tag: 3 to 20 Latin letters, digits, spaces, `-`, `_` or `.`, starting and ending with
/// a letter or digit, and never two separators in a row.
#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
#[serde(transparent)]
pub struct GamerTag(String);

#[derive(Debug, Clone, Copy, PartialEq, Eq, thiserror::Error)]
pub enum TagError {
    #[error("Use at least {MIN} characters.")]
    TooShort,
    #[error("Use at most {MAX} characters.")]
    TooLong,
    #[error("Use letters, digits and single spaces, dots, dashes or underscores.")]
    Characters,
}

/// Letters from the Latin blocks (so æ, ø, å and é work) but no look-alikes from other scripts.
fn is_letter_or_digit(c: char) -> bool {
    c.is_ascii_alphanumeric() || (c.is_alphabetic() && ('\u{c0}'..='\u{17f}').contains(&c))
}

const fn is_separator(c: char) -> bool {
    matches!(c, ' ' | '-' | '_' | '.')
}

impl GamerTag {
    pub fn parse(raw: &str) -> Result<Self, TagError> {
        let tag = raw.trim();
        let count = tag.chars().count();
        let edges_ok = tag.chars().next().is_some_and(is_letter_or_digit)
            && tag.chars().next_back().is_some_and(is_letter_or_digit);
        let body_ok = tag
            .chars()
            .all(|c| is_letter_or_digit(c) || is_separator(c))
            && !tag
                .chars()
                .zip(tag.chars().skip(1))
                .any(|(a, b)| is_separator(a) && is_separator(b));
        match count {
            _ if count < MIN => Err(TagError::TooShort),
            _ if count > MAX => Err(TagError::TooLong),
            _ if edges_ok && body_ok => Ok(Self(tag.to_owned())),
            _ => Err(TagError::Characters),
        }
    }

    pub fn as_str(&self) -> &str {
        &self.0
    }

    /// Two tags with the same key are the same name to a reader: case and separators don't count.
    pub fn key(&self) -> String {
        key(&self.0)
    }

    /// The tag to offer a new player, made from their user name. An email address only
    /// contributes the part before the `@`.
    #[must_use]
    pub fn suggest(user_name: &str) -> Self {
        let local = user_name.split('@').next().unwrap_or_default();
        let allowed = |c: char| match c {
            c if is_letter_or_digit(c) || is_separator(c) => c,
            _ => ' ',
        };
        // Of several separators in a row, and of those at the start, only the first can stay.
        let cleaned = std::iter::once(' ')
            .chain(local.chars().map(allowed))
            .zip(local.chars().map(allowed))
            .filter(|(before, c)| !(is_separator(*before) && is_separator(*c)))
            .map(|(_, c)| c)
            .take(MAX)
            .collect::<String>();
        Self::parse(cleaned.trim_end_matches(is_separator))
            .unwrap_or_else(|_| Self("Player".to_owned()))
    }

    /// The same tag with a number, for when it is taken: `Harald` → `Harald 2`.
    #[must_use]
    pub fn numbered(&self, n: u32) -> Self {
        let suffix = format!(" {n}");
        let room = MAX - suffix.chars().count().min(MAX);
        let stem = self.0.chars().take(room).collect::<String>();
        Self(format!(
            "{}{suffix}",
            stem.trim_end_matches(|c: char| is_separator(c))
        ))
    }
}

fn key(tag: &str) -> String {
    tag.chars()
        .filter(|c| !is_separator(*c))
        .flat_map(char::to_lowercase)
        .collect()
}

#[cfg(test)]
mod tests {
    use super::*;
    use proptest::prelude::*;

    #[test]
    fn accepts_ordinary_names() {
        for raw in ["Ada", "Bjørn 42", "neon_fox", "R2-D2", "  padded  ", "a.b"] {
            assert!(GamerTag::parse(raw).is_ok(), "{raw:?}");
        }
        assert_eq!(GamerTag::parse("  padded  ").unwrap().as_str(), "padded");
    }

    #[test]
    fn refuses_the_rest() {
        assert_eq!(GamerTag::parse("ab"), Err(TagError::TooShort));
        assert_eq!(GamerTag::parse(&"x".repeat(21)), Err(TagError::TooLong));
        for raw in [
            "a  b",
            "-abc",
            "abc.",
            "a<b>",
            "аdmin",
            "a\u{202e}bc",
            "tab\tbed",
        ] {
            assert_eq!(GamerTag::parse(raw), Err(TagError::Characters), "{raw:?}");
        }
    }

    #[test]
    fn case_and_separators_do_not_make_a_new_name() {
        let key = |raw| GamerTag::parse(raw).unwrap().key();
        assert_eq!(key("Neon Fox"), key("neon_fox"));
        assert_ne!(key("Neon Fox"), key("Neon Fox 2"));
    }

    #[test]
    fn suggestions_come_from_the_user_name() {
        let suggest = |raw| GamerTag::suggest(raw).as_str().to_owned();
        assert_eq!(suggest("neonfox"), "neonfox");
        assert_eq!(suggest("ada.lovelace@example.test"), "ada.lovelace");
        assert_eq!(suggest("__neon_fox (work)"), "neon_fox work");
        assert_eq!(suggest("x"), "Player");
        assert_eq!(suggest(""), "Player");
    }

    proptest! {
        #[test]
        fn every_suggestion_is_valid(raw in ".{0,60}", n in 2_u32..100_000) {
            let tag = GamerTag::suggest(&raw);
            let numbered = tag.numbered(n);
            prop_assert_eq!(GamerTag::parse(tag.as_str()), Ok(tag));
            prop_assert_eq!(GamerTag::parse(numbered.as_str()), Ok(numbered));
        }
    }
}
