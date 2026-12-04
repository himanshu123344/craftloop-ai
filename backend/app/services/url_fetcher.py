import re
from html.parser import HTMLParser
import httpx


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip = False
        self.chunks: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self._skip = True

    def handle_endtag(self, tag: str) -> None:
        if tag in {"script", "style", "noscript", "svg", "nav", "footer"}:
            self._skip = False

    def handle_data(self, data: str) -> None:
        if not self._skip:
            cleaned = " ".join(data.split())
            if cleaned:
                self.chunks.append(cleaned)


async def fetch_url_context(text: str, max_chars: int = 2500) -> str:
    """Extracts first URL from text and returns verified webpage content."""
    match = re.search(r"https?://[^\s<>\"']+|www\.[^\s<>\"']+", text)
    if not match:
        return ""

    url = match.group(0).rstrip(".,);]")
    if url.startswith("www."):
        url = f"https://{url}"

    try:
        headers = {"User-Agent": "Mozilla/5.0 (compatible; CraftloopAI/1.0)"}
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            res = await client.get(url, headers=headers)
            res.raise_for_status()
            html = res.text

        title_match = re.search(r"<title[^>]*>(.*?)</title>", html, re.I | re.S)
        title = " ".join(title_match.group(1).split()) if title_match else ""

        desc_match = re.search(
            r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']',
            html,
            re.I | re.S,
        )
        desc = " ".join(desc_match.group(1).split()) if desc_match else ""

        parser = _TextExtractor()
        parser.feed(html)
        body_text = " ".join(parser.chunks)[:max_chars]

        return (
            f"\n\n[VERIFIED WEBSITE DATA FROM {url}]\n"
            f"Page Title: {title}\n"
            f"Meta Description: {desc}\n"
            f"Extracted Copy: {body_text}\n"
            f"[END VERIFIED WEBSITE DATA]\n"
        )
    except Exception as exc:
        return f"\n\n[URL FETCH NOTE: Could not load {url} ({exc}). Do NOT invent stats or quotes for this URL.]\n"
