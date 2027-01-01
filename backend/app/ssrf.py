"""SSRF guards for job URLs and outbound webhooks."""

from __future__ import annotations

import ipaddress
import socket
from urllib.parse import urlparse

BLOCKED_HOSTS = {
    "localhost",
    "localhost.localdomain",
    "metadata.google.internal",
    "metadata",
}

BLOCKED_NETWORKS = [
    ipaddress.ip_network("0.0.0.0/8"),
    ipaddress.ip_network("10.0.0.0/8"),
    ipaddress.ip_network("100.64.0.0/10"),
    ipaddress.ip_network("127.0.0.0/8"),
    ipaddress.ip_network("169.254.0.0/16"),
    ipaddress.ip_network("172.16.0.0/12"),
    ipaddress.ip_network("192.168.0.0/16"),
    ipaddress.ip_network("192.0.0.0/24"),
    ipaddress.ip_network("192.0.2.0/24"),
    ipaddress.ip_network("198.51.100.0/24"),
    ipaddress.ip_network("203.0.113.0/24"),
    ipaddress.ip_network("224.0.0.0/4"),
    ipaddress.ip_network("240.0.0.0/4"),
    ipaddress.ip_network("::1/128"),
    ipaddress.ip_network("fc00::/7"),
    ipaddress.ip_network("fe80::/10"),
    ipaddress.ip_network("ff00::/8"),
]


class SSRFError(ValueError):
    pass


def _is_blocked_ip(ip: ipaddress._BaseAddress) -> bool:
    if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_multicast or ip.is_reserved or ip.is_unspecified:
        return True
    for net in BLOCKED_NETWORKS:
        if ip in net:
            return True
    # Cloud metadata
    if str(ip) in {"169.254.169.254", "169.254.170.2"}:
        return True
    return False


def resolve_host(hostname: str) -> list[str]:
    try:
        infos = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise SSRFError(f"unable to resolve host: {hostname}") from exc
    addrs = []
    for info in infos:
        addr = info[4][0]
        if addr not in addrs:
            addrs.append(addr)
    if not addrs:
        raise SSRFError(f"no addresses for host: {hostname}")
    return addrs


def llm_test_allowlist() -> set[str]:
    """Hosts permitted only when LLM_TEST_ALLOWLIST is set. Empty means disabled."""
    import os

    raw = os.getenv("LLM_TEST_ALLOWLIST", "")
    return {item.strip().lower() for item in raw.split(",") if item.strip()}


def validate_llm_url(url: str) -> str:
    """Validate an LLM endpoint. A test allowlist may permit a local mock host."""
    parsed = urlparse((url or "").strip())
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    allowed = llm_test_allowlist()
    if allowed and host in allowed:
        if parsed.scheme.lower() not in {"https", "http"}:
            raise SSRFError("URL scheme not allowed")
        if parsed.username or parsed.password:
            raise SSRFError("URL credentials not allowed")
        for addr in resolve_host(host) if host else []:
            ip = ipaddress.ip_address(addr)
            if ip.is_link_local or str(ip) in {"169.254.169.254", "169.254.170.2"}:
                raise SSRFError("metadata IP blocked")
        return url
    return validate_public_url(url)


def validate_public_url(url: str, *, allowed_schemes: tuple[str, ...] = ("https", "http")) -> str:
    if not url or not isinstance(url, str):
        raise SSRFError("URL required")
    parsed = urlparse(url.strip())
    if parsed.scheme.lower() not in allowed_schemes:
        raise SSRFError("URL scheme not allowed")
    if parsed.username or parsed.password:
        raise SSRFError("URL credentials not allowed")
    host = (parsed.hostname or "").strip().lower().rstrip(".")
    if not host:
        raise SSRFError("URL host required")
    if host in BLOCKED_HOSTS or host.endswith(".localhost") or host.endswith(".local"):
        raise SSRFError("host not allowed")
    # Literal IPs
    try:
        ip = ipaddress.ip_address(host)
        if _is_blocked_ip(ip):
            raise SSRFError("private or metadata IP blocked")
        return url
    except ValueError:
        pass
    for addr in resolve_host(host):
        ip = ipaddress.ip_address(addr)
        if _is_blocked_ip(ip):
            raise SSRFError("resolved private or metadata IP blocked")
    return url


def hostname_allowed(url: str, allowlist: list[str]) -> bool:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    for domain in allowlist:
        d = domain.lower().lstrip(".")
        if host == d or host.endswith("." + d):
            return True
    return False
