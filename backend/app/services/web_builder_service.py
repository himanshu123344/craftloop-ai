import html as html_lib
import io
import re
import urllib.parse
import zipfile
from typing import Any, Dict, List, Optional
import httpx
from app.services.ollama_service import ollama_service


async def scrape_existing_website(url: str) -> Dict[str, Any]:
    clean_url = (url or "").strip()
    if not clean_url:
        return {}
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    try:
        async with httpx.AsyncClient(
            timeout=15.0,
            follow_redirects=True,
            headers={"User-Agent": "Mozilla/5.0 CraftloopArchitect/2.0"},
        ) as client:
            resp = await client.get(clean_url)
            resp.raise_for_status()
            raw_html = resp.text
    except Exception as exc:
        return {"source_url": clean_url, "error": str(exc)}

    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.DOTALL | re.I)

    title_m = re.search(r"<title[^>]*>(.*?)</title>", body, flags=re.DOTALL | re.I)
    title = html_lib.unescape(re.sub(r"\s+", " ", title_m.group(1))).strip() if title_m else ""

    desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', body, flags=re.I)
    meta_desc = html_lib.unescape(desc_m.group(1)).strip() if desc_m else ""

    headings: List[str] = []
    for h in re.findall(r"<h[1-3][^>]*>(.*?)</h[1-3]>", body, flags=re.DOTALL | re.I):
        txt = html_lib.unescape(re.sub(r"<[^>]+>", " ", h))
        txt = re.sub(r"\s+", " ", txt).strip()
        if 3 <= len(txt) <= 140 and txt not in headings:
            headings.append(txt)

    paragraphs: List[str] = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", body, flags=re.DOTALL | re.I):
        txt = html_lib.unescape(re.sub(r"<[^>]+>", " ", p))
        txt = re.sub(r"\s+", " ", txt).strip()
        if 20 <= len(txt) <= 320 and txt not in paragraphs:
            paragraphs.append(txt)

    images: List[str] = []
    for src in re.findall(r'<img[^>]+src=["\']([^"\']+)["\']', body, flags=re.I):
        if src.startswith("data:") or src.endswith(".svg"):
            continue
        abs_img = urllib.parse.urljoin(clean_url, src)
        if abs_img not in images:
            images.append(abs_img)

    return {
        "source_url": clean_url,
        "title": title,
        "meta_description": meta_desc,
        "headings": headings[:14],
        "paragraphs": paragraphs[:10],
        "images": images[:8],
    }


def _extract_full_html(raw: str) -> str:
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    fence = re.search(r"```(?:html)?\s*(<!DOCTYPE html.*</html>|<html.*</html>)\s*```", cleaned, flags=re.DOTALL | re.I)
    if fence:
        return fence.group(1).strip()
    doc = re.search(r"(<!DOCTYPE html.*</html>|<html.*</html>)", cleaned, flags=re.DOTALL | re.I)
    if doc:
        return doc.group(1).strip()
    return ""


def _split_bundle_from_html(full_html: str, brand_name: str, prompt: str) -> Dict[str, str]:
    styles = re.findall(r"<style[^>]*>(.*?)</style>", full_html, flags=re.DOTALL | re.I)
    css_code = "\n\n".join(s.strip() for s in styles if s.strip()) or "/* Tailwind CDN powered styles */\nhtml { scroll-behavior: smooth; }\n"

    scripts = [
        s.strip()
        for s in re.findall(r"<script(?![^>]*\bsrc=)[^>]*>(.*?)</script>", full_html, flags=re.DOTALL | re.I)
        if s.strip() and "tailwind.config" not in s
    ]
    js_code = "\n\n".join(scripts) or "// Interactive UI ready\n"

    clean_html = re.sub(r"<style[^>]*>.*?</style>", "", full_html, flags=re.DOTALL | re.I)
    clean_html = re.sub(
        r"<script(?![^>]*\bsrc=)[^>]*>(?:(?!</script>).)*?</script>",
        lambda m: m.group(0) if "tailwind.config" in m.group(0) else "",
        clean_html,
        flags=re.DOTALL | re.I,
    )
    if "</head>" in clean_html and 'href="style.css"' not in clean_html:
        clean_html = clean_html.replace("</head>", '  <link rel="stylesheet" href="style.css" />\n</head>')
    if "</body>" in clean_html and 'src="script.js"' not in clean_html:
        clean_html = clean_html.replace("</body>", '  <script src="script.js"></script>\n</body>')

    readme = f"# {brand_name}\n\nGenerated autonomously by **Craftloop AI Web Architect**.\n\n## Prompt\n{prompt[:500]}\n"
    return {
        "index.html": clean_html,
        "style.css": css_code,
        "script.js": js_code,
        "README.md": readme,
    }


