#!/usr/bin/env python3
# ruff: noqa: S101

from __future__ import annotations

import sys
from pathlib import Path

# Add examples lib to path for standalone tests
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "lib"))
import auth_providers


def test_api_key_provider_builds_headers() -> None:
    provider = auth_providers.ApiKeyProvider(
        auth_providers.ApiKeyConfig(
            header_name="X-API-Key",
            token="secret-token",  # noqa: S106
        )
    )
    args = provider.build_request_args()
    assert "headers" in args
    assert args["headers"]["X-API-Key"] == "secret-token"
    curl = provider.get_curl_args()
    assert curl[0] == "-H" and curl[1].startswith("X-API-Key: ")


def test_basic_provider_builds_auth_tuple() -> None:
    provider = auth_providers.BasicProvider(
        auth_providers.BasicConfig(username="u", password="p")  # noqa: S106
    )
    args = provider.build_request_args()
    assert "auth" in args and args["auth"] == ("u", "p")
    curl = provider.get_curl_args()
    assert curl[0] == "-u" and "u:" in curl[1]


def test_factory_loads_from_dict() -> None:
    # api_key
    ap = auth_providers.load_auth_provider({"type": "api_key", "header_name": "X", "token": "t"})
    assert isinstance(ap, auth_providers.ApiKeyProvider)

    # basic
    bp = auth_providers.load_auth_provider({"type": "basic", "username": "a", "password": "b"})
    assert isinstance(bp, auth_providers.BasicProvider)
