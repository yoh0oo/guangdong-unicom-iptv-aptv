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

    port = os.getenv("IPTV_UDPXY_PORT", "4022")
    if ":" in host:
        return _normalize_udpxy_url(host)
    return _normalize_udpxy_url(f"{host}:{port}")


def _normalize_udpxy_url(value: str) -> str:
    value = value.strip().rstrip("/")
    if not value.startswith(("http://", "https://")):
        value = f"http://{value}"
    return value


def _read_bool(name: str, default: bool) -> bool:
    value = os.getenv(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}