def _rich_fallback_html(prompt: str, brand_name: str, accent: str, scraped: Dict[str, Any]) -> str:
    seed = re.sub(r"[^a-zA-Z0-9]", "", brand_name.lower()) or "craftloop"
    imgs = scraped.get("images") or [
        f"https://picsum.photos/seed/{seed}hero/1000/700",
        f"https://picsum.photos/seed/{seed}work1/800/560",
        f"https://picsum.photos/seed/{seed}work2/800/560",
    ]
    title = (scraped.get("headings") or [f"{brand_name} — Modern Digital Experience"])[0]
    desc = scraped.get("meta_description") or (scraped.get("paragraphs") or ["Designed with bespoke visual hierarchy, responsive components, and fast interactions."])[0]
    cards = scraped.get("headings")[1:5] if len(scraped.get("headings") or []) > 1 else [
        "Bespoke Visual Architecture",
        "Interactive User Experience",
        "High-Speed Performance",
        "Conversion-Driven Structure",
    ]
    return f"""<!DOCTYPE html>
<html lang="en" class="scroll-smooth">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html_lib.escape(brand_name)}</title>
  <script src="https://cdn.tailwindcss.com"></script>
  <script src="https://unpkg.com/lucide@latest"></script>
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <style>body {{ font-family: 'Plus Jakarta Sans', sans-serif; }}</style>
</head>
<body class="bg-slate-950 text-slate-100 antialiased">
  <header class="sticky top-0 z-30 border-b border-white/10 bg-slate-950/80 backdrop-blur-xl">
    <div class="mx-auto flex max-w-6xl items-center justify-between px-6 py-4">
      <a href="#" class="flex items-center gap-2.5 text-lg font-extrabold tracking-tight">
        <span class="grid h-9 w-9 place-items-center rounded-xl text-white" style="background:{accent}"><i data-lucide="sparkles" class="h-5 w-5"></i></span>
        <span>{html_lib.escape(brand_name)}</span>
      </a>
      <nav class="hidden items-center gap-7 text-sm font-medium text-slate-300 md:flex">
        <a href="#work" class="hover:text-white">Highlights</a>
        <a href="#gallery" class="hover:text-white">Showcase</a>
        <a href="#contact" class="rounded-xl px-4 py-2 font-semibold text-white" style="background:{accent}">Get Started</a>
      </nav>
    </div>
  </header>

  <section class="relative overflow-hidden py-20">
    <div class="mx-auto grid max-w-6xl items-center gap-12 px-6 lg:grid-cols-2">
      <div>
        <span class="inline-flex items-center gap-2 rounded-full border border-white/10 bg-white/5 px-3.5 py-1 text-xs font-semibold text-emerald-400">
          <i data-lucide="zap" class="h-3.5 w-3.5"></i> Tailored Web Architecture
        </span>
        <h1 class="mt-5 text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">{html_lib.escape(title)}</h1>
        <p class="mt-5 text-base leading-relaxed text-slate-400">{html_lib.escape(desc)}</p>
        <div class="mt-8 flex flex-wrap gap-3">
          <a href="#contact" class="rounded-xl px-6 py-3 text-sm font-bold text-white shadow-lg" style="background:{accent}">Launch Project</a>
          <a href="#gallery" class="rounded-xl border border-white/15 bg-white/5 px-6 py-3 text-sm font-bold hover:bg-white/10">Explore Gallery</a>
        </div>
      </div>
      <div class="rounded-2xl border border-white/10 bg-white/5 p-3 shadow-2xl">
        <img src="{imgs[0]}" alt="{html_lib.escape(brand_name)}" class="h-80 w-full rounded-xl object-cover" />
      </div>
    </div>
  </section>

  <section id="work" class="py-16">
    <div class="mx-auto max-w-6xl px-6">
      <div class="grid gap-6 sm:grid-cols-2 lg:grid-cols-4">
        {''.join(f'<div class="rounded-2xl border border-white/10 bg-white/[0.03] p-6"><i data-lucide="layers" class="mb-4 h-6 w-6 text-emerald-400"></i><h3 class="text-base font-bold">{html_lib.escape(c)}</h3><p class="mt-2 text-sm text-slate-400">Crafted specifically around your brief and conversion goals.</p></div>' for c in cards)}
      </div>
    </div>
  </section>

  <section id="gallery" class="py-16">
    <div class="mx-auto grid max-w-6xl gap-6 px-6 md:grid-cols-2">
      <img src="{imgs[1 % len(imgs)]}" alt="Preview 1" class="h-72 w-full rounded-2xl border border-white/10 object-cover" />
      <img src="{imgs[2 % len(imgs)]}" alt="Preview 2" class="h-72 w-full rounded-2xl border border-white/10 object-cover" />
    </div>
  </section>

  <section id="contact" class="py-20">
    <div class="mx-auto max-w-3xl rounded-3xl border border-white/10 bg-white/[0.04] p-8 text-center sm:p-12">
      <h2 class="text-3xl font-extrabold">Start Your Next Build</h2>
      <form id="leadForm" class="mt-6 flex flex-col gap-3 sm:flex-row">
        <input type="email" required placeholder="Enter your email" class="flex-1 rounded-xl border border-white/15 bg-slate-900 px-4 py-3 text-sm text-white outline-none" />
        <button type="submit" class="rounded-xl px-6 py-3 text-sm font-bold text-white" style="background:{accent}">Send Request</button>
      </form>
      <p id="msg" class="mt-3 text-xs font-semibold text-emerald-400"></p>
    </div>
  </section>

  <script>
    lucide.createIcons();
    document.getElementById('leadForm').addEventListener('submit', e => {{
      e.preventDefault();
      document.getElementById('msg').textContent = 'Received! We will reach out shortly.';
      e.target.reset();
    }});
  </script>
</body>
</html>"""


