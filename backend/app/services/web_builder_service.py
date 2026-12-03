import html as html_lib
import io
import json
import re
import urllib.parse
import zipfile
from typing import Any, Dict, List, Optional
import httpx
from app.services.ollama_service import ollama_service


def _svg_data_uri(title: str, accent: str, secondary: str, variant: int = 1) -> str:
    safe_t = html_lib.escape((title or "Craftloop Build")[:36])
    svg = f"""<svg xmlns='http://www.w3.org/2000/svg' width='900' height='600' viewBox='0 0 900 600'>
  <defs>
    <linearGradient id='g{variant}' x1='0' y1='0' x2='1' y2='1'>
      <stop offset='0%' stop-color='{accent}' stop-opacity='0.28'/>
      <stop offset='100%' stop-color='{secondary}' stop-opacity='0.35'/>
    </linearGradient>
  </defs>
  <rect width='900' height='600' rx='24' fill='#0f172a'/>
  <rect width='900' height='600' rx='24' fill='url(#g{variant})'/>
  <circle cx='{180 + variant * 90}' cy='{160 + variant * 30}' r='140' fill='{accent}' fill-opacity='0.22'/>
  <circle cx='{720 - variant * 60}' cy='{440 - variant * 25}' r='170' fill='{secondary}' fill-opacity='0.22'/>
  <rect x='70' y='75' width='760' height='450' rx='18' fill='#ffffff' fill-opacity='0.06' stroke='#ffffff' stroke-opacity='0.18'/>
  <rect x='110' y='125' width='220' height='16' rx='8' fill='{accent}'/>
  <rect x='110' y='160' width='480' height='26' rx='10' fill='#ffffff' fill-opacity='0.88'/>
  <rect x='110' y='202' width='360' height='14' rx='7' fill='#ffffff' fill-opacity='0.45'/>
  <rect x='110' y='255' width='210' height='190' rx='14' fill='#ffffff' fill-opacity='0.08' stroke='#ffffff' stroke-opacity='0.15'/>
  <rect x='345' y='255' width='210' height='190' rx='14' fill='#ffffff' fill-opacity='0.08' stroke='#ffffff' stroke-opacity='0.15'/>
  <rect x='580' y='255' width='210' height='190' rx='14' fill='#ffffff' fill-opacity='0.08' stroke='#ffffff' stroke-opacity='0.15'/>
  <text x='110' y='495' fill='#f8fafc' font-family='system-ui,sans-serif' font-size='20' font-weight='700'>{safe_t}</text>
</svg>"""
    return "data:image/svg+xml;utf8," + urllib.parse.quote(svg)


async def scrape_existing_website(url: str) -> Dict[str, Any]:
    clean_url = (url or "").strip()
    if not clean_url:
        return {}
    if not clean_url.startswith(("http://", "https://")):
        clean_url = "https://" + clean_url

    try:
        async with httpx.AsyncClient(timeout=15.0, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0 CraftloopBot/1.0"}) as client:
            resp = await client.get(clean_url)
            resp.raise_for_status()
            raw_html = resp.text
    except Exception as exc:
        return {"source_url": clean_url, "error": str(exc)}

    # Strip scripts & styles
    body = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", raw_html, flags=re.DOTALL | re.I)

    title_m = re.search(r"<title[^>]*>(.*?)</title>", body, flags=re.DOTALL | re.I)
    title = html_lib.unescape(re.sub(r"\s+", " ", title_m.group(1))).strip() if title_m else ""

    desc_m = re.search(r'<meta[^>]+name=["\']description["\'][^>]+content=["\'](.*?)["\']', body, flags=re.I)
    if not desc_m:
        desc_m = re.search(r'<meta[^>]+content=["\'](.*?)["\'][^>]+name=["\']description["\']', body, flags=re.I)
    meta_desc = html_lib.unescape(desc_m.group(1)).strip() if desc_m else ""

    headings: List[str] = []
    for h in re.findall(r"<h[1-3][^>]*>(.*?)</h[1-3]>", body, flags=re.DOTALL | re.I):
        txt = html_lib.unescape(re.sub(r"<[^>]+>", " ", h))
        txt = re.sub(r"\s+", " ", txt).strip()
        if 3 <= len(txt) <= 120 and txt not in headings:
            headings.append(txt)

    paragraphs: List[str] = []
    for p in re.findall(r"<p[^>]*>(.*?)</p>", body, flags=re.DOTALL | re.I):
        txt = html_lib.unescape(re.sub(r"<[^>]+>", " ", p))
        txt = re.sub(r"\s+", " ", txt).strip()
        if 25 <= len(txt) <= 280 and txt not in paragraphs:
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
        "headings": headings[:12],
        "paragraphs": paragraphs[:10],
        "images": images[:6],
    }


