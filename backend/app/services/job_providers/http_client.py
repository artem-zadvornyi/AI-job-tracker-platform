"""Shared HTTP helpers for job providers."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from dataclasses import dataclass

USER_AGENT = "AI-Job-Tracker/1.0"
REQUEST_TIMEOUT = 12


@dataclass(frozen=True)
class HttpResponse:
    status: int
    body: str


def fetch_http(url: str, *, timeout: int = REQUEST_TIMEOUT) -> HttpResponse:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "*/*"},
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return HttpResponse(
                status=response.status,
                body=response.read().decode("utf-8", errors="replace"),
            )
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace") if exc.fp else ""
        return HttpResponse(status=exc.code, body=body)


def fetch_text(url: str, *, timeout: int = REQUEST_TIMEOUT) -> str:
    response = fetch_http(url, timeout=timeout)
    if response.status >= 400:
        raise urllib.error.HTTPError(
            url, response.status, f"HTTP {response.status}", None, None
        )
    return response.body


def fetch_json(url: str, *, timeout: int = REQUEST_TIMEOUT) -> object:
    request = urllib.request.Request(
        url,
        headers={"User-Agent": USER_AGENT, "Accept": "application/json"},
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def post_json(
    url: str,
    payload: object,
    *,
    timeout: int = REQUEST_TIMEOUT,
) -> object:
    body = json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(
        url,
        data=body,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/json",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=timeout) as response:
        return json.loads(response.read().decode("utf-8"))


def is_blocked_html(text: str) -> bool:
    lowered = text.lower()
    return (
        "just a moment" in lowered
        or "captcha-delivery.com" in lowered
        or "enable javascript" in lowered
    )


def provider_error(source: str, exc: Exception) -> ValueError:
    return ValueError(f"{source} fetch failed: {exc}")