async def generate_website_project(
    prompt: str,
    brand_name: str = "Craftloop Digital",
    accent: str = "#10b981",
    source_url: Optional[str] = None,
) -> Dict[str, str]:
    scraped = await scrape_existing_website(source_url or "")
    seed = re.sub(r"[^a-zA-Z0-9]", "", brand_name.lower()) or "studio"

    scraped_context = ""
    if scraped.get("headings") or scraped.get("paragraphs"):
        scraped_context = (
            f"\nREFERENCE WEBSITE CONTENT FROM {scraped.get('source_url')} (USE THIS REAL CONTENT, HEADINGS & IMAGES):\n"
            f"Title: {scraped.get('title')}\n"
            f"Meta: {scraped.get('meta_description')}\n"
            f"Headings: {scraped.get('headings')}\n"
            f"Paragraphs: {scraped.get('paragraphs')}\n"
            f"Real Image URLs: {scraped.get('images')}\n"
        )

    system_prompt = (
        "You are an elite Frontend Design Engineer (like Claude Artifacts). "
        "Write a COMPLETE, standalone, responsive, visually stunning HTML5 document using Tailwind CSS CDN "
        "(<script src=\"https://cdn.tailwindcss.com\"></script>) and Lucide Icons (<script src=\"https://unpkg.com/lucide@latest\"></script> + lucide.createIcons()). "
        "Design a UNIQUE layout tailored specifically to the user's prompt—NEVER repeat generic boilerplate. "
        f"For realistic photography, use https://picsum.photos/seed/{seed}1/900/600, https://picsum.photos/seed/{seed}2/800/600, etc. (or Real Image URLs if provided). "
        "Include interactive JavaScript (mobile menu, tabs/filters/FAQ or form feedback) inside a <script> tag. "
        "Output ONLY the complete HTML code starting with <!DOCTYPE html> and ending with </html>. No markdown explanations."
    )

    user_prompt = (
        f"Brand / Site Name: {brand_name}\n"
        f"Primary Accent Color: {accent}\n"
        f"User Design & Layout Brief:\n{prompt}\n"
        f"{scraped_context}"
    )

    full_html = ""
    try:
        raw = await ollama_service.generate(
            prompt=user_prompt,
            system_prompt=system_prompt,
            max_tokens=3200,
        )
        full_html = _extract_full_html(raw)
    except Exception:
        full_html = ""

    if len(full_html) < 400:
        full_html = _rich_fallback_html(prompt, brand_name, accent, scraped)

    return _split_bundle_from_html(full_html, brand_name, prompt)


def build_zip_bytes(files: Dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, content in files.items():
            zf.writestr(filename, content)
    buf.seek(0)
    return buf.read()
