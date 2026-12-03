import io
import json
import re
import zipfile
from typing import Dict, Any, List
from app.services.ollama_service import ollama_service


def _extract_json(raw: str) -> Dict[str, Any]:
    cleaned = re.sub(r"<think>.*?</think>", "", raw, flags=re.DOTALL).strip()
    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return {}
    try:
        return json.loads(match.group(0))
    except Exception:
        return {}


def _parse_prompt_specs(prompt: str, brand_name: str, accent: str) -> Dict[str, Any]:
    # Detect dark theme preference
    is_dark = bool(re.search(r"\b(dark|obsidian|#0a0a0f|#09090b|glassmorphism)\b", prompt, re.I))

    # Extract hex colors if user specified them
    hexes = re.findall(r"#[0-9a-fA-F]{6}", prompt)
    primary = hexes[1] if len(hexes) > 1 and is_dark else (hexes[0] if hexes else accent)
    secondary = hexes[2] if len(hexes) > 2 else "#8b5cf6"

    # Extract person/brand name if quoted or after Name:
    name_match = re.search(r'(?:Name\s*[:\-]\s*|for\s+["\'])([A-Z][a-zA-Z\s]{2,35})', prompt)
    owner_name = name_match.group(1).strip() if name_match else brand_name

    # Extract profession/role
    role_match = re.search(r'(?:Profession\s*[:\-]\s*|as\s+a\s+)([A-Za-z0-9\s/&\-]{4,45})', prompt)
    role_title = role_match.group(1).strip().rstrip('."\'') if role_match else "Full-Stack Web & WordPress Developer"

    # Detect skills mentioned in prompt
    known_skills = [
        ("HTML5 & CSS3", 95), ("JavaScript (ES6+)", 90), ("Tailwind CSS", 92),
        ("WordPress & Custom Themes", 96), ("Elementor & WPBakery", 94),
        ("WooCommerce & Shopify", 88), ("PHP & Laravel", 86), ("Python & FastAPI", 84),
        ("Speed & SEO Optimization", 91), ("Figma UI/UX", 85)
    ]
    matched_skills = [(s, p) for s, p in known_skills if any(w.lower() in prompt.lower() for w in s.split() if len(w) > 2)]
    if len(matched_skills) < 4:
        matched_skills = known_skills[:6]

    # Detect services mentioned in prompt
    known_services = [
        ("Website Design & UI/UX", "Modern, high-converting responsive interfaces crafted with clean visual hierarchy and glassmorphic precision."),
        ("Custom WordPress Development", "Bespoke WordPress themes, Gutenberg blocks, custom plugins, and scalable Elementor/WPBakery builds."),
        ("E-Commerce & WooCommerce", "High-speed online stores with seamless checkout flows, payment gateways, and conversion optimization."),
        ("Website Speed & SEO Optimization", "Core Web Vitals tuning, caching architecture, schema markup, and technical SEO for top rankings."),
        ("Full-Stack Laravel & API Systems", "Custom web applications, dashboards, and backend integrations built with PHP, Laravel, and Python."),
        ("Domain, Hosting & Maintenance", "Zero-downtime migrations, security hardening, malware protection, and ongoing care plans.")
    ]

    # Topic keywords for real images
    kw_match = re.findall(r"\b(portfolio|developer|agency|saas|fintech|fitness|ecommerce|restaurant|real estate|ai)\b", prompt, re.I)
    img_topic = ",".join(dict.fromkeys([k.lower() for k in kw_match[:3]])) or "web,developer,workspace"

    return {
        "is_dark": is_dark,
        "bg": "#0a0a0f" if is_dark else "#f8fafc",
        "surface": "rgba(255, 255, 255, 0.04)" if is_dark else "#ffffff",
        "surface_solid": "#12121a" if is_dark else "#ffffff",
        "border": "rgba(255, 255, 255, 0.09)" if is_dark else "#e2e8f0",
        "text": "#f8fafc" if is_dark else "#0f172a",
        "muted": "#94a3b8" if is_dark else "#475569",
        "primary": primary,
        "secondary": secondary,
        "owner_name": owner_name,
        "role_title": role_title,
        "skills": matched_skills[:8],
        "services": known_services,
        "img_topic": img_topic,
    }


