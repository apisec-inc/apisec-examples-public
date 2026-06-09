"""Reusable authentication providers for standalone example scripts.

Why: Many customers host OpenAPI specs behind authentication. We provide a
small, dependency-light abstraction to build request/CLI (curl) arguments for
fetching protected resources, without importing the main Toolkit.

Scope (Task 1):
- Define provider interfaces and config dataclasses
- Implement API Key, Basic, Bearer (token-provided only), Custom providers
- Provide factory to load providers from a JSON-like dict
- OAuth2 and Bearer login-flow will be implemented in later tasks

Security:
- Do not print or return secrets in human-readable outputs
- `get_curl_args()` must sanitize secrets
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any, Literal, Protocol

# Get logger for this module
logger = logging.getLogger(__name__)

try:  # Prefer absolute imports for standalone script usage
    from common import run_curl
    from constants import MIN_LENGTH_FOR_PARTIAL_SECRET_DISPLAY
except Exception:  # pragma: no cover - fallback when used as a package
    from .common import run_curl  # type: ignore
    from .constants import MIN_LENGTH_FOR_PARTIAL_SECRET_DISPLAY  # type: ignore

# -----------------------------
# Helpers
# -----------------------------


def _sanitize_secret(secret: str) -> str:
    """Return a masked version of a secret for safe display/logging."""
    if not secret:
        return "***"
    return (
        f"{secret[:4]}...{secret[-4:]}"
        if len(secret) > MIN_LENGTH_FOR_PARTIAL_SECRET_DISPLAY
        else "***"
    )


class AuthProvider(Protocol):
    """Interface for auth providers used by standalone example scripts.

    Implementations must supply:
    - build_request_args(): returns kwargs usable by HTTP clients
      e.g., {"headers": {...}, "auth": (username, password)}
    - get_curl_args(): returns a list of curl flags for auth (secrets sanitized)
    """

    def build_request_args(self) -> dict[str, Any]:  # pragma: no cover - signature only
        ...

    def get_curl_args(self) -> list[str]:  # pragma: no cover - signature only
        ...


# -----------------------------
# Config models
# -----------------------------


AuthType = Literal["api_key", "basic", "bearer", "oauth2", "custom"]


@dataclass(frozen=True)
class ApiKeyConfig:
    header_name: str
    token: str
    placement: Literal["header", "query"] = "header"  # MVP: header only
    query_param_name: str | None = None


@dataclass(frozen=True)
class BasicConfig:
    username: str
    password: str


@dataclass(frozen=True)
class BearerConfig:
    # Mode A: Provided token
    token: str | None = None
    # Mode B (future task): Acquire token via login endpoint
    auth_url: str | None = None
    username: str | None = None
    password: str | None = None
    content_type: Literal["application/json", "application/x-www-form-urlencoded"] = (
        "application/json"
    )
    username_key: str = "username"
    password_key: str = "password"  # noqa: S105
    response_token_path: str = "token"  # dot-path inside JSON  # noqa: S105


@dataclass(frozen=True)
class OAuth2Config:
    token_url: str
    client_id: str
    client_secret: str
    grant_type: str = "client_credentials"
    scope: str | None = None
    audience: str | None = None
    placement: Literal["header", "query"] = "header"
    header_name: str = "Authorization"
    query_param_name: str = "access_token"


@dataclass(frozen=True)
class CustomConfig:
    headers: Mapping[str, str]


# -----------------------------
# Providers
# -----------------------------


class ApiKeyProvider:
    def __init__(self, config: ApiKeyConfig) -> None:
        self.config = config

    def build_request_args(self) -> dict[str, Any]:
        if self.config.placement != "header":
            raise ValueError(
                "Unsupported API Key placement 'query' in MVP. Suggestion: set placement=header"
            )
        headers = {self.config.header_name: self.config.token}
        return {"headers": headers}

    def get_curl_args(self) -> list[str]:
        return ["-H", f"{self.config.header_name}: {_sanitize_secret(self.config.token)}"]


class BasicProvider:
    def __init__(self, config: BasicConfig) -> None:
        self.config = config

    def build_request_args(self) -> dict[str, Any]:
        # requests-style auth tuple
        return {"auth": (self.config.username, self.config.password)}

    def get_curl_args(self) -> list[str]:
        # Avoid leaking secrets; show masked credentials for visibility
        return [
            "-u",
            f"{self.config.username}:{_sanitize_secret(self.config.password)}",
        ]


class BearerProvider:
    def __init__(self, config: BearerConfig) -> None:
        self.config = config

    def build_request_args(self) -> dict[str, Any]:
        token = self.config.token or self.acquire_token()
        headers = {"Authorization": f"Bearer {token}"}
        return {"headers": headers}

    def get_curl_args(self) -> list[str]:
        if self.config.token:
            return ["-H", f"Authorization: Bearer {_sanitize_secret(self.config.token)}"]
        return ["-H", "Authorization: Bearer ***"]

    def acquire_token(self) -> str:
        """Acquire a bearer token via a simple login POST if configured.

        Returns:
            The bearer token string.

        Raises:
            ValueError: If required fields are missing or token cannot be parsed.
        """
        if not self.config.auth_url or not self.config.username or not self.config.password:
            logger.error("bearer_token_acquisition_failed", extra={
                "reason": "missing required fields",
                "has_auth_url": bool(self.config.auth_url),
                "has_username": bool(self.config.username),
                "has_password": bool(self.config.password)
            })
            raise ValueError(
                "Bearer auth requires either a provided token or auth_url + username + password."
            )

        logger.debug("bearer_token_acquisition_started", extra={
            "auth_url": str(self.config.auth_url),
            "username": self.config.username,
            "content_type": self.config.content_type
        })

        headers = ["-H", f"Content-Type: {self.config.content_type}"]
        if self.config.content_type == "application/json":
            body = (
                "{"
                f'"{self.config.username_key}":"{self.config.username}",'
                f'"{self.config.password_key}":"{self.config.password}"'
                "}"
            )
            data_args = ["-d", body]
        else:
            # application/x-www-form-urlencoded
            form = (
                f"{self.config.username_key}={self.config.username}&"
                f"{self.config.password_key}={self.config.password}"
            )
            data_args = ["--data", form]

        curl_args = [
            "-sS",
            "-X",
            "POST",
            *headers,
            *data_args,
            str(self.config.auth_url),
        ]
        rc, out, err = run_curl(curl_args)
        if rc != 0:
            logger.error("bearer_token_request_failed", extra={
                "auth_url": str(self.config.auth_url),
                "return_code": rc,
                "error": err.strip() or "curl error"
            })
            raise ValueError(f"Login request failed: {err.strip() or 'curl error'}")
        # Parse JSON and extract token via dot-path
        try:
            import json

            data = json.loads(out or "{}")
        except Exception as ex:
            logger.error("bearer_token_parse_failed", extra={
                "auth_url": str(self.config.auth_url),
                "error": str(ex)
            })
            raise ValueError(f"Auth server returned non-JSON response: {ex}") from ex

        token = _extract_dot_path(data, self.config.response_token_path)
        if not isinstance(token, str) or not token:
            logger.error("bearer_token_extraction_failed", extra={
                "auth_url": str(self.config.auth_url),
                "token_path": self.config.response_token_path
            })
            raise ValueError(
                "Unable to extract bearer token from response. "
                f"Checked path '{self.config.response_token_path}'."
            )
        
        logger.info("bearer_token_acquired", extra={
            "auth_url": str(self.config.auth_url),
            "username": self.config.username,
            "token_length": len(token)
        })
        
        return token


class OAuth2Provider:
    def __init__(self, config: OAuth2Config) -> None:
        self.config = config

    def build_request_args(self) -> dict[str, Any]:
        token = self.acquire_token()
        if self.config.placement != "header":
            raise ValueError(
                "Unsupported OAuth2 token placement 'query'. Suggestion: set placement=header."
            )
        headers = {self.config.header_name: f"Bearer {token}"}
        return {"headers": headers}

    def get_curl_args(self) -> list[str]:
        # Placeholder so callers can branch without failing; sanitized output
        return ["-H", "Authorization: Bearer ***"]

    def acquire_token(self) -> str:
        if not self.config.token_url or not self.config.client_id or not self.config.client_secret:
            logger.error("oauth2_token_acquisition_failed", extra={
                "reason": "missing required fields",
                "has_token_url": bool(self.config.token_url),
                "has_client_id": bool(self.config.client_id),
                "has_client_secret": bool(self.config.client_secret)
            })
            raise ValueError(
                "OAuth2 client_credentials requires 'token_url', 'client_id', and 'client_secret'."
            )
        
        logger.debug("oauth2_token_acquisition_started", extra={
            "token_url": self.config.token_url,
            "grant_type": self.config.grant_type,
            "has_scope": bool(self.config.scope),
            "has_audience": bool(self.config.audience)
        })
        
        form_parts = [
            f"grant_type={self.config.grant_type}",
            f"client_id={self.config.client_id}",
            f"client_secret={self.config.client_secret}",
        ]
        if self.config.scope:
            form_parts.append(f"scope={self.config.scope}")
        if self.config.audience:
            form_parts.append(f"audience={self.config.audience}")
        form = "&".join(form_parts)
        curl_args = [
            "-sS",
            "-X",
            "POST",
            "-H",
            "Content-Type: application/x-www-form-urlencoded",
            "--data",
            form,
            str(self.config.token_url),
        ]
        rc, out, err = run_curl(curl_args)
        if rc != 0:
            logger.error("oauth2_token_request_failed", extra={
                "token_url": self.config.token_url,
                "return_code": rc,
                "error": err.strip() or "curl error"
            })
            raise ValueError(f"OAuth2 token request failed: {err.strip() or 'curl error'}")
        try:
            import json

            data = json.loads(out or "{}")
        except Exception as ex:
            logger.error("oauth2_token_parse_failed", extra={
                "token_url": self.config.token_url,
                "error": str(ex)
            })
            raise ValueError(f"Token endpoint returned non-JSON response: {ex}") from ex

        token = data.get("access_token")
        if not isinstance(token, str) or not token:
            logger.error("oauth2_token_extraction_failed", extra={
                "token_url": self.config.token_url,
                "response_keys": list(data.keys())
            })
            raise ValueError("OAuth2 response missing 'access_token'")
        
        logger.info("oauth2_token_acquired", extra={
            "token_url": self.config.token_url,
            "grant_type": self.config.grant_type,
            "token_length": len(token)
        })
        
        return token


def _extract_dot_path(data: Any, path: str) -> Any:
    """Extract a value from nested dict using dot path (e.g., "data.token")."""
    if not path or not isinstance(data, dict):
        return None
    current: Any = data
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return None
        current = current[part]
    return current


class CustomProvider:
    def __init__(self, config: CustomConfig) -> None:
        # Normalize header keys and values
        headers: dict[str, str] = {}
        for k, v in dict(config.headers).items():
            if not isinstance(k, str) or not isinstance(v, str) or not k.strip():
                raise ValueError(
                    "Invalid custom header. Expected non-empty string keys and values."
                )
            headers[k.strip()] = v
        self.headers = headers

    def build_request_args(self) -> dict[str, Any]:
        return {"headers": dict(self.headers)}

    def get_curl_args(self) -> list[str]:
        args: list[str] = []
        for k, v in self.headers.items():
            value = v
            # Mask values that look like secrets
            if any(s in k.lower() for s in ("token", "secret", "password", "authorization")):
                value = _sanitize_secret(v)
            args.extend(["-H", f"{k}: {value}"])
        return args


# -----------------------------
# Wrapper to add extra headers on top of any provider
# -----------------------------


class WrappedHeadersProvider:
    def __init__(self, base: AuthProvider, extra_headers: Mapping[str, str]) -> None:
        # Normalize header keys/values
        headers: dict[str, str] = {}
        for k, v in dict(extra_headers).items():
            if not isinstance(k, str) or not isinstance(v, str) or not k.strip():
                raise ValueError("Invalid extra header. Expected non-empty string keys and values.")
            headers[k.strip()] = v
        self.base = base
        self.extra = headers

    def build_request_args(self) -> dict[str, Any]:
        args = self.base.build_request_args()
        merged = dict(args)
        base_headers = dict(merged.get("headers", {}))
        base_headers.update(self.extra)
        merged["headers"] = base_headers
        return merged

    def get_curl_args(self) -> list[str]:
        args = list(self.base.get_curl_args())
        for k, v in self.extra.items():
            value = v
            if any(s in k.lower() for s in ("token", "secret", "password", "authorization")):
                value = _sanitize_secret(v)
            args.extend(["-H", f"{k}: {value}"])
        return args

# -----------------------------
# Factory
# -----------------------------


def load_auth_provider(config: Mapping[str, Any]) -> AuthProvider:
    """Create an AuthProvider from a config mapping.

    Args:
        config: Mapping loaded from JSON or env describing the auth settings.

    Returns:
        An `AuthProvider` instance.

    Raises:
        ValueError: If required fields are missing or invalid.
    """
    logger.debug("auth_provider_loading", extra={
        "has_type": "type" in config
    })
    
    if "type" not in config:
        logger.error("auth_provider_load_failed", extra={
            "reason": "missing type field",
            "config_keys": list(config.keys())
        })
        raise ValueError(
            "Missing required field 'type' in auth config. "
            "Suggestion: set one of ['api_key','basic','bearer','oauth2','custom']."
        )

    auth_type = str(config["type"]).lower()
    logger.debug("auth_provider_type_identified", extra={"auth_type": auth_type})

    if auth_type == "api_key":
        header = config.get("header_name")
        token = config.get("token")
        if not header or not token:
            raise ValueError(
                "api_key config requires 'header_name' and 'token'. "
                'Example: {"type":"api_key","header_name":"X-API-Key","token":"..."}'
            )
        placement_val = str(config.get("placement", "header")).lower()
        placement_api_key: Literal["header", "query"]
        if placement_val in ("header", "query"):
            placement_api_key = placement_val  # type: ignore[assignment]
        else:
            placement_api_key = "header"  # default/fallback for invalid input
        provider: AuthProvider = ApiKeyProvider(
            ApiKeyConfig(
                header_name=str(header),
                token=str(token),
                placement=placement_api_key,
            )
        )
        # Optionally merge extra headers if present
        extra_headers = config.get("headers")
        if isinstance(extra_headers, Mapping) and extra_headers:
            provider = WrappedHeadersProvider(provider, extra_headers)
        logger.info("auth_provider_loaded", extra={"auth_type": auth_type})
        return provider

    if auth_type == "basic":
        username = config.get("username")
        password = config.get("password")
        if not username or not password:
            raise ValueError(
                "basic config requires 'username' and 'password'. "
                "Suggestion: store in a local auth.json and reference with --auth-from."
            )
        logger.info("auth_provider_loaded", extra={"auth_type": auth_type})
        return BasicProvider(BasicConfig(username=str(username), password=str(password)))

    if auth_type == "bearer":
        token = config.get("token")
        # Other fields are kept for future tasks
        content_type_val = str(config.get("content_type", "application/json"))
        content_type: Literal["application/json", "application/x-www-form-urlencoded"]
        if content_type_val in ("application/json", "application/x-www-form-urlencoded"):
            content_type = content_type_val  # type: ignore[assignment]
        else:
            content_type = "application/json"
        provider = BearerProvider(
            BearerConfig(
                token=str(token) if token else None,
                auth_url=(str(config.get("auth_url")) if config.get("auth_url") else None),
                username=(str(config.get("username")) if config.get("username") else None),
                password=(str(config.get("password")) if config.get("password") else None),
                content_type=content_type,
                username_key=str(config.get("username_key", "username")),
                password_key=str(config.get("password_key", "password")),
                response_token_path=str(config.get("response_token_path", "token")),
            )
        )
        extra_headers = config.get("headers")
        if isinstance(extra_headers, Mapping) and extra_headers:
            provider = WrappedHeadersProvider(provider, extra_headers)
        logger.info("auth_provider_loaded", extra={"auth_type": auth_type})
        return provider

    if auth_type == "oauth2":
        token_url = config.get("token_url")
        client_id = config.get("client_id")
        client_secret = config.get("client_secret")
        if not token_url or not client_id or not client_secret:
            raise ValueError(
                "oauth2 config requires 'token_url', 'client_id', and 'client_secret'."
            )
        placement_val = str(config.get("placement", "header")).lower()
        placement_oauth: Literal["header", "query"]
        if placement_val in ("header", "query"):
            placement_oauth = placement_val  # type: ignore[assignment]
        else:
            placement_oauth = "header"
        provider = OAuth2Provider(
            OAuth2Config(
                token_url=str(token_url),
                client_id=str(client_id),
                client_secret=str(client_secret),
                grant_type=str(config.get("grant_type", "client_credentials")),
                scope=(str(config.get("scope")) if config.get("scope") else None),
                audience=(str(config.get("audience")) if config.get("audience") else None),
                placement=placement_oauth,
                header_name=str(config.get("header_name", "Authorization")),
                query_param_name=str(config.get("query_param_name", "access_token")),
            )
        )
        extra_headers = config.get("headers")
        if isinstance(extra_headers, Mapping) and extra_headers:
            provider = WrappedHeadersProvider(provider, extra_headers)
        logger.info("auth_provider_loaded", extra={"auth_type": auth_type})
        return provider

    if auth_type == "custom":
        headers = config.get("headers")
        if not isinstance(headers, Mapping) or not headers:
            raise ValueError(
                "custom config requires non-empty 'headers' mapping. "
                'Example: {"type":"custom","headers":{"X-Tenant":"abc"}}'
            )
        provider = CustomProvider(CustomConfig(headers=dict(headers)))
        logger.info("auth_provider_loaded", extra={"auth_type": auth_type})
        return provider

    logger.error("auth_provider_unsupported_type", extra={
        "auth_type": auth_type,
        "supported_types": ["api_key", "basic", "bearer", "oauth2", "custom"]
    })
    raise ValueError(
        f"Unsupported auth 'type' {auth_type!r}. Supported: api_key, basic, bearer, oauth2, custom."
    )


__all__ = [
    "ApiKeyConfig",
    "ApiKeyProvider",
    "AuthProvider",
    "AuthType",
    "BasicConfig",
    "BasicProvider",
    "BearerConfig",
    "BearerProvider",
    "CustomConfig",
    "CustomProvider",
    "OAuth2Config",
    "OAuth2Provider",
    "load_auth_provider",
]
