"""HTML metadata helpers: OpenGraph/Twitter tags, JSON-LD (schema.org) and image candidates."""
from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urljoin

from bs4 import BeautifulSoup


def soup_of(html: str) -> BeautifulSoup:
    try:
        return BeautifulSoup(html or "", "lxml")
    except Exception:
        return BeautifulSoup(html or "", "html.parser")


def meta_content(soup: BeautifulSoup, *names: str) -> str | None:
    for name in names:
        tag = soup.find("meta", attrs={"property": name}) or soup.find("meta", attrs={"name": name})
        if tag and tag.get("content"):
            return str(tag["content"]).strip()
    return None


def meta_all(soup: BeautifulSoup, name: str) -> list[str]:
    out = []
    for tag in soup.find_all("meta", attrs={"property": name}) + soup.find_all("meta", attrs={"name": name}):
        if tag.get("content"):
            out.append(str(tag["content"]).strip())
    return out


def _int(v: Any) -> int | None:
    try:
        return int(str(v).strip().replace("px", ""))
    except (TypeError, ValueError):
        return None


def jsonld_objects(soup: BeautifulSoup) -> list[dict]:
    """All JSON-LD objects on the page, with @graph and list wrappers flattened."""
    out: list[dict] = []

    def walk(node: Any) -> None:
        if isinstance(node, list):
            for n in node:
                walk(n)
        elif isinstance(node, dict):
            if "@graph" in node:
                walk(node["@graph"])
            out.append(node)

    for tag in soup.find_all("script", attrs={"type": re.compile(r"ld\+json", re.I)}):
        raw = tag.string or tag.get_text() or ""
        raw = raw.strip()
        if not raw:
            continue
        try:
            walk(json.loads(raw))
        except json.JSONDecodeError:
            try:  # some sites emit trailing commas / control chars
                walk(json.loads(re.sub(r",\s*([}\]])", r"\1", raw.replace("\n", " "))))
            except Exception:
                continue
    return out


def ld_types(obj: dict) -> set[str]:
    t = obj.get("@type")
    if isinstance(t, list):
        return {str(x).lower() for x in t}
    return {str(t).lower()} if t else set()


def ld_images(obj: dict) -> list[str]:
    img = obj.get("image")
    urls: list[str] = []
    if isinstance(img, str):
        urls.append(img)
    elif isinstance(img, dict):
        u = img.get("url") or img.get("contentUrl")
        if u:
            urls.append(str(u))
    elif isinstance(img, list):
        for i in img:
            if isinstance(i, str):
                urls.append(i)
            elif isinstance(i, dict) and (i.get("url") or i.get("contentUrl")):
                urls.append(str(i.get("url") or i.get("contentUrl")))
    return urls


def og_image_candidates(soup: BeautifulSoup) -> list[tuple[str, int | None, int | None]]:
    out = []
    w = _int(meta_content(soup, "og:image:width"))
    h = _int(meta_content(soup, "og:image:height"))
    for u in meta_all(soup, "og:image") + meta_all(soup, "og:image:secure_url"):
        out.append((u, w, h))
    for u in meta_all(soup, "twitter:image") + meta_all(soup, "twitter:image:src"):
        out.append((u, None, None))
    return out


def content_container(soup: BeautifulSoup):
    for sel in ["article", "[itemprop=articleBody]", ".entry-content", ".post-content", ".article-content",
                ".detail__body-text", ".read__content", ".content-detail", "main"]:
        node = soup.select_one(sel)
        if node is not None:
            return node
    return soup.body or soup


def inline_images(node, base_url: str, limit: int = 12) -> list[tuple[str, int | None, int | None, str]]:
    """(url, width, height, alt) for <img> tags inside a container, picking the largest srcset entry."""
    out = []
    for img in node.find_all("img"):
        src = None
        srcset = img.get("srcset") or img.get("data-srcset")
        if srcset:
            best, best_w = None, -1
            for part in str(srcset).split(","):
                bits = part.strip().split()
                if not bits:
                    continue
                wv = _int(bits[1][:-1]) if len(bits) > 1 and bits[1].endswith("w") else 0
                if (wv or 0) > best_w:
                    best, best_w = bits[0], wv or 0
            src = best
        src = src or img.get("data-src") or img.get("data-lazy-src") or img.get("data-original") or img.get("src")
        if not src or str(src).startswith("data:"):
            continue
        out.append((urljoin(base_url, str(src)), _int(img.get("width")), _int(img.get("height")), str(img.get("alt") or "")))
        if len(out) >= limit:
            break
    return out


def published_time(soup: BeautifulSoup, ld: list[dict]) -> str | None:
    v = meta_content(soup, "article:published_time", "og:published_time", "datePublished", "pubdate",
                     "publishdate", "parsely-pub-date", "dc.date")
    if v:
        return v
    for obj in ld:
        if obj.get("datePublished"):
            return str(obj["datePublished"])
    t = soup.find("time", attrs={"datetime": True})
    return str(t["datetime"]) if t else None