async def generate_website_project(prompt: str, brand_name: str = "Craftloop Digital", accent: str = "#6366f1") -> Dict[str, str]:
    spec = _parse_prompt_specs(prompt, brand_name, accent)

    # Ask Ollama only for crisp copy JSON (fast & reliable on 1.7B models)
    ai_copy: Dict[str, Any] = {}
    try:
        raw = await ollama_service.generate(
            prompt=(
                f"Create concise portfolio website copy for {spec['owner_name']} ({spec['role_title']}). "
                f"User brief summary: {prompt[:600]}\n"
                'Return ONLY JSON with keys: "hero_headline", "hero_subheadline", "about_bio", '
                '"project1_title", "project1_desc", "project2_title", "project2_desc", "project3_title", "project3_desc".'
            ),
            system_prompt="You are an award-winning web copywriter. Output strict valid JSON only. Keep headlines punchy and short.",
            max_tokens=450,
        )
        ai_copy = _extract_json(raw)
    except Exception:
        ai_copy = {}

    hero_headline = ai_copy.get("hero_headline") or f"Hi, I'm {spec['owner_name']} — {spec['role_title']}"
    hero_sub = ai_copy.get("hero_subheadline") or "I craft ultra-fast, conversion-focused websites, custom WordPress architectures, and modern full-stack web experiences for ambitious brands."
    about_bio = ai_copy.get("about_bio") or f"With hands-on expertise across modern frontend engineering, custom WordPress development, and full-stack web systems, {spec['owner_name']} helps startups and agencies turn ideas into high-performing digital products."

    projects = [
        (
            ai_copy.get("project1_title") or "SaaS & Agency Growth Platform",
            ai_copy.get("project1_desc") or "Custom dark-mode SaaS web experience with interactive UI components, 99/100 PageSpeed score, and conversion-engineered funnel.",
            "WordPress • Tailwind • JS",
            f"https://loremflickr.com/800/520/{spec['img_topic']},code"
        ),
        (
            ai_copy.get("project2_title") or "High-Converting WooCommerce Storefront",
            ai_copy.get("project2_desc") or "Bespoke e-commerce architecture with instant AJAX filtering, streamlined checkout, and automated inventory sync.",
            "WooCommerce • PHP • CSS3",
            f"https://loremflickr.com/800/520/{spec['img_topic']},design"
        ),
        (
            ai_copy.get("project3_title") or "B2B Corporate & Consultancy Portal",
            ai_copy.get("project3_desc") or "Multi-page enterprise website featuring custom Gutenberg blocks, technical SEO schema, and CRM lead capture.",
            "Laravel • HTML5 • SEO",
            f"https://loremflickr.com/800/520/{spec['img_topic']},laptop"
        ),
    ]

    skills_html = "\n".join(
        f"""          <div class="skill-card reveal">
            <div class="skill-top"><span>{name}</span><span class="mono">{pct}%</span></div>
            <div class="skill-bar"><div class="skill-fill" style="width:{pct}%"></div></div>
          </div>"""
        for name, pct in spec["skills"]
    )

    service_icons = [
        '<path d="M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5"/>',
        '<polyline points="16 18 22 12 16 6"/><polyline points="8 6 2 12 8 18"/>',
        '<circle cx="9" cy="21" r="1"/><circle cx="20" cy="21" r="1"/><path d="M1 1h4l2.68 13.39a2 2 0 0 0 2 1.61h9.72a2 2 0 0 0 2-1.61L23 6H6"/>',
        '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
        '<rect x="2" y="3" width="20" height="14" rx="2"/><line x1="8" y1="21" x2="16" y2="21"/><line x1="12" y1="17" x2="12" y2="21"/>',
        '<path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z"/>',
    ]

    services_html = "\n".join(
        f"""          <article class="card reveal">
            <div class="icon-box">
              <svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">{service_icons[i % len(service_icons)]}</svg>
            </div>
            <h3>{title}</h3>
            <p>{desc}</p>
          </article>"""
        for i, (title, desc) in enumerate(spec["services"])
    )

    projects_html = "\n".join(
        f"""          <article class="project-card reveal">
            <div class="project-img">
              <img src="{img}" alt="{title}" loading="lazy" />
              <span class="tag-pill">{stack}</span>
            </div>
            <div class="project-body">
              <h3>{title}</h3>
              <p>{desc}</p>
              <a href="#contact" class="link-arrow">Request Similar Build →</a>
            </div>
          </article>"""
        for title, desc, stack, img in projects
    )

    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>{spec['owner_name']} | {spec['role_title']}</title>
  <meta name="description" content="{hero_sub}" />
  <link rel="preconnect" href="https://fonts.googleapis.com" />
  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin />
  <link href="https://fonts.googleapis.com/css2?family=Plus+Jakarta+Sans:wght@400;500;600;700;800&family=JetBrains+Mono:wght@500;600&display=swap" rel="stylesheet" />
  <link rel="stylesheet" href="style.css" />
