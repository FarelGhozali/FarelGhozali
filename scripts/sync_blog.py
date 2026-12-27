#!/usr/bin/env python3
"""Sync latest RSS posts into README.md in editorial format."""

from __future__ import annotations

import email.utils
import html
import os
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path

START_MARKER = "<!-- BLOG-POST-LIST:START -->"
END_MARKER = "<!-- BLOG-POST-LIST:END -->"


def clean_text(raw: str | None) -> str:
    if not raw:
        return ""
    text = html.unescape(raw)
    text = re.sub(r"<[^>]+>", " ", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def truncate(text: str, limit: int = 165) -> str:
    if len(text) <= limit:
        return text
    cut = text[: limit - 1].rsplit(" ", 1)[0].rstrip(" ,;:-")
    return f"{cut}…"


def parse_date(raw: str | None) -> str:
    if not raw:
        return ""
    raw = raw.strip()
    try:
        dt = email.utils.parsedate_to_datetime(raw)
        return dt.strftime("%Y-%m-%d")
    except Exception:
        pass
    try:
        dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
        return dt.strftime("%Y-%m-%d")
    except Exception:
        return raw[:10]


def escape_md_title(title: str) -> str:
    return title.replace("[", "\\[").replace("]", "\\]")


def fetch_posts(feed_url: str, max_posts: int) -> list[dict[str, str]]:
    req = urllib.request.Request(
        feed_url,
        headers={"User-Agent": "FarelGhozali-Profile-Sync/1.0"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        data = resp.read()

    root = ET.fromstring(data)
    posts: list[dict[str, str]] = []

    # RSS 2.0
    items = root.findall(".//item")
    if items:
        for item in items[:max_posts]:
            title = clean_text(item.findtext("title"))
            link = (item.findtext("link") or "").strip()
            date = parse_date(item.findtext("pubDate"))
            desc = truncate(clean_text(item.findtext("description")))
            if title and link:
                posts.append(
                    {"title": title, "link": link, "date": date, "desc": desc}
                )
        return posts

    # Atom fallback
    ns = {"atom": "http://www.w3.org/2005/Atom"}
    for entry in root.findall("atom:entry", ns)[:max_posts]:
        title = clean_text(entry.findtext("atom:title", namespaces=ns))
        link_el = entry.find("atom:link", ns)
        link = (link_el.attrib.get("href", "") if link_el is not None else "").strip()
        date = parse_date(
            entry.findtext("atom:published", namespaces=ns)
            or entry.findtext("atom:updated", namespaces=ns)
        )
        desc = truncate(
            clean_text(entry.findtext("atom:summary", namespaces=ns))
        )
        if title and link:
            posts.append(
                {"title": title, "link": link, "date": date, "desc": desc}
            )
    return posts


def render_editorial(posts: list[dict[str, str]]) -> str:
    blocks: list[str] = []
    for p in posts:
        title = escape_md_title(p["title"])
        header = f"**[{title}]({p['link']})**"
        if p["date"]:
            header += f" &nbsp;`{p['date']}`"
        if p["desc"]:
            desc = html.escape(p["desc"], quote=False)
            blocks.append(f"{header}<br>\n<sub>{desc}</sub>")
        else:
            blocks.append(header)
    return "\n\n".join(blocks)


def update_readme(readme_path: Path, rendered: str) -> bool:
    content = readme_path.read_text(encoding="utf-8")
    pattern = re.compile(
        re.escape(START_MARKER) + r".*?" + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(content):
        raise RuntimeError("BLOG-POST-LIST markers not found in README.md")

    replacement = f"{START_MARKER}\n{rendered}\n{END_MARKER}"
    updated = pattern.sub(lambda _: replacement, content, count=1)
    if updated == content:
        return False
    readme_path.write_text(updated, encoding="utf-8")
    return True


def main() -> int:
    feed_url = os.environ.get("RSS_FEED_URL", "").strip()
    if not feed_url:
        print("Error: RSS_FEED_URL environment variable is required.", file=sys.stderr)
        return 1
    max_posts = int(os.environ.get("MAX_POSTS", "5"))
    readme_path = Path(os.environ.get("README_PATH", "README.md"))

    posts = fetch_posts(feed_url, max_posts)
    if not posts:
        print("Warning: no posts found in feed; skipping README update.")
        return 0

    rendered = render_editorial(posts)
    changed = update_readme(readme_path, rendered)
    print(f"Synced {len(posts)} posts (changed={changed}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
