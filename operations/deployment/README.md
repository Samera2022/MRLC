# Deployment Entry Points

The repository-level startup wrappers live in `scripts/`. The canonical local
service names are `inf`, `ccr`, `cxa`, and `dsh`; `scripts/start-platform`
supervises Infra and CCR and can attach one foreground Worker.

## Web Console

The authenticated MRLC console is intentionally loopback-only on
`127.0.0.1:8790`. `mrlc-console.caddy` makes Caddy terminate TLS for
`mrlc.home.samera2022.com` and reverse-proxy only that local listener. FRP
continues to publish the existing TCP tunnel from remote port `6077` to Caddy
on `127.0.0.1:443`; the remote edge maps that port to public HTTPS `443`.
It does not publish port 8790, Infra, CCR, Codex, or DSH directly.

Install the persistent system configuration with:

```bash
sudo scripts/deploy-web
```

This validates the assembled Caddyfile before replacing it, installs the
`mrlc-console.service` unit, starts the service, and reloads Caddy. The script
updates only the block delimited by `BEGIN/END MRLC console` comments. It does
not alter the already-established FRP TCP tunnel.

The first console start creates `.mrlc/ui-identities.json` with mode `0600` if
it does not already exist. This local ignored file is the UI credential source;
never use a CCR provider credential for the web login and never commit either
file.

Project role replies use CCR's `router-managed` binding and require the gateway
credential in the console service environment. Store it in the root-protected
local file `/etc/mrlc/console.env` (owned by the service account, mode `0600`):

```text
MRLC_CCR_BASE_URL=http://127.0.0.1:3456
CCR_API_KEY=<the local CCR API key>
```

Strata is reached through the same file for read-only `/v1/models`, `/slots`,
and `/metrics` probes:

```text
MRLC_STRATA_URL=http://127.0.0.1:18203
MRLC_STRATA_API_KEY=<the local Strata API key>
```

Both endpoints resolve through `infra/endpoints.py`, which defaults to loopback
and accepts only these environment overrides. Never add a site LAN address to
source, units, or committed config; a laptop-to-desktop direct Ethernet segment
is temporary and its addresses disappear. MRLC always references
`MRLC_STRATA_API_KEY`, so an unconfigured credential fails loudly as
`missing credential reference` instead of probing anonymously.

Restart the console service after changing this file. CCR owns all backend
model selection; the browser and role profile do not choose a concrete model.

`Router/CLIProxyAPI/` is not a deployment component. CCR is the sole formal
Model/Provider Gateway in the MRLC runtime topology. Credentials belong only
in environment variables or ignored local configuration.
