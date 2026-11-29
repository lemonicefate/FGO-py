# Remote Web control

The recommended interface is the standalone Headless Web console. See [installation](docs/web-ui-uv-install.md) and [Tailscale access](docs/web-ui-tailnet-access.md).

The optional legacy GUI bridge (`FGO_REMOTE_WEB=1`) is disabled in this release after independent review identified device-access races. The original desktop GUI remains available. The bridge's source is retained for future development, but the GUI startup hook does not start it, direct startup is rejected, and all imported HTTP routes return 410 even with a valid token. Use the standalone Headless console and optional capability-authorized gateway.

The upstream Web mode is disabled: its CLI entrypoint exits with migration instructions, its server refuses to listen, and imported WSGI routes return HTTP 410. Use the Headless console instead. Historical Docker Web examples are not supported by this fork.

Before reconsidering the retired GUI bridge, resolve device-access races, cached-frame freshness, event synchronization and coordinate rounding. The Headless console is the supported path for mobile operation and physical Android deployment. See the acceptance documents for tested and pending scenarios.
