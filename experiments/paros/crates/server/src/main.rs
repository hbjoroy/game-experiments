//! `paros_server`: serves the paros web client and its streamed world. See the crate docs
//! (`src/lib.rs`) for the design and `src/config.rs` for the environment variables.

use std::sync::Arc;
use std::time::Instant;

use anyhow::Context;
use tracing::{info, warn};
use tracing_subscriber::EnvFilter;

use paros_server::{app, config, store};

#[tokio::main]
async fn main() -> anyhow::Result<()> {
    tracing_subscriber::fmt()
        .with_env_filter(
            EnvFilter::try_from_default_env().unwrap_or_else(|_| EnvFilter::new("info")),
        )
        .with_ansi(std::io::IsTerminal::is_terminal(&std::io::stdout()))
        .init();

    let config = config::from_env(|key| std::env::var(key).ok())?;
    anyhow::ensure!(
        config.web_dir.join("index.html").is_file(),
        "{} has no index.html: set WEB_DIR to the built client (npm run build → web/dist)",
        config.web_dir.display()
    );

    let started = Instant::now();
    let world = store::load_dir(&config.world_dir)
        .with_context(|| format!("loading the world from {}", config.world_dir.display()))?;
    info!(
        files = world.len(),
        held_bytes = world.held_bytes(),
        ms = started.elapsed().as_millis(),
        dir = %config.world_dir.display(),
        "world loaded"
    );

    let router = app::router(&config.base, &config.web_dir, Arc::new(world));
    let listener = tokio::net::TcpListener::bind(config.addr)
        .await
        .with_context(|| format!("binding {}", config.addr))?;
    info!(
        "serving {} on http://{}{}/",
        config.web_dir.display(),
        config.addr,
        config.base.as_str()
    );
    axum::serve(listener, router)
        .with_graceful_shutdown(shutdown_signal())
        .await
        .context("serving")?;
    info!("stopped");
    Ok(())
}

/// Resolves on Ctrl-C or SIGTERM (what Kubernetes sends); in-flight requests then finish.
async fn shutdown_signal() {
    let interrupt = async {
        if let Err(error) = tokio::signal::ctrl_c().await {
            warn!(%error, "cannot listen for Ctrl-C");
            std::future::pending::<()>().await;
        }
    };
    #[cfg(unix)]
    let terminate = async {
        match tokio::signal::unix::signal(tokio::signal::unix::SignalKind::terminate()) {
            Ok(mut signal) => {
                signal.recv().await;
            }
            Err(error) => {
                warn!(%error, "cannot listen for SIGTERM");
                std::future::pending::<()>().await;
            }
        }
    };
    #[cfg(not(unix))]
    let terminate = std::future::pending::<()>();
    tokio::select! {
        () = interrupt => info!("Ctrl-C: shutting down"),
        () = terminate => info!("SIGTERM: shutting down"),
    }
}
