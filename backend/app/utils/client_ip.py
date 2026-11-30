"""Which address identifies a caller for rate limits and sign-in events.

Anyone can send an ``X-Forwarded-For``, ``X-Real-IP`` or ``CF-Connecting-IP`` header, and proxies usually *append* to
``X-Forwarded-For``, so its first entry is whatever the caller wrote. Trusting it lets a caller avoid the sign-in limits
by changing the header on every request. No header is therefore used unless ``CLIENT_IP_SOURCE`` names it:

* ``peer`` (default): the address of the direct connection. It cannot be forged, but behind a proxy it is the proxy's
  address, so all callers share one limit (stricter, never weaker).
* ``cf-connecting-ip``: only where every public request passes through Cloudflare, which sets this header itself.
* ``x-forwarded-for:N`` (N from 1 to 5): the N-th entry from the RIGHT, where N is the exact number of your own proxies
  that append to the header. For example, 1 for a single nginx using ``$proxy_add_x_forwarded_for``.

A missing, repeated or invalid header falls back to ``peer``. Start uvicorn with ``--no-proxy-headers``: otherwise it can
replace the connection address with a value from ``X-Forwarded-For`` before this code runs.
"""

from __future__ import annotations

import ipaddress
import re
from typing import Optional, Tuple

from fastapi import Request

PEER, CLOUDFLARE, FORWARDED = "peer", "cf-connecting-ip", "x-forwarded-for"
_FORWARDED_SOURCE = re.compile(r"x-forwarded-for:([1-5])")


def parse_source(raw: Optional[str]) -> Optional[Tuple[str, int]]:
    """``(source, hops)``, or None when the value is not supported."""
    value = (raw or PEER).strip().lower() or PEER
    if value in (PEER, CLOUDFLARE):
        return value, 0
    match = _FORWARDED_SOURCE.fullmatch(value)
    return (FORWARDED, int(match.group(1))) if match else None


def client_ip_source_error(raw: Optional[str]) -> Optional[str]:
    """Start-up problem for an unsupported setting (the value itself is not repeated)."""
    if parse_source(raw) is None:
        return "CLIENT_IP_SOURCE must be peer, cf-connecting-ip or x-forwarded-for:N (N from 1 to 5)."
    return None


def _valid_ip(value: str) -> Optional[str]:
    try:
        return str(ipaddress.ip_address(value.strip()))
    except ValueError:
        return None


def resolve_client_ip(request: Request, raw_source: Optional[str]) -> str:
    peer = request.client.host if request.client and request.client.host else "unknown"
    source, hops = parse_source(raw_source) or (PEER, 0)
    candidate = None
    if source == CLOUDFLARE:
        values = request.headers.getlist(CLOUDFLARE)
        candidate = _valid_ip(values[0]) if len(values) == 1 else None
    elif source == FORWARDED:
        entries = [e.strip() for line in request.headers.getlist(FORWARDED) for e in line.split(",")]
        candidate = _valid_ip(entries[-hops]) if len(entries) >= hops else None
    return candidate or peer


def get_client_ip(request: Request) -> str:
    from app.config.settings import settings
    return resolve_client_ip(request, settings.CLIENT_IP_SOURCE)
