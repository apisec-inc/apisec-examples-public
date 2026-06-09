# `config/auth-examples/` — what these files are for

> **These files are NOT how you authenticate to APIsec NG.**
> They're for fetching OpenAPI specs from **your own** protected systems.

## Quick disambiguation

| Goal | Where to look |
|---|---|
| **Authenticate to APIsec NG** (run scans, register apps, etc.) | `APISEC_API_TOKEN` in `config/.env` — that's it. No file in this folder is involved. |
| **Fetch an OpenAPI spec from your own backend** that requires auth (Boomi, internal gateway, Azure-AD-protected, etc.) | Pick a template from this folder, copy it, fill in your creds, pass it via `--auth-from <file>` |

If your OpenAPI spec is a local file, a public URL, or otherwise downloadable without credentials, **you can ignore this folder entirely.**

## When you'd actually use these

The auth templates here back the pluggable `lib/auth_providers.py` layer. They're consumed by:
- `scripts/fetch_specs_with_auth.py`
- `scripts/register_app_from_spec.py --auth-from <file>`
- Any script that needs to download an OAS from a protected URL before sending it to APIsec NG

The flow is: **your-protected-system → (these creds) → OAS in hand → APIsec NG (which uses `APISEC_API_TOKEN`).**

## Template index

| File | When to use |
|---|---|
| `api_key.example.auth.json` | Your spec endpoint requires a static header like `X-API-Key: ...` |
| `basic.example.auth.json` | HTTP Basic auth (`username:password` over HTTPS) |
| `bearer_login.example.auth.json` | You need to POST credentials to a login endpoint and use the returned bearer token |
| `oauth2_client_credentials.example.auth.json` | OAuth2 client-credentials grant (typical for Azure AD, Okta, etc.) |
| `custom_headers.example.auth.json` | Anything else — arbitrary headers added to each request |

## Usage

```bash
# 1. Copy a template
cp config/auth-examples/oauth2_client_credentials.example.auth.json config/my-spec-auth.json

# 2. Fill in real values
$EDITOR config/my-spec-auth.json   # replace REPLACE_ME fields

# 3. Use it
uv run python scripts/fetch_specs_with_auth.py --auth-from config/my-spec-auth.json
```

Files named `*.local.json` and `auth.json` are gitignored — safe places to store filled-in credentials locally.
