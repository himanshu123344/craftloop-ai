import io
import json
import re
import zipfile
from typing import Dict, Any
from app.services.ollama_service import ollama_service


def _extract_json_block(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        raise ValueError("No JSON object returned by model")
    return json.loads(match.group(0))


def _fallback_site_bundle(prompt: str, brand_name: str, accent: str) -> Dict[str, str]:
    safe_brand = brand_name or "Craftloop Studio"
    safe_prompt = prompt.strip()
    keyword = re.sub(r"[^a-zA-Z0-9]+", ",", safe_prompt.lower()).strip(",")[:40] or "modern,technology,office"

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{safe_brand} — Official Website</title>
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <header class="navbar">
    <div class="container nav-inner">
      <a href="#" class="logo">
        <svg width="26" height="26" viewBox="0 0 24 24" fill="none" stroke="{accent}" stroke-width="2.4"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"></polygon></svg>
        <span>{safe_brand}</span>
      </a>
      <nav class="nav-links">
        <a href="#features">Features</a>
        <a href="#showcase">Showcase</a>
        <a href="#contact" class="btn-primary">Get Started</a>
      </nav>
    </div>
  </header>

  <main>
    <section class="hero">
      <div class="container hero-grid">
        <div>
          <span class="badge">AI-Generated Architecture</span>
          <h1>{safe_prompt}</h1>
          <p>Built automatically with responsive layout, custom vector icons, and curated visual assets tailored to your brief.</p>
          <div class="hero-actions">
            <a href="#contact" class="btn-primary">Launch Project</a>
            <a href="#features" class="btn-secondary">Explore Features</a>
          </div>
        </div>
        <div class="hero-media">
          <img src="https://loremflickr.com/900/650/{keyword}" alt="{safe_brand} Hero Visual" loading="lazy" />
        </div>
      </div>
    </section>

    <section id="features" class="features">
      <div class="container">
        <h2>Core Capabilities</h2>
        <div class="grid-3">
          <article class="card">
            <div class="icon-box">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="{accent}" stroke-width="2"><circle cx="12" cy="12" r="10"/><path d="M12 6v6l4 2"/></svg>
            </div>
            <h3>Fast Performance</h3>
            <p>Clean semantic HTML5, modern CSS grid architecture, and zero heavy runtime dependencies.</p>
          </article>
          <article class="card">
            <div class="icon-box">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="{accent}" stroke-width="2"><rect x="3" y="3" width="18" height="18" rx="3"/><path d="M9 9h6v6H9z"/></svg>
            </div>
            <h3>Custom Visuals &amp; Icons</h3>
            <p>Crisp inline SVG iconography and topic-matched imagery automatically paired to your prompt.</p>
          </article>
          <article class="card">
            <div class="icon-box">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="{accent}" stroke-width="2"><path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"/><polyline points="22 4 12 14.01 9 11.01"/></svg>
            </div>
            <h3>Conversion Focused</h3>
            <p>Clear visual hierarchy, responsive mobile navigation, and interactive lead capture form.</p>
          </article>
        </div>
      </div>
    </section>

    <section id="showcase" class="showcase">
      <div class="container showcase-grid">
        <img src="https://loremflickr.com/800/540/{keyword},design" alt="Showcase Preview" loading="lazy" />
        <div>
          <h2>Designed for Modern Teams</h2>
          <p>Every section is structured for clarity, fast load speeds, and effortless customization across desktop and mobile viewports.</p>
        </div>
      </div>
    </section>

    <section id="contact" class="cta">
      <div class="container cta-box">
        <h2>Ready to go live with {safe_brand}?</h2>
        <form id="leadForm" class="lead-form">
          <input type="email" placeholder="Enter your work email" required />
          <button type="submit" class="btn-primary">Request Access</button>
        </form>
        <p id="formMsg" class="form-msg"></p>
      </div>
    </section>
  </main>
  <script src="script.js"></script>
</body>
</html>"""

    css = f""":root {{
  --accent: {accent};
  --bg: #f8fafc;
  --surface: #ffffff;
  --text: #0f172a;
  --muted: #475569;
  --border: #e2e8f0;
}}
* {{ box-sizing: border-box; }}
body {{ margin: 0; font-family: 'Plus Jakarta Sans', system-ui, sans-serif; background: var(--bg); color: var(--text); line-height: 1.6; }}
.container {{ max-width: 1120px; margin: 0 auto; padding: 0 24px; }}
.navbar {{ background: rgba(255,255,255,0.9); backdrop-filter: blur(12px); border-bottom: 1px solid var(--border); position: sticky; top: 0; z-index: 20; }}
.nav-inner {{ display: flex; align-items: center; justify-content: space-between; height: 68px; }}
.logo {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 18px; color: var(--text); text-decoration: none; }}
.nav-links {{ display: flex; align-items: center; gap: 22px; }}
.nav-links a {{ text-decoration: none; color: var(--muted); font-weight: 600; font-size: 14px; }}
.btn-primary {{ background: var(--accent); color: #fff !important; padding: 11px 20px; border-radius: 10px; text-decoration: none; font-weight: 600; border: none; cursor: pointer; display: inline-block; }}
.btn-secondary {{ background: #fff; color: var(--text); border: 1px solid var(--border); padding: 11px 20px; border-radius: 10px; text-decoration: none; font-weight: 600; }}
.hero {{ padding: 72px 0; }}
.hero-grid {{ display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 40px; align-items: center; }}
.badge {{ display: inline-block; background: rgba(16,185,129,0.12); color: var(--accent); font-weight: 700; font-size: 12px; padding: 5px 12px; border-radius: 999px; }}
h1 {{ font-size: 40px; line-height: 1.15; margin: 14px 0; letter-spacing: -0.02em; }}
.hero-actions {{ display: flex; gap: 12px; margin-top: 24px; }}
.hero-media img, .showcase-grid img {{ width: 100%; border-radius: 18px; box-shadow: 0 20px 40px rgba(15,23,42,0.12); object-fit: cover; }}
.features {{ padding: 64px 0; }}
.grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap: 20px; margin-top: 24px; }}
.card {{ background: var(--surface); border: 1px solid var(--border); border-radius: 16px; padding: 24px; }}
.icon-box {{ width: 44px; height: 44px; border-radius: 12px; background: #f1f5f9; display: grid; place-items: center; margin-bottom: 14px; }}
.showcase {{ padding: 56px 0; }}
.showcase-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 36px; align-items: center; }}
.cta {{ padding: 64px 0 88px; }}
.cta-box {{ background: #fff; border: 1px solid var(--border); border-radius: 20px; padding: 44px; text-align: center; }}
.lead-form {{ display: flex; gap: 10px; justify-content: center; max-width: 460px; margin: 20px auto 0; }}
.lead-form input {{ flex: 1; padding: 12px 14px; border: 1px solid var(--border); border-radius: 10px; font-size: 14px; }}
.form-msg {{ color: var(--accent); font-weight: 600; font-size: 13px; margin-top: 10px; }}
@media (max-width: 820px) {{ .hero-grid, .showcase-grid {{ grid-template-columns: 1fr; }} h1 {{ font-size: 30px; }} }}"""

    js = """document.getElementById('leadForm')?.addEventListener('submit', function(e) {
  e.preventDefault();
  const msg = document.getElementById('formMsg');
  if (msg) msg.textContent = 'Thank you! Our team will reach out shortly.';
  this.reset();
});"""

    readme = f"# {safe_brand}\n\nGenerated by **Craftloop AI Autonomous Web Architect**.\n\n## Prompt\n{safe_prompt}\n\n## Files\n- `index.html`\n- `style.css`\n- `script.js`\n"
    return {"index.html": html, "style.css": css, "script.js": js, "README.md": readme}


async def generate_website_project(prompt: str, brand_name: str = "Craftloop Studio", accent: str = "#10b981") -> Dict[str, str]:
    keyword = re.sub(r"[^a-zA-Z0-9]+", ",", prompt.lower()).strip(",")[:35] or "modern,business"
    system_prompt = (
        "You are an expert Frontend Web Architect. Generate a complete, responsive website project "
        "matching the user's prompt. Include inline custom SVG icons and relevant topic images using "
        f"'https://loremflickr.com/900/600/{keyword}'. "
        "Respond ONLY with valid JSON containing keys: \"index.html\", \"style.css\", \"script.js\", \"README.md\". "
        "Link style.css and script.js in index.html."
    )
    try:
        raw = await ollama_service.generate(
            prompt=f"Brand Name: {brand_name}\nAccent Color: {accent}\nWebsite Request: {prompt}",
            system_prompt=system_prompt,
            max_tokens=1400,
        )
        parsed = _extract_json_block(raw)
        if all(k in parsed and isinstance(parsed[k], str) and len(parsed[k].strip()) > 20 for k in ("index.html", "style.css", "script.js")):
            parsed.setdefault("README.md", f"# {brand_name}\n\nGenerated by Craftloop AI for: {prompt}\n")
            return parsed
    except Exception:
        pass
    return _fallback_site_bundle(prompt, brand_name, accent)


def build_zip_bytes(files: Dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, content in files.items():
            zf.writestr(filename, content)
    buf.seek(0)
    return buf.read()
