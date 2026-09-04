from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

import requests

from .config import AppConfig


USER_AGENT = "okhttp/3.10.0"
MULTICAST_SCHEMES = {"udp", "rtp", "igmp"}
DEFAULT_STREAM_KEYS = (
    "timeshifturl",
    "timeshiftUrl",
    "playurl",
    "playUrl",
    "channelurl",
    "channelUrl",
    "liveurl",
    "liveUrl",
    "url",
)
MULTICAST_STREAM_KEYS = (
    "multicasturl",
    "multicastUrl",
    "udpurl",
    "udpUrl",
    "rtpurl",
    "rtpUrl",
    "channelurl",
    "channelUrl",
    "playurl",
    "playUrl",
    "timeshifturl",
    "timeshiftUrl",
    "liveurl",
    "liveUrl",
    "url",
)


@dataclass(frozen=True)
class Channel:
    code: str
    name: str
    group: str
    url: str


class IPTVFetchError(RuntimeError):
    pass


class IPTVClient:
    def __init__(self, config: AppConfig) -> None:
        self.config = config
        self.session = requests.Session()
        self.session.headers["User-Agent"] = USER_AGENT

    def fetch_channels(self) -> list[Channel]:
        all_channels_data = self._get_json(self.config.all_channels_url)
        raw_channels = all_channels_data.get("channels")
        if all_channels_data.get("status") != "200" or not isinstance(raw_channels, list):
            raise IPTVFetchError("failed to fetch a valid channel list")

        channel_meta = self._channel_meta_by_code(raw_channels)
        if not channel_meta:
            raise IPTVFetchError("channel list does not contain hwcode values")

        access_token = self._fetch_access_token()
        stream_data = self._fetch_stream_data(list(channel_meta.keys()), access_token)
        raw_streams = stream_data.get("channellist")
        if not isinstance(raw_streams, list) or not raw_streams:
            raise IPTVFetchError("stream response does not contain channellist")

        channels: list[Channel] = []
        for item in raw_streams:
            if not isinstance(item, dict):
                continue

            code = str(item.get("channelcode") or "")
            url = select_stream_url(
                item,
                prefer_multicast=bool(
                    self.config.udpxy_url or self.config.udpxy_domain_url
                ),
            )
            meta = channel_meta.get(code)
            if not code or not url or not meta:
                continue

            name = meta["name"]
            channels.append(
                Channel(
                    code=code,
                    name=name,
                    group=classify_group(name),
                    url=url,
                )
            )

        if not channels:
            raise IPTVFetchError("no playable channels were returned")
        return channels

    def _fetch_access_token(self) -> str:
        token_data = self._get_json(self.config.token_url)
        access_token = token_data.get("access_token")
        if not access_token:
            raise IPTVFetchError("failed to fetch access token")
        return str(access_token)

    def _fetch_stream_data(self, channel_codes: list[str], access_token: str) -> dict[str, Any]:
        headers = {
            "Authorization": access_token,
            "User-Agent": USER_AGENT,
            "Connection": "Keep-Alive",
            "Content-Type": "application/json;charset=utf-8",
        }
        response = self.session.post(
            self.config.batch_url,
            headers=headers,
            json={"channelcodes": ",".join(channel_codes)},
            timeout=self.config.request_timeout,
        )
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise IPTVFetchError("stream endpoint returned non-object JSON")
        return payload

    def _get_json(self, url: str) -> dict[str, Any]:
        response = self.session.get(url, timeout=self.config.request_timeout)
        response.raise_for_status()
        payload = response.json()
        if not isinstance(payload, dict):
            raise IPTVFetchError(f"{url} returned non-object JSON")
        return payload

    @staticmethod
    def _channel_meta_by_code(raw_channels: list[Any]) -> dict[str, dict[str, str]]:
        result: dict[str, dict[str, str]] = {}
        for channel in raw_channels:
            if not isinstance(channel, dict):
                continue
            params = channel.get("params")
            if not isinstance(params, dict):
                continue
            code = params.get("hwcode")
            title = channel.get("title")
            if code and title:
                result[str(code)] = {"name": str(title)}
        return result


def classify_group(channel_name: str) -> str:
    if "CCTV" in channel_name or "CGTN" in channel_name:
        return "央视"
    if any(label in channel_name for label in ("广东", "广州", "大湾区", "南方", "岭南")):
        return "广东"
    if "卫视" in channel_name:
        return "卫视"
    return "其它"


def select_stream_url(item: dict[str, Any], prefer_multicast: bool = False) -> str:
    keys = MULTICAST_STREAM_KEYS if prefer_multicast else DEFAULT_STREAM_KEYS
    candidates = [str(item.get(key) or "").strip() for key in keys]
    candidates = [url for url in candidates if url]

    if prefer_multicast:
        for url in candidates:
            if urlsplit(url).scheme.lower() in MULTICAST_SCHEMES:
                return url

    return candidates[0] if candidates else ""