def _extract_json(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except Exception:
        return {}


def _detect_layout_modules(prompt: str, has_scraped: bool) -> List[str]:
    p = prompt.lower()
    if has_scraped:
        # Mirror scraped content structure dynamically
        modules = ["hero_split", "features_grid", "showcase_split", "testimonials", "cta_contact"]
    elif any(k in p for k in ("saas", "software", "app", "ai", "startup", "fintech")):
        modules = ["hero_centered", "stats_bar", "features_grid", "pricing_tiers", "faq_accordion", "cta_contact"]
    elif any(k in p for k in ("portfolio", "developer", "designer", "freelance", "resume")):
        modules = ["hero_split", "stats_bar", "projects_gallery", "skills_grid", "services_grid", "cta_contact"]
    elif any(k in p for k in ("ecommerce", "store", "shop", "product", "fashion", "restaurant", "cafe")):
        modules = ["hero_split", "projects_gallery", "showcase_split", "testimonials", "cta_contact"]
    else:
        modules = ["hero_centered", "features_grid", "showcase_split", "stats_bar", "cta_contact"]
    return modules


async def generate_website_project(
    prompt: str,
    brand_name: str = "Craftloop Digital",
    accent: str = "#10b981",
    source_url: Optional[str] = None,
) -> Dict[str, str]:
    scraped = await scrape_existing_website(source_url or "")
    is_dark = bool(re.search(r"\b(dark|obsidian|#0a0a0f|#09090b|night|cyber)\b", prompt, re.I))
    hexes = re.findall(r"#[0-9a-fA-F]{6}", prompt)
    primary = hexes[1] if len(hexes) > 1 and is_dark else (hexes[0] if hexes else accent)
    secondary = hexes[2] if len(hexes) > 2 else "#2563eb"

    effective_brand = (scraped.get("title", "").split("|")[0].split("-")[0].strip() if scraped.get("title") else "") or brand_name
    modules = _detect_layout_modules(prompt, bool(scraped.get("headings")))

    context_blob = ""
    if scraped.get("headings") or scraped.get("paragraphs"):
        context_blob = (
            f"\nEXISTING WEBSITE CONTENT FROM {scraped.get('source_url')} (USE THIS EXACT CONTENT & OFFERINGS):\n"
            f"Site Title: {scraped.get('title')}\n"
            f"Description: {scraped.get('meta_description')}\n"
            f"Headings: {json.dumps(scraped.get('headings', [])[:8])}\n"
            f"Paragraphs: {json.dumps(scraped.get('paragraphs', [])[:6])}\n"
        )

    plan: Dict[str, Any] = {}
    try:
        raw = await ollama_service.generate(
            prompt=(
                f"Brand: {effective_brand}\nUser Layout/Design Prompt: {prompt[:900]}\n"
                f"{context_blob}\n"
                "Return ONLY valid JSON with keys:\n"
                '"headline", "subheadline", "cta_text", '
                '"cards": [{"title": "...", "desc": "..."}] (4 items), '
                '"showcase_title", "showcase_desc", '
                '"stats": [{"value": "...", "label": "..."}] (3 items), '
                '"faq": [{"q": "...", "a": "..."}] (3 items).'
            ),
            system_prompt="You are a UI/UX Architect. If EXISTING WEBSITE CONTENT is given, preserve its real offerings and copy. Output strict JSON only.",
            max_tokens=650,
        )
        plan = _extract_json(raw)
    except Exception:
        plan = {}

    scraped_headings = scraped.get("headings") or []
    scraped_paras = scraped.get("paragraphs") or []

    headline = plan.get("headline") or (scraped_headings[0] if scraped_headings else f"{effective_brand} — Built for Modern Growth")
    subheadline = plan.get("subheadline") or scraped.get("meta_description") or (scraped_paras[0] if scraped_paras else "Tailored digital architecture, clean design systems, and conversion-focused user experiences.")
    cta_text = plan.get("cta_text") or "Get Started"

    raw_cards = plan.get("cards") if isinstance(plan.get("cards"), list) and len(plan["cards"]) >= 3 else []
    if not raw_cards:
        if len(scraped_headings) >= 3:
            raw_cards = [
                {"title": h, "desc": scraped_paras[i] if i < len(scraped_paras) else f"Core offering and solution for {h}."}
                for i, h in enumerate(scraped_headings[1:5])
            ]
        else:
            raw_cards = [
                {"title": "Strategic Architecture", "desc": "Structured around your exact user journey and conversion goals."},
                {"title": "Responsive Design System", "desc": "Pixel-sharp layouts across mobile, tablet, and desktop viewports."},
                {"title": "Fast Core Web Vitals", "desc": "Lightweight semantic HTML5, modern CSS Grid, and instant asset delivery."},
                {"title": "Seamless Integrations", "desc": "Ready for analytics, lead capture forms, and custom API workflows."},
            ]

    stats = plan.get("stats") if isinstance(plan.get("stats"), list) and len(plan["stats"]) >= 3 else [
        {"value": "99/100", "label": "Performance Score"},
        {"value": "3x", "label": "Faster Deployment"},
        {"value": "24/7", "label": "Production Uptime"},
    ]

    faqs = plan.get("faq") if isinstance(plan.get("faq"), list) and len(plan["faq"]) >= 2 else [
        {"q": f"How does {effective_brand} work?", "a": subheadline},
        {"q": "Is the website mobile-responsive and SEO-ready?", "a": "Yes, every layout is built with semantic HTML5, accessible contrast, and responsive CSS grids."},
        {"q": "Can I customize colors and sections?", "a": "All CSS variables and modular HTML sections can be edited directly in the exported ZIP."},
    ]

    # Reliable images: scraped site images first, paired with instant inline SVG art fallback so images NEVER break
    scraped_imgs = scraped.get("images") or []
    img_hero = scraped_imgs[0] if len(scraped_imgs) > 0 else _svg_data_uri(headline, primary, secondary, 1)
    img_show = scraped_imgs[1] if len(scraped_imgs) > 1 else _svg_data_uri(effective_brand, secondary, primary, 2)
    fallback_1 = _svg_data_uri(headline, primary, secondary, 1)
    fallback_2 = _svg_data_uri(effective_brand, secondary, primary, 2)

    svg_icons = [
        '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
        '<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 9h6v6H9z"/>',
        '<circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/>',
        '<path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/>',
    ]

    section_blocks: Dict[str, str] = {
        "hero_split": f"""
    <section class="hero">
      <div class="container hero-split">
        <div>
          <span class="pill">{html_lib.escape(scraped.get('source_url') or 'Custom Architecture')}</span>
          <h1>{html_lib.escape(headline)}</h1>
          <p class="lead">{html_lib.escape(subheadline)}</p>
          <div class="btn-row">
            <a href="#contact" class="btn-primary">{html_lib.escape(cta_text)}</a>
            <a href="#explore" class="btn-ghost">Explore Details</a>
          </div>
        </div>
        <div class="media-frame">
          <img src="{img_hero}" onerror="this.onerror=null;this.src='{fallback_1}';" alt="{html_lib.escape(effective_brand)}" />
        </div>
      </div>
    </section>""",
        "hero_centered": f"""
    <section class="hero hero-center">
      <div class="container">
        <span class="pill">{html_lib.escape(effective_brand)}</span>
        <h1>{html_lib.escape(headline)}</h1>
        <p class="lead" style="margin:0 auto;">{html_lib.escape(subheadline)}</p>
        <div class="btn-row" style="justify-content:center;">
          <a href="#contact" class="btn-primary">{html_lib.escape(cta_text)}</a>
          <a href="#explore" class="btn-ghost">Learn More</a>
        </div>
        <div class="media-frame" style="margin-top:36px;">
          <img src="{img_hero}" onerror="this.onerror=null;this.src='{fallback_1}';" alt="{html_lib.escape(effective_brand)}" />
        </div>
      </div>
    </section>""",
        "stats_bar": f"""
    <section class="stats-strip">
      <div class="container stats-row">
        {''.join(f'<div class="stat-item"><strong>{html_lib.escape(str(s.get("value","")))}</strong><span>{html_lib.escape(str(s.get("label","")))}</span></div>' for s in stats[:3])}
      </div>
    </section>""",
        "features_grid": f"""
    <section id="explore" class="section">
      <div class="container">
        <h2>Key Highlights &amp; Offerings</h2>
        <div class="cards-grid">
          {''.join(f'<article class="card"><div class="icon-badge"><svg width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">{svg_icons[i % 4]}</svg></div><h3>{html_lib.escape(str(c.get("title","")))}</h3><p>{html_lib.escape(str(c.get("desc","")))}</p></article>' for i, c in enumerate(raw_cards[:4]))}
        </div>
      </div>
    </section>""",
        "projects_gallery": f"""
    <section id="explore" class="section">
      <div class="container">
        <h2>Featured Showcase</h2>
        <div class="cards-grid">
          {''.join(f'<article class="card" style="padding:0;overflow:hidden;"><img src="{scraped_imgs[i] if i < len(scraped_imgs) else _svg_data_uri(str(c.get("title","Item")), primary, secondary, i+1)}" onerror="this.onerror=null;this.src=\'{fallback_2}\';" style="width:100%;height:180px;object-fit:cover;display:block;" alt="" /><div style="padding:20px;"><h3>{html_lib.escape(str(c.get("title","")))}</h3><p>{html_lib.escape(str(c.get("desc","")))}</p></div></article>' for i, c in enumerate(raw_cards[:3]))}
        </div>
      </div>
    </section>""",
        "skills_grid": f"""
    <section class="section">
      <div class="container">
        <h2>Core Capabilities</h2>
        <div class="cards-grid">
          {''.join(f'<div class="card"><div style="display:flex;justify-content:space-between;font-weight:700;margin-bottom:8px;"><span>{html_lib.escape(str(c.get("title","")))}</span><span>{95 - i*3}%</span></div><div style="height:8px;border-radius:99px;background:rgba(148,163,184,0.2);"><div style="height:100%;width:{95 - i*3}%;border-radius:99px;background:var(--grad);"></div></div></div>' for i, c in enumerate(raw_cards[:4]))}
        </div>
      </div>
    </section>""",
        "services_grid": f"""
    <section class="section">
      <div class="container">
        <h2>Services</h2>
        <div class="cards-grid">
          {''.join(f'<article class="card"><h3>{html_lib.escape(str(c.get("title","")))}</h3><p>{html_lib.escape(str(c.get("desc","")))}</p></article>' for c in raw_cards[:3])}
        </div>
      </div>
    </section>""",
        "showcase_split": f"""
    <section class="section">
      <div class="container hero-split">
        <div class="media-frame">
          <img src="{img_show}" onerror="this.onerror=null;this.src='{fallback_2}';" alt="Showcase" />
        </div>
        <div>
          <h2>{html_lib.escape(plan.get('showcase_title') or (scraped_headings[1] if len(scraped_headings) > 1 else f'Why Choose {effective_brand}'))}</h2>
          <p class="lead">{html_lib.escape(plan.get('showcase_desc') or (scraped_paras[1] if len(scraped_paras) > 1 else subheadline))}</p>
        </div>
      </div>
    </section>""",
        "pricing_tiers": f"""
    <section class="section">
      <div class="container">
        <h2>Flexible Plans</h2>
        <div class="cards-grid">
          <article class="card"><h3>Starter</h3><p style="font-size:26px;font-weight:800;margin:8px 0;">$49/mo</p><p>Essential tools and fast setup for growing teams.</p></article>
          <article class="card" style="border-color:var(--primary);"><h3>Growth Pro</h3><p style="font-size:26px;font-weight:800;margin:8px 0;">$129/mo</p><p>Full automation, priority support, and advanced analytics.</p></article>
          <article class="card"><h3>Enterprise</h3><p style="font-size:26px;font-weight:800;margin:8px 0;">Custom</p><p>Dedicated architecture, SLA guarantees, and white-label workflows.</p></article>
        </div>
      </div>
    </section>""",
        "testimonials": f"""
    <section class="section">
      <div class="container">
        <h2>Trusted by Clients</h2>
        <div class="cards-grid">
          <blockquote class="card" style="margin:0;"><p>"Working with {html_lib.escape(effective_brand)} transformed our online conversion rate within weeks."</p><footer style="margin-top:10px;font-weight:700;font-size:13px;">— Aarav Mehta, Founder</footer></blockquote>
          <blockquote class="card" style="margin:0;"><p>"Clean execution, fast turnaround, and attention to every visual detail."</p><footer style="margin-top:10px;font-weight:700;font-size:13px;">— Priya Nair, Product Lead</footer></blockquote>
        </div>
      </div>
    </section>""",
        "faq_accordion": f"""
    <section class="section">
      <div class="container">
        <h2>Frequently Asked Questions</h2>
        <div style="display:flex;flex-direction:column;gap:10px;">
          {''.join(f'<details class="card"><summary style="font-weight:700;cursor:pointer;">{html_lib.escape(str(f.get("q","")))}</summary><p style="margin-top:10px;">{html_lib.escape(str(f.get("a","")))}</p></details>' for f in faqs[:3])}
        </div>
      </div>
    </section>""",
        "cta_contact": f"""
    <section id="contact" class="section">
      <div class="container contact-panel">
        <div>
          <h2>Connect with {html_lib.escape(effective_brand)}</h2>
          <p class="lead">Have questions or ready to get started? Send us a message directly.</p>
        </div>
        <form id="contactForm" class="form-stack">
          <input type="text" placeholder="Your Name" required />
          <input type="email" placeholder="Email Address" required />
          <textarea rows="3" placeholder="How can we help?" required></textarea>
          <button type="submit" class="btn-primary">{html_lib.escape(cta_text)}</button>
          <p id="formMsg" style="margin:0;font-size:13px;font-weight:600;color:var(--primary);"></p>
        </form>
      </div>
    </section>""",
    }

    rendered_sections = "\n".join(section_blocks[m] for m in modules if m in section_blocks)

    bg = "#09090b" if is_dark else "#f8fafc"
    surface = "rgba(255,255,255,0.04)" if is_dark else "#ffffff"
    border = "rgba(255,255,255,0.1)" if is_dark else "#e2e8f0"
    text = "#f8fafc" if is_dark else "#0f172a"
    muted = "#94a3b8" if is_dark else "#475569"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{html_lib.escape(effective_brand)}</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <header class="navbar">
    <div class="container nav-inner">
      <a href="#" class="brand">
        <span class="brand-dot"><svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.5"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg></span>
        <span>{html_lib.escape(effective_brand)}</span>
      </a>
      <nav class="nav-links">
        <a href="#explore">Overview</a>
        <a href="#contact" class="btn-primary">{html_lib.escape(cta_text)}</a>
      </nav>
    </div>
  </header>
  <main>
{rendered_sections}
  </main>
  <footer class="footer">
    <div class="container"><span>© 2026 {html_lib.escape(effective_brand)}. All rights reserved.</span></div>
  </footer>
  <script src="script.js"></script>
</body>
</html>"""

    css = f""":root {{
  --bg: {bg};
  --surface: {surface};
  --border: {border};
  --text: {text};
  --muted: {muted};
  --primary: {primary};
  --grad: linear-gradient(135deg, {primary} 0%, {secondary} 100%);
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{ margin: 0; font-family: 'Plus Jakarta Sans', system-ui, sans-serif; background: var(--bg); color: var(--text); line-height: 1.6; }}
.container {{ max-width: 1120px; margin: 0 auto; padding: 0 24px; }}
.navbar {{ position: sticky; top: 0; z-index: 20; background: {'rgba(9,9,11,0.85)' if is_dark else 'rgba(255,255,255,0.9)'}; backdrop-filter: blur(14px); border-bottom: 1px solid var(--border); }}
.nav-inner {{ display: flex; align-items: center; justify-content: space-between; height: 68px; }}
.brand {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 17px; color: var(--text); text-decoration: none; }}
.brand-dot {{ width: 32px; height: 32px; border-radius: 9px; background: var(--grad); display: grid; place-items: center; }}
.nav-links {{ display: flex; align-items: center; gap: 20px; }}
.nav-links a {{ text-decoration: none; color: var(--muted); font-weight: 600; font-size: 14px; }}
.btn-primary {{ background: var(--grad); color: #fff !important; padding: 11px 20px; border-radius: 11px; font-weight: 700; font-size: 14px; text-decoration: none; border: none; cursor: pointer; display: inline-block; }}
.btn-ghost {{ background: var(--surface); color: var(--text); border: 1px solid var(--border); padding: 11px 20px; border-radius: 11px; font-weight: 700; font-size: 14px; text-decoration: none; }}
.hero {{ padding: 68px 0; }}
.hero-center {{ text-align: center; }}
.hero-split {{ display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 40px; align-items: center; }}
.pill {{ display: inline-block; padding: 5px 12px; border-radius: 999px; font-size: 12px; font-weight: 700; background: var(--surface); border: 1px solid var(--border); color: var(--primary); }}
h1 {{ font-size: 40px; line-height: 1.15; margin: 14px 0; letter-spacing: -0.02em; }}
h2 {{ font-size: 28px; margin: 0 0 22px; letter-spacing: -0.02em; }}
.lead {{ font-size: 16px; color: var(--muted); max-width: 560px; }}
.btn-row {{ display: flex; gap: 12px; margin-top: 24px; flex-wrap: wrap; }}
.media-frame img {{ width: 100%; border-radius: 18px; border: 1px solid var(--border); display: block; object-fit: cover; max-height: 440px; }}
.stats-strip {{ padding: 24px 0; border-top: 1px solid var(--border); border-bottom: 1px solid var(--border); background: var(--surface); }}
.stats-row {{ display: grid; grid-template-columns: repeat(3, 1fr); gap: 20px; text-align: center; }}
.stat-item strong {{ display: block; font-size: 28px; color: var(--primary); }}
.stat-item span {{ font-size: 13px; color: var(--muted); }}
.section {{ padding: 60px 0; }}
.cards-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(250px, 1fr)); gap: 18px; }}
.card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 22px; }}
.card h3 {{ margin: 0 0 8px; font-size: 17px; }}
.card p {{ margin: 0; font-size: 14px; color: var(--muted); }}
.icon-badge {{ width: 40px; height: 40px; border-radius: 10px; background: rgba(16,185,129,0.12); color: var(--primary); display: grid; place-items: center; margin-bottom: 12px; }}
.contact-panel {{ display: grid; grid-template-columns: 1fr 1fr; gap: 32px; background: var(--surface); border: 1px solid var(--border); border-radius: 20px; padding: 34px; }}
.form-stack {{ display: flex; flex-direction: column; gap: 12px; }}
.form-stack input, .form-stack textarea {{ width: 100%; padding: 12px; border-radius: 10px; border: 1px solid var(--border); background: var(--bg); color: var(--text); font-family: inherit; }}
.footer {{ border-top: 1px solid var(--border); padding: 24px 0; font-size: 13px; color: var(--muted); }}
@media (max-width: 820px) {{ .hero-split, .contact-panel, .stats-row {{ grid-template-columns: 1fr; }} h1 {{ font-size: 30px; }} }}"""

    js = """document.getElementById('contactForm')?.addEventListener('submit', function(e) {
  e.preventDefault();
  const msg = document.getElementById('formMsg');
  if (msg) msg.textContent = 'Submitted! We will connect with you shortly.';
  this.reset();
});"""

    readme = f"# {effective_brand}\n\nGenerated by Craftloop AI Dynamic Layout Architect.\n- Layout modules: {', '.join(modules)}\n- Source URL: {scraped.get('source_url') or 'Prompt-driven'}\n"
    return {"index.html": html, "style.css": css, "script.js": js, "README.md": readme}


def build_zip_bytes(files: Dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, content in files.items():
            zf.writestr(filename, content)
    buf.seek(0)
    return buf.read()
