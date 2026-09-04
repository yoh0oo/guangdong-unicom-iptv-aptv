from __future__ import annotations

import argparse
import json
import logging
import os
import threading
import time
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any
from urllib.parse import parse_qs, urlsplit

from .config import AppConfig
from .fetcher import Channel, IPTVClient
from .playlist import build_m3u, build_txt, rewrite_multicast_url


LOGGER = logging.getLogger("iptv_source")
IP_M3U_PATHS = {"/iptv.m3u", "/iptv-ip.m3u"}
DOMAIN_M3U_PATH = "/iptv-domain.m3u"


class PlaylistCache:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self._lock = threading.Lock()
        self._channels: list[Channel] | None = None
        self._fetched_at = 0.0

    def get_channels(self, refresh: bool = False) -> list[Channel]:
        now = time.time()
        with self._lock:
            expired = now - self._fetched_at > self.config.cache_ttl
            if refresh or self._channels is None or expired:
                LOGGER.info("refreshing IPTV channel cache")
                self._channels = IPTVClient(self.config).fetch_channels()
                self._fetched_at = now
            return list(self._channels)

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            return {
                "cached": self._channels is not None,
                "fetched_at": int(self._fetched_at) if self._fetched_at else None,
                "channel_count": len(self._channels or []),
                "cache_ttl": self.config.cache_ttl,
                "refresh_interval": self.config.refresh_interval,
                "deduplicate_channels": self.config.deduplicate_channels,
                "udpxy_url": self.config.udpxy_url,
                "udpxy_domain_url": self.config.udpxy_domain_url,
                "m3u_endpoints": {
                    "default": "/iptv.m3u",
                    "ip": "/iptv-ip.m3u",
                    "domain": (
                        DOMAIN_M3U_PATH if self.config.udpxy_domain_url else None
                    ),
                },
            }