</head>
<body>
  <div class="glow-orb orb-1" aria-hidden="true"></div>
  <div class="glow-orb orb-2" aria-hidden="true"></div>

  <!-- 01. Sticky Glass Navbar -->
  <header class="navbar">
    <div class="container nav-inner">
      <a href="#" class="logo">
        <span class="logo-mark">
          <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2.4"><polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/></svg>
        </span>
        <span>{spec['owner_name']}</span>
      </a>
      <nav class="nav-links" id="navMenu">
        <a href="#about">About</a>
        <a href="#skills">Skills</a>
        <a href="#services">Services</a>
        <a href="#projects">Projects</a>
        <a href="#process">Process</a>
        <a href="#contact" class="btn-primary">Hire Me</a>
      </nav>
      <button class="menu-toggle" id="menuToggle" aria-label="Toggle Menu">☰</button>
    </div>
  </header>

  <main>
    <!-- 02. Hero Section -->
    <section class="hero">
      <div class="container hero-grid">
        <div class="hero-copy">
          <span class="status-pill"><span class="dot"></span> Available for Freelance &amp; Full-Time Roles</span>
          <h1>{hero_headline}</h1>
          <p class="hero-sub">{hero_sub}</p>
          <div class="hero-cta">
            <a href="#projects" class="btn-primary">View My Work</a>
            <a href="#contact" class="btn-secondary">Let's Talk</a>
          </div>
          <div class="hero-stats">
            <div><strong>3+ Years</strong><span>Experience</span></div>
            <div><strong>30+</strong><span>Projects Delivered</span></div>
            <div><strong>100%</strong><span>Client Satisfaction</span></div>
          </div>
        </div>

        <div class="hero-visual">
          <div class="glass-showcase">
            <img src="https://loremflickr.com/900/650/{spec['img_topic']},setup" alt="{spec['owner_name']} Workspace" />
            <div class="floating-badge">
              <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2"><polyline points="20 6 9 17 4 12"/></svg>
              <span>99/100 Performance &amp; SEO Ready</span>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- 03. About Section -->
    <section id="about" class="section">
      <div class="container about-grid reveal">
        <div class="about-card">
          <span class="eyebrow">ABOUT ME</span>
          <h2>Engineering Fast, Scalable &amp; Visually Refined Websites</h2>
          <p>{about_bio}</p>
        </div>
        <div class="metrics-grid">
          <div class="metric-box"><h3>3+</h3><p>Years of Web Engineering</p></div>
          <div class="metric-box"><h3>30+</h3><p>Production Sites Launched</p></div>
          <div class="metric-box"><h3>&lt;1.2s</h3><p>Average Page Load Time</p></div>
          <div class="metric-box"><h3>24/7</h3><p>Support &amp; Maintenance</p></div>
        </div>
      </div>
    </section>

    <!-- 04. Technical Skills -->
    <section id="skills" class="section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">TECH STACK</span>
          <h2>Core Technologies &amp; Proficiency</h2>
        </div>
        <div class="skills-grid">
{skills_html}
        </div>
      </div>
    </section>

    <!-- 05. Services -->
    <section id="services" class="section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">SERVICES</span>
          <h2>End-to-End Web Development Solutions</h2>
        </div>
        <div class="grid-3">
{services_html}
        </div>
      </div>
    </section>

    <!-- 06. Featured Projects -->
    <section id="projects" class="section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">PORTFOLIO</span>
          <h2>Featured Client &amp; Agency Builds</h2>
        </div>
        <div class="grid-3">
{projects_html}
        </div>
      </div>
    </section>

    <!-- 07. Work Process -->
    <section id="process" class="section">
      <div class="container">
        <div class="section-head">
          <span class="eyebrow">WORKFLOW</span>
          <h2>5-Step Delivery Process</h2>
        </div>
        <div class="process-grid">
          <div class="step-card reveal"><span class="step-num">01</span><h3>Discovery</h3><p>Understanding goals, audience, and technical requirements.</p></div>
          <div class="step-card reveal"><span class="step-num">02</span><h3>Wireframe &amp; UI</h3><p>Crafting conversion-first layouts and responsive visual systems.</p></div>
          <div class="step-card reveal"><span class="step-num">03</span><h3>Development</h3><p>Clean semantic code, custom WordPress/full-stack architecture.</p></div>
          <div class="step-card reveal"><span class="step-num">04</span><h3>Speed &amp; QA</h3><p>Cross-device testing, Core Web Vitals, and technical SEO setup.</p></div>
          <div class="step-card reveal"><span class="step-num">05</span><h3>Launch</h3><p>Production deployment, SSL, analytics, and ongoing support.</p></div>
        </div>
      </div>
    </section>

    <!-- 08. Contact Section -->
    <section id="contact" class="section">
      <div class="container contact-box reveal">
        <div>
          <span class="eyebrow">START A PROJECT</span>
          <h2>Have a Project in Mind? Let's Build Something Amazing.</h2>
          <p>Send your requirements below or connect directly on WhatsApp for a fast project estimate.</p>
          <a href="https://wa.me/919999999999" target="_blank" rel="noopener" class="btn-secondary" style="margin-top:12px;">Chat on WhatsApp ↗</a>
        </div>
        <form id="contactForm" class="contact-form">
          <input type="text" placeholder="Your Full Name" required />
          <input type="email" placeholder="Work Email Address" required />
          <input type="text" placeholder="Project Type (e.g., Portfolio, WordPress, SaaS)" required />
          <textarea rows="3" placeholder="Tell me about your timeline and goals..." required></textarea>
          <button type="submit" class="btn-primary">Send Message</button>
          <p id="formFeedback" class="feedback-msg"></p>
        </form>
      </div>
    </section>
  </main>

  <footer class="footer">
    <div class="container footer-inner">
      <span>© 2026 {spec['owner_name']}. All rights reserved.</span>
      <div class="footer-links">
        <a href="#about">About</a>
        <a href="#services">Services</a>
        <a href="#projects">Projects</a>
        <a href="#contact">Contact</a>
      </div>
    </div>
  </footer>

  <script src="script.js"></script>
