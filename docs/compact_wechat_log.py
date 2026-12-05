#!/usr/bin/env python3
"""Extract sender and readable content from the Moect WeChat archive.

Default: first two 80-message pages. Use --pages N or --all to expand scope.
Original archive files are read-only and are never modified.
"""
from __future__ import annotations
import argparse
import json
import re
from pathlib import Path
from typing import Any, Iterator

HERE = Path(__file__).resolve().parent
PAGE_SIZE = 80
DEFAULT_ARCHIVE = HERE / "wechat_log" / "精英鸭子_528005e5"
DEFAULT_OUTPUT = HERE / "wechat_log_compact.txt"


def read_chunk(path: Path) -> list[dict[str, Any]]:
    source = path.read_text(encoding="utf-8")
    start = source.find("[")
    if start < 0:
        raise ValueError(f"No JSON array found in {path}")
    rows, _ = json.JSONDecoder().raw_decode(source[start:])
    if not isinstance(rows, list):
        raise ValueError(f"Expected a JSON array in {path}")
    return rows


def messages(archive: Path, limit: int | None) -> Iterator[dict[str, Any]]:
    html = (archive / "index.html").read_text(encoding="utf-8")
    marker = "const manifest="
    start = html.find(marker)
    if start < 0:
        raise ValueError(f"Could not find archive manifest in {archive / 'index.html'}")
    manifest, _ = json.JSONDecoder().raw_decode(html[start + len(marker):])
    yielded = 0
    for chunk in manifest["chunks"]:
        for row in read_chunk(archive / chunk["file"]):
            if limit is not None and yielded >= limit:
                return
            yield row
            yielded += 1


def compact_content(message: dict[str, Any]) -> str:
    text = str(message.get("text") or "").strip()
    kind = str(message.get("kind") or "")
    if kind == "system" and "<sysmsg" in text:
        template_match = re.search(r"<template><!\[CDATA\[(.*?)\]\]></template>", text, re.S)
        if template_match:
            template = template_match.group(1)
            for link_name, link_body in re.findall(r'<link name="([^"]+)"[^>]*>(.*?)</link>', text, re.S):
                name_match = re.search(r"<nickname><!\[CDATA\[(.*?)\]\]></nickname>", link_body, re.S)
                if name_match:
                    template = template.replace(f"${link_name}$", name_match.group(1))
            text = template
        else:
            text = re.sub(r"<[^>]+>", " ", text)
            text = re.sub(r"\s+", " ", text).strip()
    quote = message.get("quote") or {}
    forward = message.get("forward") or {}
    extra = message.get("extra") or {}
    if quote.get("text"):
        quoted = f"回复 {quote.get('sender') or '未知发送人'}：{quote['text'].strip()}"
        text = f"{text}（{quoted}）" if text else quoted
    previews = forward.get("preview") or []
    if previews:
        forwarded = "；".join(
            f"{item.get('sender') or '未知发送人'}：{str(item.get('text') or '').strip()}"
            for item in previews if item.get("text")
        )
        if forwarded:
            text = f"{text}（转发：{forwarded}）" if text else f"转发：{forwarded}"
    if not text:
        text = str(extra.get("title") or extra.get("description") or "").strip()
    if not text:
        text = f"[{message.get('type_name') or kind or '非文本消息'}]"
    return text


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, default=DEFAULT_ARCHIVE)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    selection = parser.add_mutually_exclusive_group()
    selection.add_argument("--pages", type=int, default=2, help="number of 80-message pages (default: 2)")
    selection.add_argument("--all", action="store_true", help="extract the whole archive")
    args = parser.parse_args()
    if not args.all and args.pages < 1:
        parser.error("--pages must be at least 1")
    limit = None if args.all else args.pages * PAGE_SIZE
    lines = []
    for message in messages(args.archive, limit):
        sender = str(message.get("sender") or "未知发送人").strip()
        timestamp = str(message.get("time_str") or "").strip()
        content = compact_content(message)
        lines.append(f"[{timestamp}] {sender}：{content}" if timestamp else f"{sender}：{content}")
    args.output.write_text("\n".join(lines) + ("\n" if lines else ""), encoding="utf-8")
    print(f"Wrote {len(lines)} messages to {args.output}")


if __name__ == "__main__":
    main()
