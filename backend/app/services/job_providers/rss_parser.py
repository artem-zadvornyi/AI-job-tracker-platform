"""Minimal RSS 2.0 parser for job feeds."""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass


@dataclass(frozen=True)
class RssItem:
    title: str
    link: str
    description: str
    pub_date: str | None
    region: str | None
    category: str | None


def _local(tag: str) -> str:
    if "}" in tag:
        return tag.rsplit("}", 1)[-1]
    return tag


def _child_text(item: ET.Element, name: str) -> str | None:
    for child in item:
        if _local(child.tag) == name:
            text = (child.text or "").strip()
            if text:
                return text
    return None


def parse_rss_items(xml_text: str) -> list[RssItem]:
    root = ET.fromstring(xml_text)
    channel = root
    if _local(root.tag) != "channel":
        for child in root:
            if _local(child.tag) == "channel":
                channel = child
                break

    items: list[RssItem] = []
    for child in channel:
        if _local(child.tag) != "item":
            continue
        title = _child_text(child, "title") or ""
        link = _child_text(child, "link") or ""
        if not title or not link:
            continue
        description = _child_text(child, "description") or ""
        description = re.sub(r"<[^>]+>", " ", description)
        description = re.sub(r"\s+", " ", description).strip()
        items.append(
            RssItem(
                title=title,
                link=link,
                description=description,
                pub_date=_child_text(child, "pubDate"),
                region=_child_text(child, "region"),
                category=_child_text(child, "category"),
            )
        )
    return items