</body>
</html>"""

    css = f""":root {{
  --bg: {spec['bg']};
  --surface: {spec['surface']};
  --surface-solid: {spec['surface_solid']};
  --border: {spec['border']};
  --text: {spec['text']};
  --muted: {spec['muted']};
  --primary: {spec['primary']};
  --secondary: {spec['secondary']};
  --grad: linear-gradient(135deg, {spec['primary']} 0%, {spec['secondary']} 100%);
}}
* {{ box-sizing: border-box; }}
html {{ scroll-behavior: smooth; }}
body {{
  margin: 0;
  font-family: 'Plus Jakarta Sans', system-ui, sans-serif;
  background: var(--bg);
  color: var(--text);
  line-height: 1.6;
  overflow-x: hidden;
}}
.mono {{ font-family: 'JetBrains Mono', monospace; }}
.container {{ max-width: 1140px; margin: 0 auto; padding: 0 24px; }}

.glow-orb {{
  position: fixed;
  width: 440px;
  height: 440px;
  border-radius: 50%;
  filter: blur(110px);
  opacity: 0.22;
  pointer-events: none;
  z-index: 0;
}}
.orb-1 {{ top: -120px; left: -100px; background: var(--primary); }}
.orb-2 {{ bottom: -140px; right: -100px; background: var(--secondary); }}

.navbar {{
  position: sticky;
  top: 0;
  z-index: 30;
  background: {'rgba(10, 10, 15, 0.82)' if spec['is_dark'] else 'rgba(255, 255, 255, 0.88)'};
  backdrop-filter: blur(16px);
  border-bottom: 1px solid var(--border);
}}
.nav-inner {{ display: flex; align-items: center; justify-content: space-between; height: 70px; }}
.logo {{ display: flex; align-items: center; gap: 10px; font-weight: 800; font-size: 17px; color: var(--text); text-decoration: none; }}
.logo-mark {{ width: 34px; height: 34px; border-radius: 10px; background: var(--grad); display: grid; place-items: center; }}
.nav-links {{ display: flex; align-items: center; gap: 24px; }}
.nav-links a {{ color: var(--muted); text-decoration: none; font-size: 14px; font-weight: 600; transition: color 0.25s; }}
.nav-links a:hover {{ color: var(--text); }}
.menu-toggle {{ display: none; background: none; border: 1px solid var(--border); color: var(--text); padding: 6px 10px; border-radius: 8px; font-size: 18px; cursor: pointer; }}

