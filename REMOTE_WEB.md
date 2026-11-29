# Remote Web control

The recommended interface is the standalone Headless Web console. See [installation](docs/web-ui-uv-install.md) and [Tailscale access](docs/web-ui-tailnet-access.md).

The optional legacy GUI bridge (`FGO_REMOTE_WEB=1`) runs inside the existing GUI process and is not the upstream `fgo.py web` mode. It binds only to IPv4 loopback and uses a Bearer token generated in the user's local application-data directory. Do not expose it directly or publish its token. The new Headless console uses a separate local controller and optional capability-authorized gateway; the two controllers must not own the same device concurrently.

The upstream Web mode is disabled: its CLI entrypoint exits with migration instructions, its server refuses to listen, and imported WSGI routes return HTTP 410. Use the Headless console instead. Historical Docker Web examples are not supported by this fork.

The GUI bridge supports cached frames, gated gestures and cooperative takeover. A queued command is not proof that execution succeeded. The Headless console is the preferred path for mobile operation and physical Android deployment. See the acceptance documents for tested and pending scenarios.
