"""Read a public web page so agents can work from the REAL site instead of guessing.

Safety: only http/https, public IPs only (blocks localhost / private networks / cloud metadata),
redirects are re-checked on every hop, size and time limits apply.
"""
import asyncio
import ipaddress
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

import httpx

MAX_BYTES = 1_500_000
MAX_CHARS = 6000
MAX_REDIRECTS = 3
MAX_URLS = 2
URL_RE = re.compile(r"https?://[^\s<>\"'`]+", re.IGNORECASE)
UA = "Mozilla/5.0 (compatible; CraftloopAI/1.0; +https://craftloop-ai.onrender.com)"


def extract_urls(text: str) -> list[str]:
    urls: list[str] = []
    for m in URL_RE.findall(text or ""):
        u = m.rstrip(".,;:!?)]}>")
        if u not in urls:
            urls.append(u)
    return urls[:MAX_URLS]


def _is_public_ip(ip: str) -> bool:
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return not (
        addr.is_private or addr.is_loopback or addr.is_link_local or addr.is_multicast
        or addr.is_reserved or addr.is_unspecified
    )


async def _assert_public(url: str) -> None:
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ValueError("only http/https links are allowed")
    host = parsed.hostname
    if not host:
        raise ValueError("invalid link")
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, parsed.port or (443 if parsed.scheme == "https" else 80), type=socket.SOCK_STREAM)
    if not infos:
        raise ValueError("domain not found")
    for info in infos:
        if not _is_public_ip(info[4][0]):
            raise ValueError("private or internal addresses are not allowed")


class _TextExtractor(HTMLParser):
    SKIP = {"script", "style", "noscript", "svg", "template", "iframe", "head"}
    BLOCK = {"p", "li", "h1", "h2", "h3", "h4", "div", "section", "article", "td", "th", "br"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.title = ""
        self.meta_desc = ""
        self.parts: list[str] = []
        self._skip_depth = 0
        self._in_title = False
        self._heading: str | None = None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "title":
            self._in_title = True
        if tag == "meta" and (a.get("name") or "").lower() in ("description", "og:description"):
            self.meta_desc = self.meta_desc or (a.get("content") or "").strip()
        if tag == "meta" and (a.get("property") or "").lower() == "og:description":
            self.meta_desc = self.meta_desc or (a.get("content") or "").strip()
        if tag in self.SKIP and tag != "head":
            self._skip_depth += 1
        if tag in ("h1", "h2", "h3"):
            self._heading = tag
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self._in_title = False
        if tag in self.SKIP and tag != "head" and self._skip_depth:
            self._skip_depth -= 1
        if tag in ("h1", "h2", "h3"):
            self._heading = None
        if tag in self.BLOCK:
            self.parts.append("\n")

    def handle_data(self, data):
        if self._in_title:
            self.title += data
            return
        if self._skip_depth:
            return
        text = re.sub(r"\s+", " ", data).strip()
        if not text:
            return
        if self._heading:
            text = f"{'#' * int(self._heading[1])} {text}"
        self.parts.append(text + " ")


def _html_to_text(html_text: str) -> str:
    p = _TextExtractor()
    try:
        p.feed(html_text)
    except Exception:
        pass
    body = "".join(p.parts)
    body = re.sub(r"[ \t]+\n", "\n", body)
    body = re.sub(r"\n{3,}", "\n\n", body).strip()
    # drop repeated lines (menus, footers)
    seen: set[str] = set()
    lines: list[str] = []
    for line in body.splitlines():
        key = line.strip().lower()
        if key and key in seen:
            continue
        seen.add(key)
        lines.append(line.strip())
    head = []
    if p.title.strip():
        head.append(f"Page title: {re.sub(chr(10), ' ', p.title).strip()}")
    if p.meta_desc:
        head.append(f"Meta description: {p.meta_desc}")
    return ("\n".join(head) + "\n\n" + "\n".join(lines)).strip()


async def fetch_page_text(url: str) -> str:
    """Returns readable text for the page, or a clear message that it could not be read."""
    try:
        current = url
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=False, headers={"User-Agent": UA}) as client:
            for _ in range(MAX_REDIRECTS + 1):
                await _assert_public(current)
                async with client.stream("GET", current) as res:
                    if res.status_code in (301, 302, 303, 307, 308) and res.headers.get("location"):
                        current = urljoin(current, res.headers["location"])
                        continue
                    res.raise_for_status()
                    ctype = (res.headers.get("content-type") or "").lower()
                    if ctype and not any(t in ctype for t in ("text/html", "text/plain", "application/xhtml")):
                        return f"[Could not read {url}: unsupported content type '{ctype}']"
                    chunks: list[bytes] = []
                    size = 0
                    async for chunk in res.aiter_bytes():
                        chunks.append(chunk)
                        size += len(chunk)
                        if size >= MAX_BYTES:
                            break
                    raw = b"".join(chunks)
                    encoding = res.encoding or "utf-8"
                    break
            else:
                return f"[Could not read {url}: too many redirects]"
        text = raw.decode(encoding, errors="replace")
        readable = _html_to_text(text) if "<" in text[:2000] else text
        if len(readable) < 80:
            return (
                f"[The page {url} loaded but has almost no readable text "
                "(it may be built with JavaScript). Do not guess its contents.]"
            )
        return readable[:MAX_CHARS]
    except Exception as exc:
        return f"[Could not read {url}: {exc}. Do not guess what this website says.]"
