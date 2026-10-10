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

Project role replies use CCR's `router-managed` binding and Strata resource
probes use the Strata API key. Both credentials live in a private file owned by
the service account, outside the repository:

```text
~/.config/mrlc/credentials.env   # mode 0600, owner samera2022
MRLC_CCR_BASE_URL=http://127.0.0.1:3456
CCR_API_KEY=<the local CCR API key>
MRLC_STRATA_URL=http://127.0.0.1:18203
MRLC_STRATA_API_KEY=<the local Strata API key>
```

`infra/credentials.py` loads this file at console start (`MRLC_CREDENTIALS_FILE`
overrides the path). It refuses files that are not `0600`, not owned by the
service account, or contain keys other than the four above, and it never
overrides variables already present in the environment. The optional
root-managed `EnvironmentFile=-/etc/mrlc/console.env` therefore still takes
precedence when an operator wants host-level injection. The startup log lists
only the loaded and missing variable names, never values.

Both endpoints resolve through `infra/endpoints.py`, which defaults to loopback
and accepts only these environment overrides. Never add a site LAN address to
source, units, or committed config; a laptop-to-desktop direct Ethernet segment
is temporary and its addresses disappear. MRLC always references
`MRLC_STRATA_API_KEY`, so an unconfigured credential fails loudly as
`missing credential reference` instead of probing anonymously.

Restart the console service after changing either file. CCR owns all backend
model selection; the browser and role profile do not choose a concrete model.

`Router/CLIProxyAPI/` is not a deployment component. CCR is the sole formal
Model/Provider Gateway in the MRLC runtime topology. Credentials belong only
in environment variables or ignored local configuration.