.btn-primary {{
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--grad); color: #fff !important;
  padding: 12px 22px; border-radius: 12px; font-weight: 700; font-size: 14px;
  text-decoration: none; border: none; cursor: pointer;
  box-shadow: 0 10px 25px -6px rgba(99, 102, 241, 0.45);
  transition: transform 0.25s, box-shadow 0.25s;
}}
.btn-primary:hover {{ transform: translateY(-2px); }}
.btn-secondary {{
  display: inline-flex; align-items: center; justify-content: center;
  background: var(--surface); color: var(--text); border: 1px solid var(--border);
  padding: 12px 22px; border-radius: 12px; font-weight: 700; font-size: 14px; text-decoration: none;
  transition: border-color 0.25s, transform 0.25s;
}}
.btn-secondary:hover {{ border-color: var(--primary); transform: translateY(-2px); }}

.hero {{ position: relative; z-index: 1; padding: 80px 0 64px; }}
.hero-grid {{ display: grid; grid-template-columns: 1.15fr 0.85fr; gap: 44px; align-items: center; }}
.status-pill {{
  display: inline-flex; align-items: center; gap: 8px;
  padding: 6px 14px; border-radius: 999px; font-size: 12px; font-weight: 600;
  background: var(--surface); border: 1px solid var(--border); color: var(--text);
}}
.status-pill .dot {{ width: 8px; height: 8px; border-radius: 50%; background: #10b981; }}
h1 {{ font-size: 44px; line-height: 1.14; margin: 16px 0; letter-spacing: -0.025em; font-weight: 800; }}
.hero-sub {{ font-size: 16px; color: var(--muted); max-width: 560px; }}
.hero-cta {{ display: flex; gap: 14px; margin-top: 26px; flex-wrap: wrap; }}
.hero-stats {{ display: flex; gap: 32px; margin-top: 34px; padding-top: 24px; border-top: 1px solid var(--border); }}
.hero-stats strong {{ display: block; font-size: 22px; font-weight: 800; }}
.hero-stats span {{ font-size: 12.5px; color: var(--muted); }}

.glass-showcase {{
  position: relative;
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 22px;
  padding: 12px;
  backdrop-filter: blur(14px);
}}
.glass-showcase img {{ width: 100%; border-radius: 14px; display: block; object-fit: cover; }}
.floating-badge {{
  position: absolute; bottom: -16px; left: 20px;
  display: flex; align-items: center; gap: 8px;
  background: var(--surface-solid); border: 1px solid var(--border);
  padding: 10px 16px; border-radius: 12px; font-size: 12.5px; font-weight: 700;
  box-shadow: 0 14px 30px rgba(0,0,0,0.25);
}}

.section {{ position: relative; z-index: 1; padding: 68px 0; }}
.section-head {{ margin-bottom: 28px; }}
.eyebrow {{ font-family: 'JetBrains Mono', monospace; font-size: 11.5px; font-weight: 700; letter-spacing: 0.1em; color: var(--primary); }}
h2 {{ font-size: 30px; margin: 6px 0 0; letter-spacing: -0.02em; }}

.about-grid {{ display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 28px; align-items: center; }}
.about-card, .card, .metric-box, .skill-card, .step-card, .project-card, .contact-box {{
  background: var(--surface);
  border: 1px solid var(--border);
  border-radius: 18px;
  backdrop-filter: blur(12px);
}}
.about-card {{ padding: 30px; }}
.metrics-grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; }}
.metric-box {{ padding: 22px; }}
.metric-box h3 {{ margin: 0; font-size: 28px; color: var(--primary); }}
.metric-box p {{ margin: 4px 0 0; font-size: 13px; color: var(--muted); }}

.skills-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 14px; }}
.skill-card {{ padding: 18px; }}
.skill-top {{ display: flex; justify-content: space-between; font-size: 13.5px; font-weight: 700; margin-bottom: 10px; }}
.skill-bar {{ height: 7px; border-radius: 999px; background: rgba(148, 163, 184, 0.18); overflow: hidden; }}
.skill-fill {{ height: 100%; border-radius: 999px; background: var(--grad); }}

.grid-3 {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 20px; }}
.card {{ padding: 26px; transition: transform 0.3s, border-color 0.3s; }}
.card:hover, .project-card:hover {{ transform: translateY(-5px); border-color: var(--primary); }}
.icon-box {{
  width: 44px; height: 44px; border-radius: 12px;
  background: rgba(99, 102, 241, 0.14); color: var(--primary);
  display: grid; place-items: center; margin-bottom: 14px;
}}
.card h3 {{ margin: 0 0 8px; font-size: 17px; }}
.card p {{ margin: 0; font-size: 13.5px; color: var(--muted); }}

