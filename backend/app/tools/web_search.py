import re
import html
import httpx


async def search_web_snippets(query: str, max_results: int = 4) -> str:
    """Fetch live DuckDuckGo HTML search snippets without API keys or heavy dependencies."""
    url = "https://html.duckduckgo.com/html/"
    headers = {"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) CraftloopAI/1.0"}
    try:
        async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
            res = await client.post(url, data={"q": query}, headers=headers)
            res.raise_for_status()
            raw_html = res.text

        snippets = re.findall(r'class="result__snippet"[^>]*>(.*?)</a>', raw_html, flags=re.DOTALL)
        cleaned = []
        for s in snippets[:max_results]:
            text = re.sub(r"<[^>]+>", "", html.unescape(s)).strip()
            if text:
                cleaned.append(f"- {text}")

        return "\n".join(cleaned) if cleaned else "No live web snippets found; rely on domain expertise."
    except Exception as exc:
        return f"Web search unavailable ({exc}); rely on domain expertise."