def create_handler(config: AppConfig, cache: PlaylistCache) -> type[BaseHTTPRequestHandler]:
    class IPTVRequestHandler(BaseHTTPRequestHandler):
        server_version = "IPTVSource/0.1"

        def do_GET(self) -> None:
            self._handle_request()

        def do_POST(self) -> None:
            self._handle_request()

        def log_message(self, fmt: str, *args: Any) -> None:
            LOGGER.info("%s - %s", self.address_string(), fmt % args)

        def _handle_request(self) -> None:
            parsed = urlsplit(self.path)
            params = parse_qs(parsed.query)
            refresh = params.get("refresh", ["0"])[0] in {"1", "true", "yes"}
            m3u_variant = _m3u_variant_from_path(parsed.path)

            try:
                if parsed.path in {"/", "/health"}:
                    self._send_json({"ok": True, **cache.snapshot()})
                elif parsed.path == "/iptv.txt":
                    channels = cache.get_channels(refresh=refresh)
                    self._send_text(
                        build_txt(
                            channels,
                            config.udpxy_url,
                            _read_base_txt(config.base_txt_path),
                            config.deduplicate_channels,
                        ),
                        "text/plain; charset=utf-8",
                    )
                elif m3u_variant:
                    if m3u_variant == "domain" and not config.udpxy_domain_url:
                        self._send_json(
                            {"error": "IPTV_UDPXY_DOMAIN_URL is not configured"},
                            HTTPStatus.NOT_FOUND,
                        )
                        return
                    channels = cache.get_channels(refresh=refresh)
                    self._send_text(
                        build_m3u(
                            channels,
                            _m3u_udpxy_url(config, m3u_variant),
                            config.deduplicate_channels,
                        ),
                        "application/vnd.apple.mpegurl; charset=utf-8",
                    )
                elif parsed.path == "/raw.json":
                    channels = cache.get_channels(refresh=refresh)
                    self._send_json(
                        {
                            "channels": [
                                {
                                    "code": channel.code,
                                    "name": channel.name,
                                    "group": channel.group,
                                    "url": rewrite_multicast_url(channel.url, config.udpxy_url),
                                    "raw_url": channel.url,
                                }
                                for channel in channels
                            ]
                        }
                    )
                elif parsed.path == "/refresh" and self.command == "POST":
                    channels = cache.get_channels(refresh=True)
                    self._send_json({"ok": True, "channel_count": len(channels)})
                else:
                    self._send_json({"error": "not found"}, HTTPStatus.NOT_FOUND)
            except Exception as exc:  # noqa: BLE001 - keep service errors visible to clients.
                LOGGER.exception("request failed")
                self._send_json({"ok": False, "error": str(exc)}, HTTPStatus.INTERNAL_SERVER_ERROR)

        def _send_text(self, body: str, content_type: str) -> None:
            payload = body.encode("utf-8")
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def _send_json(self, data: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
            payload = json.dumps(data, ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(status)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

    return IPTVRequestHandler


def serve(config: AppConfig) -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cache = PlaylistCache(config)
    start_refresh_worker(cache, config.refresh_interval)
    handler = create_handler(config, cache)
    httpd = ThreadingHTTPServer((config.bind_host, config.bind_port), handler)
    LOGGER.info("serving IPTV playlist on http://%s:%s", config.bind_host, config.bind_port)
    LOGGER.info("default/IP m3u endpoints: /iptv.m3u, /iptv-ip.m3u")
    if config.udpxy_domain_url:
        LOGGER.info("domain m3u endpoint: %s", DOMAIN_M3U_PATH)
    httpd.serve_forever()


def start_refresh_worker(cache: PlaylistCache, refresh_interval: int) -> None:
    if refresh_interval <= 0:
        LOGGER.info("background refresh disabled")
        return

    def refresh_loop() -> None:
        while True:
            time.sleep(refresh_interval)
            try:
                channels = cache.get_channels(refresh=True)
                LOGGER.info("background refresh completed, channel_count=%s", len(channels))
            except Exception:
                LOGGER.exception("background refresh failed")

    worker = threading.Thread(target=refresh_loop, name="playlist-refresh", daemon=True)
    worker.start()
    LOGGER.info("background refresh interval: %s seconds", refresh_interval)


def render_once(
    config: AppConfig,
    output_format: str,
    m3u_variant: str = "default",
) -> str:
    channels = IPTVClient(config).fetch_channels()
    if output_format == "m3u":
        return build_m3u(
            channels,
            _m3u_udpxy_url(config, m3u_variant),
            config.deduplicate_channels,
        )
    return build_txt(
        channels,
        config.udpxy_url,
        _read_base_txt(config.base_txt_path),
        config.deduplicate_channels,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fetch IPTV sources and serve APTV playlists.")
    subparsers = parser.add_subparsers(dest="command")

    serve_parser = subparsers.add_parser("serve", help="start HTTP playlist service")
    serve_parser.add_argument("--host", default=None, help="bind host, default from IPTV_BIND_HOST")
    serve_parser.add_argument("--port", type=int, default=None, help="bind port, default from IPTV_BIND_PORT")

    once_parser = subparsers.add_parser("once", help="print a playlist once")
    once_parser.add_argument("--format", choices=("txt", "m3u"), default="m3u")
    once_parser.add_argument(
        "--variant",
        choices=("default", "ip", "domain"),
        default="default",
        help="M3U address variant; default and ip use IPTV_UDPXY_URL",
    )

    args = parser.parse_args(argv)
    config = AppConfig.from_env()

    if args.command == "once":
        print(render_once(config, args.format, args.variant), end="")
        return 0

    if args.command in {None, "serve"}:
        if getattr(args, "host", None):
            config = _replace_config(config, bind_host=args.host)
        if getattr(args, "port", None):
            config = _replace_config(config, bind_port=args.port)
        serve(config)
        return 0

    parser.print_help()
    return 2


def _read_base_txt(path: str | None) -> str:
    if not path:
        return ""
    try:
        with open(path, "r", encoding="utf-8") as file:
            return file.read()
    except FileNotFoundError:
        return ""


def _replace_config(config: AppConfig, **changes: Any) -> AppConfig:
    values = {
        "all_channels_url": config.all_channels_url,
        "token_url": config.token_url,
        "batch_url": config.batch_url,
        "bind_host": config.bind_host,
        "bind_port": config.bind_port,
        "request_timeout": config.request_timeout,
        "cache_ttl": config.cache_ttl,
        "refresh_interval": config.refresh_interval,
        "deduplicate_channels": config.deduplicate_channels,
        "udpxy_url": config.udpxy_url,
        "udpxy_domain_url": config.udpxy_domain_url,
        "base_txt_path": config.base_txt_path,
    }
    values.update(changes)
    return AppConfig(**values)


def _m3u_udpxy_url(config: AppConfig, variant: str) -> str | None:
    if variant in {"default", "ip"}:
        return config.udpxy_url
    if variant == "domain":
        if not config.udpxy_domain_url:
            raise ValueError("IPTV_UDPXY_DOMAIN_URL is not configured")
        return config.udpxy_domain_url
    raise ValueError(f"unknown M3U variant: {variant}")


def _m3u_variant_from_path(path: str) -> str | None:
    if path in IP_M3U_PATHS:
        return "ip"
    if path == DOMAIN_M3U_PATH:
        return "domain"
    return None


if __name__ == "__main__":
    raise SystemExit(main())