.project-card {{ overflow: hidden; transition: transform 0.3s, border-color 0.3s; }}
.project-img {{ position: relative; height: 195px; overflow: hidden; }}
.project-img img {{ width: 100%; height: 100%; object-fit: cover; }}
.tag-pill {{
  position: absolute; top: 12px; right: 12px;
  background: rgba(10, 10, 15, 0.78); color: #fff;
  font-family: 'JetBrains Mono', monospace; font-size: 11px;
  padding: 4px 10px; border-radius: 999px;
}}
.project-body {{ padding: 22px; }}
.project-body h3 {{ margin: 0 0 8px; font-size: 17px; }}
.project-body p {{ margin: 0 0 14px; font-size: 13.5px; color: var(--muted); }}
.link-arrow {{ color: var(--primary); font-weight: 700; font-size: 13.5px; text-decoration: none; }}

.process-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 14px; }}
.step-card {{ padding: 20px; }}
.step-num {{ font-family: 'JetBrains Mono', monospace; font-size: 12px; font-weight: 700; color: var(--primary); }}
.step-card h3 {{ margin: 8px 0 6px; font-size: 16px; }}
.step-card p {{ margin: 0; font-size: 13px; color: var(--muted); }}

.contact-box {{ display: grid; grid-template-columns: 1fr 1fr; gap: 32px; padding: 36px; }}
.contact-form {{ display: flex; flex-direction: column; gap: 12px; }}
.contact-form input, .contact-form textarea {{
  width: 100%; padding: 12px 14px; border-radius: 12px;
  background: {'rgba(255,255,255,0.04)' if spec['is_dark'] else '#f8fafc'};
  border: 1px solid var(--border); color: var(--text); font-family: inherit; font-size: 14px;
}}
.feedback-msg {{ margin: 0; font-size: 13px; font-weight: 600; color: #10b981; }}

.footer {{ border-top: 1px solid var(--border); padding: 28px 0; font-size: 13px; color: var(--muted); }}
.footer-inner {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 12px; }}
.footer-links {{ display: flex; gap: 18px; }}
.footer-links a {{ color: var(--muted); text-decoration: none; }}

.reveal {{ opacity: 0; transform: translateY(16px); transition: opacity 0.6s ease, transform 0.6s ease; }}
.reveal.is-visible {{ opacity: 1; transform: translateY(0); }}

@media (max-width: 860px) {{
  .hero-grid, .about-grid, .contact-box {{ grid-template-columns: 1fr; }}
  h1 {{ font-size: 32px; }}
  .nav-links {{ display: none; }}
  .nav-links.open {{ display: flex; flex-direction: column; position: absolute; top: 70px; left: 0; right: 0; background: var(--surface-solid); padding: 20px; border-bottom: 1px solid var(--border); }}
  .menu-toggle {{ display: block; }}
}}"""

    js = """document.getElementById('menuToggle')?.addEventListener('click', () => {
  document.getElementById('navMenu')?.classList.toggle('open');
});

const observer = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) entry.target.classList.add('is-visible');
  });
}, { threshold: 0.12 });

document.querySelectorAll('.reveal').forEach((el) => observer.observe(el));

document.getElementById('contactForm')?.addEventListener('submit', function(e) {
  e.preventDefault();
  const fb = document.getElementById('formFeedback');
  if (fb) fb.textContent = 'Message sent! Thank you for reaching out — I will reply within 24 hours.';
  this.reset();
});"""

    readme = f"# {spec['owner_name']} — {spec['role_title']}\n\nGenerated by **Craftloop AI Autonomous Web Architect**.\n\n## Included Sections\n- Sticky Glassmorphic Navbar + Mobile Drawer\n- Hero with Status Pill, Stats & Floating Performance Badge\n- About & Engineering Metrics\n- Technical Skills Progress Bars\n- Services Grid with Custom SVG Icons\n- Featured Projects Showcase\n- 5-Step Delivery Process\n- Interactive Contact Form + WhatsApp CTA\n"
    return {"index.html": html, "style.css": css, "script.js": js, "README.md": readme}


def build_zip_bytes(files: Dict[str, str]) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as zf:
        for filename, content in files.items():
            zf.writestr(filename, content)
    buf.seek(0)
    return buf.read()
