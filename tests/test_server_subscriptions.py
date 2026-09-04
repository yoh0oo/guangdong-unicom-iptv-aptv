from __future__ import annotations

import unittest
from http import HTTPStatus

from iptv_source.config import AppConfig
from iptv_source.fetcher import Channel
from iptv_source.server import create_handler


class StaticCache:
    def __init__(self, channels: list[Channel]) -> None:
        self.channels = channels

    def get_channels(self, refresh: bool = False) -> list[Channel]:
        return list(self.channels)

    def snapshot(self) -> dict[str, object]:
        return {"cached": True, "channel_count": len(self.channels)}


class MultipleSubscriptionEndpointTest(unittest.TestCase):
    def setUp(self) -> None:
        self.config = AppConfig(
            udpxy_url="http://192.168.1.1:4022",
            udpxy_domain_url="https://udpxy.example.com/proxy",
        )
        self.channels = [
            Channel("cctv1", "CCTV-1高清", "央视", "udp://@239.1.1.1:1234")
        ]

    def render_endpoint(self, path: str) -> str:
        cache = StaticCache(self.channels)
        handler_class = create_handler(self.config, cache)  # type: ignore[arg-type]
        request = object.__new__(handler_class)
        request.path = path
        request.command = "GET"
        responses: list[str] = []
        request._send_text = lambda body, content_type: responses.append(body)
        request._send_json = lambda data, status=HTTPStatus.OK: self.fail(
            f"unexpected JSON response: {status} {data}"
        )
        request._handle_request()
        self.assertEqual(len(responses), 1)
        return responses[0]

    def test_ip_and_domain_endpoints_generate_different_playback_urls(self) -> None:
        ip_playlist = self.render_endpoint("/iptv-ip.m3u")
        domain_playlist = self.render_endpoint("/iptv-domain.m3u")
        default_playlist = self.render_endpoint("/iptv.m3u")

        self.assertIn("http://192.168.1.1:4022/udp/239.1.1.1:1234", ip_playlist)
        self.assertIn(
            "https://udpxy.example.com/proxy/udp/239.1.1.1:1234",
            domain_playlist,
        )
        self.assertEqual(default_playlist, ip_playlist)


if __name__ == "__main__":
    unittest.main()
