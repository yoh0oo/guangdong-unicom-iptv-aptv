from __future__ import annotations

import os
from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit


DEFAULT_ALL_CHANNELS_URL = (
    "http://120.87.12.38:8083/epg/api/custom/getAllChannel.json"
)
BATCH_PATH = "/EPG/interEpg/channellist/batch"


@dataclass(frozen=True)
class AppConfig:
    all_channels_url: str = DEFAULT_ALL_CHANNELS_URL
    token_url: str = ""
    batch_url: str = ""
    bind_host: str = "0.0.0.0"
    bind_port: int = 8088
    request_timeout: float = 10.0
    cache_ttl: int = 1800
    refresh_interval: int = 1800
    deduplicate_channels: bool = True
    udpxy_url: str | None = None
    base_txt_path: str | None = "base.txt"
    udpxy_domain_url: str | None = None

    @classmethod
    def from_env(cls) -> "AppConfig":
        return cls(
            all_channels_url=os.getenv("IPTV_ALL_CHANNELS_URL", DEFAULT_ALL_CHANNELS_URL),
            token_url=_read_token_url(),
            batch_url=_read_batch_url(),
            bind_host=os.getenv("IPTV_BIND_HOST", "0.0.0.0"),
            bind_port=int(os.getenv("IPTV_BIND_PORT", "8088")),
            request_timeout=float(os.getenv("IPTV_REQUEST_TIMEOUT", "10")),
            cache_ttl=int(os.getenv("IPTV_CACHE_TTL", "1800")),
            refresh_interval=int(os.getenv("IPTV_REFRESH_INTERVAL", "1800")),
            deduplicate_channels=_read_bool("IPTV_DEDUPLICATE_CHANNELS", True),
            udpxy_url=_read_udpxy_url(),
            udpxy_domain_url=_read_udpxy_domain_url(),
            base_txt_path=os.getenv("IPTV_BASE_TXT", "base.txt"),
        )


def _read_token_url() -> str:
    full_url = os.getenv("IPTV_TOKEN_URL")
    if full_url:
        return full_url.strip()

    raise ValueError("missing IPTV_TOKEN_URL. Set the complete token URL for this broadband line.")


def _read_batch_url() -> str:
    batch_url = os.getenv("IPTV_BATCH_URL")
    if batch_url:
        return batch_url.strip()
    return _join_url(_origin_from_url(_read_token_url()), BATCH_PATH)


def _origin_from_url(url: str) -> str:
    parsed = urlsplit(url)
    if not parsed.scheme or not parsed.netloc:
        raise ValueError(f"invalid IPTV_TOKEN_URL: {url}")
    return urlunsplit((parsed.scheme, parsed.netloc, "", "", ""))


def _join_url(base_url: str, path: str) -> str:
    return f"{base_url.rstrip('/')}/{path.lstrip('/')}"


def _read_udpxy_url() -> str | None:
    raw_url = os.getenv("IPTV_UDPXY_URL")
    if raw_url:
        return _normalize_udpxy_url(raw_url)

    host = os.getenv("IPTV_UDPXY_HOST")
    if not host:
        return None

    host = host.strip()
    if "://" in host:
        return _normalize_udpxy_url(host)

    scheme = os.getenv("IPTV_UDPXY_SCHEME", "http").strip().lower()
    if scheme not in {"http", "https"}:
        raise ValueError("IPTV_UDPXY_SCHEME must be http or https")

    port = os.getenv("IPTV_UDPXY_PORT", "4022")
    authority = _host_with_port(host, port)
    return _normalize_udpxy_url(f"{scheme}://{authority}")


def _read_udpxy_domain_url() -> str | None:
    raw_url = os.getenv("IPTV_UDPXY_DOMAIN_URL")
    if not raw_url:
        return None
    return _normalize_udpxy_url(raw_url, "IPTV_UDPXY_DOMAIN_URL")


def _normalize_udpxy_url(
    value: str,
    setting_name: str = "IPTV_UDPXY_URL",
) -> str:
    value = value.strip().rstrip("/")
    if "://" not in value:
        value = f"http://{value}"
    parsed = urlsplit(value)
    if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
        raise ValueError(f"invalid {setting_name}: {value}")
    try:
        parsed.port
    except ValueError as exc:
        raise ValueError(f"invalid {setting_name}: {value}") from exc
    if parsed.query or parsed.fragment:
        raise ValueError(f"{setting_name} must not contain a query string or fragment")
    return urlunsplit(
        (parsed.scheme.lower(), parsed.netloc, parsed.path, "", "")
    )


def _host_with_port(host: str, port: str) -> str:
    """Return a URL authority for an IPv4 address, IPv6 address, or domain."""
    if host.startswith("["):
        return host if "]:" in host else f"{host}:{port}"
    if host.count(":") > 1:
        return f"[{host}]:{port}"
    if ":" in host:
        return host
    return f"{host}:{port}"


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}
