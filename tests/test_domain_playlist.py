from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from iptv_source.config import (
    AppConfig,
    _normalize_udpxy_url,
    _read_udpxy_domain_url,
    _read_udpxy_url,
)
from iptv_source.fetcher import Channel
from iptv_source.playlist import build_m3u, rewrite_multicast_url
from iptv_source.server import _m3u_udpxy_url


class DomainPlaylistTest(unittest.TestCase):
    def test_full_domain_url_is_used_in_m3u(self) -> None:
        channels = [Channel("cctv1", "CCTV-1高清", "央视", "udp://@239.1.1.1:1234")]

        playlist = build_m3u(
            channels,
            udpxy_url="https://udpxy.example.com",
            deduplicate=False,
        )

        self.assertIn("https://udpxy.example.com/udp/239.1.1.1:1234", playlist)

    def test_domain_url_can_include_reverse_proxy_path(self) -> None:
        rewritten = rewrite_multicast_url(
            "rtp://239.1.1.2:5678",
            "https://example.com/iptv-proxy",
        )

        self.assertEqual(
            rewritten,
            "https://example.com/iptv-proxy/rtp/239.1.1.2:5678",
        )

    def test_domain_host_supports_https_scheme_and_port(self) -> None:
        env = {
            "IPTV_UDPXY_HOST": "udpxy.example.com",
            "IPTV_UDPXY_PORT": "443",
            "IPTV_UDPXY_SCHEME": "https",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(_read_udpxy_url(), "https://udpxy.example.com:443")

    def test_full_url_takes_precedence_over_split_domain_config(self) -> None:
        env = {
            "IPTV_UDPXY_URL": "https://public.example.com/udpxy/",
            "IPTV_UDPXY_HOST": "internal.example.com",
            "IPTV_UDPXY_PORT": "4022",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(_read_udpxy_url(), "https://public.example.com/udpxy")

    def test_domain_url_scheme_is_case_insensitive(self) -> None:
        self.assertEqual(
            _normalize_udpxy_url("HTTPS://udpxy.example.com/"),
            "https://udpxy.example.com",
        )

    def test_non_http_domain_url_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            _normalize_udpxy_url("ftp://udpxy.example.com")

    def test_ip_and_domain_urls_can_be_configured_together(self) -> None:
        env = {
            "IPTV_UDPXY_URL": "http://192.168.1.1:4022",
            "IPTV_UDPXY_DOMAIN_URL": "https://udpxy.example.com/live/",
        }
        with patch.dict(os.environ, env, clear=True):
            self.assertEqual(_read_udpxy_url(), "http://192.168.1.1:4022")
            self.assertEqual(
                _read_udpxy_domain_url(),
                "https://udpxy.example.com/live",
            )

    def test_ip_and_domain_variants_use_different_urls(self) -> None:
        config = AppConfig(
            udpxy_url="http://192.168.1.1:4022",
            udpxy_domain_url="https://udpxy.example.com",
        )

        self.assertEqual(
            _m3u_udpxy_url(config, "ip"),
            "http://192.168.1.1:4022",
        )
        self.assertEqual(
            _m3u_udpxy_url(config, "domain"),
            "https://udpxy.example.com",
        )

    def test_domain_variant_requires_domain_url(self) -> None:
        with self.assertRaisesRegex(ValueError, "IPTV_UDPXY_DOMAIN_URL"):
            _m3u_udpxy_url(AppConfig(), "domain")


if __name__ == "__main__":
    unittest.main()
