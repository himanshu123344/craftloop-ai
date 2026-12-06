"""Small, dependency-free Markdown helpers.

- normalize_output(): turns Markdown pipe tables (which AI models love and clients hate) into bullet lists.
- render_markdown(): safe Markdown -> HTML for reports (everything is HTML-escaped first).
"""
import html
import re

_SEP_ROW = re.compile(r"^\s*\|?\s*:?-{2,}:?\s*(\|\s*:?-{2,}:?\s*)*\|?\s*$")


def _cells(line: str) -> list[str]:
    line = line.strip()
    if line.startswith("|"):
        line = line[1:]
    if line.endswith("|"):
        line = line[:-1]
    return [c.strip() for c in line.split("|")]


def _is_table_line(line: str) -> bool:
    s = line.strip()
    return s.startswith("|") and s.count("|") >= 2


def normalize_output(text: str) -> str:
    """Replace Markdown tables with bullet lists. Everything else is left untouched."""
    if not text or "|" not in text:
        return text
    lines = text.splitlines()
    out: list[str] = []
    i = 0
    while i < len(lines):
        if not _is_table_line(lines[i]):
            out.append(lines[i])
            i += 1
            continue
        block: list[str] = []
        while i < len(lines) and _is_table_line(lines[i]):
            block.append(lines[i])
            i += 1
        header: list[str] | None = None
        rows = block
        if len(block) >= 2 and _SEP_ROW.match(block[1]):
            header = _cells(block[0])
            rows = block[2:]
        elif block and _SEP_ROW.match(block[0]):
            rows = block[1:]
        for r in rows:
            if _SEP_ROW.match(r):
                continue
            cells = [c for c in _cells(r) if c != ""]
            if not cells:
                continue
            if header and len(header) == len(_cells(r)):
                all_cells = _cells(r)
                first = all_cells[0]
                rest = [f"{h}: {c}" for h, c in zip(header[1:], all_cells[1:]) if c]
                out.append(f"- {first}" + (" — " + "; ".join(rest) if rest else ""))
            else:
                out.append("- " + " — ".join(cells))
    return "\n".join(out)


# ---------------- HTML rendering ----------------
_INLINE_CODE = re.compile(r"`([^`]+)`")
_BOLD = re.compile(r"\*\*(.+?)\*\*")
_ITALIC = re.compile(r"(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])")
_LINK = re.compile(r"\[([^\]]+)\]\((https?://[^\s)]+)\)")


def _inline(s: str) -> str:
    s = html.escape(s, quote=False)
    s = _INLINE_CODE.sub(lambda m: f"<code>{m.group(1)}</code>", s)
    s = _BOLD.sub(r"<strong>\1</strong>", s)
    s = _ITALIC.sub(r"<em>\1</em>", s)
    s = _LINK.sub(lambda m: f'<a href="{html.escape(m.group(2), quote=True)}" target="_blank" rel="noopener noreferrer">{m.group(1)}</a>', s)
    return s


def image_html(prompt: str) -> str:
    """Safe <img> for an 'IMAGE: ...' line (generated on the fly by a free image service)."""
    import html as _h
    from urllib.parse import quote
    clean = re.sub(r"[*_`]", "", prompt).strip()
    url = "https://image.pollinations.ai/prompt/" + quote(clean[:300] + ", clean modern social media photo, no text") + "?width=768&height=768&nologo=true"
    return (f'<figure class="gen-img"><img src="{_h.escape(url, quote=True)}" alt="{_h.escape(clean[:120], quote=True)}" '
            f'loading="lazy" style="max-width:100%;border-radius:12px;"><figcaption>AI-generated visual idea</figcaption></figure>')


def render_markdown(text: str) -> str:
    text = normalize_output(text or "")
    out: list[str] = []
    para: list[str] = []
    list_tag: str | None = None

    def flush_para():
        if para:
            out.append("<p>" + "<br>".join(_inline(p) for p in para) + "</p>")
            para.clear()

    def close_list():
        nonlocal list_tag
        if list_tag:
            out.append(f"</{list_tag}>")
            list_tag = None

    for raw in text.splitlines():
        line = raw.rstrip()
        stripped = line.strip()
        if not stripped:
            flush_para(); close_list(); continue
        m = re.match(r"^[-*•\s]*\**image\**\s*:\**\s*(.{8,400})$", stripped, re.I)
        if m:
            flush_para(); close_list()
            out.append(image_html(m.group(1)))
            continue
        m = re.match(r"^(#{1,6})\s+(.*)$", stripped)
        if m:
            flush_para(); close_list()
            level = min(len(m.group(1)) + 1, 5)  # page already has an h1
            out.append(f"<h{level}>{_inline(m.group(2))}</h{level}>")
            continue
        if re.match(r"^(-{3,}|\*{3,}|_{3,})$", stripped):
            flush_para(); close_list(); out.append("<hr>"); continue
        m = re.match(r"^[-*•]\s+(.*)$", stripped)
        if m:
            flush_para()
            if list_tag != "ul":
                close_list(); out.append("<ul>"); list_tag = "ul"
            out.append(f"<li>{_inline(m.group(1))}</li>")
            continue
        m = re.match(r"^(\d+)[.)]\s+(.*)$", stripped)
        if m:
            flush_para()
            if list_tag != "ol":
                close_list()
                start = int(m.group(1))
                out.append("<ol>" if start == 1 else f'<ol start="{start}">'); list_tag = "ol"
            out.append(f"<li>{_inline(m.group(2))}</li>")
            continue
        m = re.match(r"^>\s?(.*)$", stripped)
        if m:
            flush_para(); close_list()
            out.append(f"<blockquote>{_inline(m.group(1))}</blockquote>")
            continue
        close_list()
        para.append(stripped)
    flush_para(); close_list()
    return "\n".join(out)
