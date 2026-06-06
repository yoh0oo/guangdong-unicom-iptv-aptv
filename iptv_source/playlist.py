from __future__ import annotations

import re
from collections import OrderedDict
from urllib.parse import urlsplit

from .fetcher import Channel


MULTICAST_SCHEMES = {"udp", "rtp", "igmp"}
QUALITY_KEYWORDS = ("8K", "4K", "超高清", "蓝光", "高清", "HD", "FHD", "UHD")
LOW_QUALITY_KEYWORDS = ("标清", "SD")


def build_txt(
    channels: list[Channel],
    udpxy_url: str | None = None,
    base_txt: str = "",
    deduplicate: bool = True,
) -> str:
    lines: list[str] = []
    if base_txt.strip():
        lines.extend(base_txt.rstrip("\n").splitlines())

    output_channels = deduplicate_channels(channels) if deduplicate else channels
    for group, group_channels in _group_channels(output_channels).items():
        lines.append(f"{group},#genre#")
        for channel in group_channels:
            url = rewrite_multicast_url(channel.url, udpxy_url)
            lines.append(f"{channel.name},{url}")

    return "\n".join(lines) + "\n"


def build_m3u(
    channels: list[Channel],
    udpxy_url: str | None = None,
    deduplicate: bool = True,
) -> str:
    lines = ["#EXTM3U"]
    output_channels = deduplicate_channels(channels) if deduplicate else channels
    for group_channels in _group_channels(output_channels).values():
        for channel in group_channels:
            url = rewrite_multicast_url(channel.url, udpxy_url)
            name = _escape_attr(channel.name)
            group = _escape_attr(channel.group)
            code = _escape_attr(channel.code)
            lines.append(f'#EXTINF:-1 tvg-id="{code}" tvg-name="{name}" group-title="{group}",{channel.name}')
            lines.append(url)
    return "\n".join(lines) + "\n"


def rewrite_multicast_url(stream_url: str, udpxy_url: str | None) -> str:
    if not udpxy_url:
        return stream_url

    normalized_stream_url = _first_stream_url(stream_url)
    parsed = urlsplit(normalized_stream_url)
    scheme = parsed.scheme.lower()
    if scheme not in MULTICAST_SCHEMES:
        return stream_url

    host_port = parsed.netloc or parsed.path
    host_port = host_port.lstrip("@/")
    if not host_port:
        return stream_url

    path_scheme = "udp" if scheme in {"udp", "igmp"} else "rtp"
    return f"{udpxy_url.rstrip('/')}/{path_scheme}/{host_port}"


def _first_stream_url(stream_url: str) -> str:
    return stream_url.strip().split("|", 1)[0].strip()


def deduplicate_channels(channels: list[Channel]) -> list[Channel]:
    selected: OrderedDict[str, Channel] = OrderedDict()
    for channel in channels:
        key = _dedupe_key(channel.name)
        current = selected.get(key)
        if current is None:
            selected[key] = channel
            continue
        if _quality_score(channel.name) > _quality_score(current.name):
            selected[key] = channel
    return list(selected.values())


def _dedupe_key(channel_name: str) -> str:
    upper_name = channel_name.upper()
    cctv_match = re.search(r"CCTV[-\s]?(\d+\+?)", upper_name)
    if cctv_match:
        return f"cctv-{cctv_match.group(1)}"

    normalized = channel_name.upper()
    normalized = re.sub(r"[（(].*?[）)]", "", normalized)
    for label in QUALITY_KEYWORDS + LOW_QUALITY_KEYWORDS + ("测试",):
        normalized = normalized.replace(label.upper(), "")
    normalized = re.sub(r"[\s\-_/·.]+", "", normalized)
    return normalized


def _quality_score(channel_name: str) -> int:
    upper_name = channel_name.upper()
    score = 0
    if "8K" in upper_name:
        score += 500
    if "4K" in upper_name:
        score += 400
    if any(label in upper_name for label in ("超高清", "UHD")):
        score += 300
    if any(label in upper_name for label in ("高清", "HD", "FHD", "蓝光")):
        score += 200
    if any(label in upper_name for label in LOW_QUALITY_KEYWORDS):
        score -= 100
    if "测试" in channel_name:
        score -= 10
    return score


def _group_channels(channels: list[Channel]) -> OrderedDict[str, list[Channel]]:
    grouped: OrderedDict[str, list[Channel]] = OrderedDict()
    preferred_order = ("央视", "卫视", "广东", "其它")
    for group in preferred_order:
        group_items = [channel for channel in channels if channel.group == group]
        if group_items:
            grouped[group] = group_items
    for channel in channels:
        grouped.setdefault(channel.group, [])
        if channel not in grouped[channel.group]:
            grouped[channel.group].append(channel)
    return grouped


def _escape_attr(value: str) -> str:
    return value.replace("&", "&amp;").replace('"', "&quot;")
