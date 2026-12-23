//! What can go wrong for a caller. Anything unexpected is logged and answered as `Internal`.

use api_core::tag::TagError;
use axum::Json;
use axum::http::StatusCode;
use axum::response::{IntoResponse, Response};
use serde_json::json;

#[derive(Debug, thiserror::Error)]
pub enum ApiError {
    #[error("Sign in first.")]
    SignedOut,
    #[error("There is no such game.")]
    NoSuchGame,
    #[error("{0}")]
    BadTag(#[from] TagError),
    #[error("That tag is taken.")]
    TagTaken { suggestion: String },
    #[error("This run can't be ranked: {0}.")]
    Refused(String),
    #[error("Too many runs in a short time. Try again later.")]
    TooMany,
    #[error("The request did not come from the games site.")]
    ForeignOrigin,
    #[error("Something went wrong on the server.")]
    Internal(#[source] anyhow::Error),
}

impl From<sqlx::Error> for ApiError {
    fn from(error: sqlx::Error) -> Self {
        Self::Internal(error.into())
    }
}

impl From<anyhow::Error> for ApiError {
    fn from(error: anyhow::Error) -> Self {
        Self::Internal(error)
    }
}

impl IntoResponse for ApiError {
    fn into_response(self) -> Response {
        let (status, kind) = match &self {
            Self::SignedOut => (StatusCode::UNAUTHORIZED, "SignedOut"),
            Self::NoSuchGame => (StatusCode::NOT_FOUND, "NoSuchGame"),
            Self::BadTag(_) => (StatusCode::UNPROCESSABLE_ENTITY, "BadTag"),
            Self::TagTaken { .. } => (StatusCode::CONFLICT, "TagTaken"),
            Self::Refused(_) => (StatusCode::UNPROCESSABLE_ENTITY, "Refused"),
            Self::TooMany => (StatusCode::TOO_MANY_REQUESTS, "TooMany"),
            Self::ForeignOrigin => (StatusCode::FORBIDDEN, "ForeignOrigin"),
            Self::Internal(error) => {
                tracing::error!("{error:#}");
                (StatusCode::INTERNAL_SERVER_ERROR, "Internal")
            }
        };
        let message = self.to_string();
        let body = match self {
            Self::TagTaken { suggestion } => {
                json!({ "kind": kind, "message": message, "suggestion": suggestion })
            }
            _ => json!({ "kind": kind, "message": message }),
        };
        (status, Json(body)).into_response()
    }
}
