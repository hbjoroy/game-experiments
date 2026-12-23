//! The conversation with the identity provider (Authentik, `OpenID` Connect): authorization code
//! flow with PKCE, state and nonce, then refresh tokens to keep a session honest.

use std::sync::Arc;
use std::time::{Duration, Instant};

use anyhow::Context;
use openidconnect::core::{
    CoreAuthPrompt, CoreAuthenticationFlow, CoreClient, CoreProviderMetadata,
};
use openidconnect::reqwest;
use openidconnect::{
    AuthorizationCode, ClientId, ClientSecret, CsrfToken, EndpointMaybeSet, EndpointNotSet,
    EndpointSet, IssuerUrl, Nonce, OAuth2TokenResponse, PkceCodeChallenge, PkceCodeVerifier,
    RedirectUrl, RefreshToken, RequestTokenError, Scope, TokenResponse, url::Url,
};
use serde::{Deserialize, Serialize};
use tokio::sync::Mutex;

use crate::config;

/// The provider's description (endpoints and signing keys) is read again after this long, so a
/// rotated signing key heals by itself.
const DISCOVERY_LIFETIME: Duration = Duration::from_secs(60 * 60);

/// How recent a sign-in must be to count, after signing out here.
const FRESH_SIGN_IN: Duration = Duration::from_secs(30);

type Client = CoreClient<
    EndpointSet,
    EndpointNotSet,
    EndpointNotSet,
    EndpointNotSet,
    EndpointMaybeSet,
    EndpointMaybeSet,
>;

pub struct Provider {
    config: config::Oidc,
    redirect: RedirectUrl,
    http: reqwest::Client,
    client: Mutex<Option<(Instant, Arc<Client>)>>,
}

/// How the provider should receive somebody who is already signed in there.
#[derive(Debug, Clone, Copy)]
pub enum Greeting {
    /// Straight through, without a question.
    WelcomeBack,
    /// Ask again: they signed out here, so it may be somebody else.
    AskWho,
}

/// What must be remembered between leaving for the provider and coming back.
#[derive(Debug, Clone, Serialize, Deserialize)]
pub struct Attempt {
    pub state: String,
    nonce: String,
    verifier: String,
    pub return_to: String,
}

/// Who signed in.
#[derive(Debug, Clone)]
pub struct Identity {
    pub issuer: String,
    pub subject: String,
    pub user_name: String,
    pub refresh_token: Option<String>,
}

/// The answer to "is this account still welcome?".
#[derive(Debug)]
pub enum Refreshed {
    /// Yes. Providers replace the refresh token on every use.
    Valid { refresh_token: Option<String> },
    /// The provider refused: signed out there, disabled, or away for too long.
    Gone,
}

impl Provider {
    pub fn new(config: config::Oidc, public_url: &str) -> anyhow::Result<Self> {
        Ok(Self {
            config,
            redirect: RedirectUrl::new(format!("{public_url}/api/v1/auth/callback"))
                .context("PUBLIC_URL")?,
            http: reqwest::ClientBuilder::new()
                // Following redirects would let a provider point us at internal addresses.
                .redirect(reqwest::redirect::Policy::none())
                .timeout(Duration::from_secs(10))
                .build()?,
            client: Mutex::new(None),
        })
    }

    /// Discovered on first use, not at start-up: leaderboards work while the provider is down.
    async fn client(&self) -> anyhow::Result<Arc<Client>> {
        let mut cached = self.client.lock().await;
        if let Some((read, client)) = cached.as_ref()
            && read.elapsed() < DISCOVERY_LIFETIME
        {
            return Ok(Arc::clone(client));
        }
        let issuer = IssuerUrl::new(self.config.issuer.clone()).context("OIDC_ISSUER")?;
        let metadata = CoreProviderMetadata::discover_async(issuer, &self.http)
            .await
            .context("reading the identity provider's configuration")?;
        let client = Arc::new(
            CoreClient::from_provider_metadata(
                metadata,
                ClientId::new(self.config.client_id.clone()),
                Some(ClientSecret::new(self.config.client_secret.clone())),
            )
            .set_redirect_uri(self.redirect.clone()),
        );
        *cached = Some((Instant::now(), Arc::clone(&client)));
        Ok(client)
    }

    /// Where to send the browser, and what to remember until it returns.
    pub async fn begin(
        &self,
        return_to: String,
        greeting: Greeting,
    ) -> anyhow::Result<(Url, Attempt)> {
        let client = self.client().await?;
        let (challenge, verifier) = PkceCodeChallenge::new_random_sha256();
        let request = client
            .authorize_url(
                CoreAuthenticationFlow::AuthorizationCode,
                CsrfToken::new_random,
                Nonce::new_random,
            )
            .add_scope(Scope::new("profile".into()))
            .add_scope(Scope::new("offline_access".into()))
            .set_pkce_challenge(challenge);
        let (url, state, nonce) = match greeting {
            Greeting::WelcomeBack => request,
            // Authentik honours `prompt=login` alone only every other time, so ask for a fresh
            // sign-in as well.
            Greeting::AskWho => request
                .add_prompt(CoreAuthPrompt::Login)
                .set_max_age(FRESH_SIGN_IN),
        }
        .url();
        let attempt = Attempt {
            state: state.into_secret(),
            nonce: nonce.secret().clone(),
            verifier: verifier.into_secret(),
            return_to,
        };
        Ok((url, attempt))
    }

    /// Trade the code for tokens and check the ID token's signature, audience, expiry and nonce.
    pub async fn finish(&self, attempt: &Attempt, code: String) -> anyhow::Result<Identity> {
        let client = self.client().await?;
        let tokens = client
            .exchange_code(AuthorizationCode::new(code))
            .context("the provider has no token endpoint")?
            .set_pkce_verifier(PkceCodeVerifier::new(attempt.verifier.clone()))
            .request_async(&self.http)
            .await
            .context("exchanging the code")?;
        let claims = tokens
            .id_token()
            .context("the provider sent no ID token")?
            .claims(
                &client.id_token_verifier(),
                &Nonce::new(attempt.nonce.clone()),
            )
            .context("checking the ID token")?;
        Ok(Identity {
            issuer: claims.issuer().to_string(),
            subject: claims.subject().to_string(),
            user_name: claims
                .preferred_username()
                .map(|name| name.to_string())
                .unwrap_or_default(),
            refresh_token: tokens.refresh_token().map(|t| t.secret().clone()),
        })
    }

    pub async fn refresh(&self, token: String) -> anyhow::Result<Refreshed> {
        let client = self.client().await?;
        let answer = client
            .exchange_refresh_token(&RefreshToken::new(token))
            .context("the provider has no token endpoint")?
            .request_async(&self.http)
            .await;
        match answer {
            Ok(tokens) => Ok(Refreshed::Valid {
                refresh_token: tokens.refresh_token().map(|t| t.secret().clone()),
            }),
            // Only "this token is no good" ends a session. A wrong client secret or an outage is
            // our problem, not the player's.
            Err(RequestTokenError::ServerResponse(refusal))
                if refusal.error().as_ref() == "invalid_grant" =>
            {
                Ok(Refreshed::Gone)
            }
            Err(error) => Err(anyhow::Error::new(error).context("refreshing a session")),
        }
    }
}
