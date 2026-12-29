"""Convertisseur de documents (PDF, Word .docx, TXT, Markdown, HTML) 100% hors-ligne."""

from __future__ import annotations

import base64
import html
import io
import re
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

import pymupdf as fitz
import markdown as md_lib
from docx import Document
from docx.oxml.table import CT_Tbl
from docx.oxml.text.paragraph import CT_P
from docx.table import Table
from docx.text.paragraph import Paragraph
from PIL import Image

from ..formats import canonical_ext
from .base import (
    CancelCheck,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
    check_cancelled,
    notify,
    resolve_output_path,
    resolve_output_subfolder,
)

PDF_IMAGE_FORMATS = {"jpg", "png", "webp", "avif", "tiff", "bmp"}

BASE_HTML_CSS = """
<style>
  body {
    font-family: sans-serif;
    font-size: 11pt;
    line-height: 1.5;
    color: #1e293b;
  }
  h1 { font-size: 20pt; margin: 14pt 0 8pt 0; color: #0f172a; }
  h2 { font-size: 16pt; margin: 12pt 0 6pt 0; color: #0f172a; }
  h3 { font-size: 13pt; margin: 10pt 0 4pt 0; color: #1e293b; }
  h4, h5, h6 { font-size: 11.5pt; margin: 8pt 0 4pt 0; color: #334155; }
  p { margin: 0 0 8pt 0; }
  ul, ol { margin: 0 0 8pt 18pt; }
  li { margin: 2pt 0; }
  pre, code {
    font-family: monospace;
    background-color: #f1f5f9;
    font-size: 9.5pt;
  }
  pre { padding: 8pt; border: 1px solid #cbd5e1; white-space: pre-wrap; }
  blockquote {
    border-left: 3pt solid #6366f1;
    padding-left: 10pt;
    margin: 8pt 0;
    color: #475569;
  }
  table {
    border-collapse: collapse;
    width: 100%;
    margin: 10pt 0;
    font-size: 9.5pt;
  }
  th, td {
    border: 0.75pt solid #cbd5e1;
    padding: 5pt 7pt;
    text-align: left;
    vertical-align: top;
  }
  th {
    background-color: #f1f5f9;
    font-weight: bold;
  }
  img {
    max-width: 100%;
    height: auto;
    margin: 6pt 0;
  }
</style>
"""


def _sanitize_html_fragment(raw_html: str) -> str:
    """Supprime les balises actives/embarquées (script, iframe, object, embed, meta refresh) par défense en profondeur."""
    cleaned = re.sub(
        r"<\s*(script|iframe|object|embed|applet|base)[^>]*>.*?<\s*/\s*\1\s*>",
        "",
        raw_html,
        flags=re.IGNORECASE | re.DOTALL,
    )
    cleaned = re.sub(
        r"<\s*(script|iframe|object|embed|applet|base|meta)[^>]*/?\s*>",
        "",
        cleaned,
        flags=re.IGNORECASE,
    )
    return cleaned


def render_html_to_pdf(
    html_body: str,
    output_path: Path,
    *,
    landscape: bool = False,
    archive_files: Optional[dict[str, bytes]] = None,
) -> None:
    """Génère un PDF A4 multi-pages propre à partir de HTML via PyMuPDF Story (100% autonome)."""
    safe_body = _sanitize_html_fragment(html_body)
    full_html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'>"
        f"{BASE_HTML_CSS}</head><body>{safe_body}</body></html>"
    )

    page_rect = fitz.paper_rect("a4-l" if landscape else "a4")
    margin = 42  # ~15 mm
    content_rect = page_rect + (margin, margin, -margin, -margin)

    archive = fitz.Archive()
    if archive_files:
        for name, data in archive_files.items():
            archive.add(data, name)

    story = fitz.Story(html=full_html, archive=archive if archive_files else None)
    writer = fitz.DocumentWriter(str(output_path))
    try:
        more = True
        while more:
            dev = writer.begin_page(page_rect)
            more, _ = story.place(content_rect)
            story.draw(dev)
            writer.end_page()
    finally:
        writer.close()


def _read_text_smart(path: Path) -> str:
    """Lit un fichier texte en détectant UTF-8 / UTF-8-BOM / CP1252 / Latin-1."""
    raw = path.read_bytes()
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


# ---------------------------------------------------------------------------
# PDF conversions
# ---------------------------------------------------------------------------

def _pdf_to_images(
    input_path: Path,
    target: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback],
    cancel_check: Optional[CancelCheck],
) -> ConversionResult:
    doc = fitz.open(str(input_path))
    output_paths: list[Path] = []
    try:
        page_count = len(doc)
        if page_count == 0:
            raise ValueError("Le fichier PDF ne contient aucune page.")

        single_page = page_count == 1
        out_folder = None if single_page else resolve_output_subfolder(input_path, target, options)

        zoom = options.pdf_dpi / 72.0
        matrix = fitz.Matrix(zoom, zoom)

        for idx in range(page_count):
            check_cancelled(cancel_check)
            pct = int(((idx + 1) / page_count) * 95)
            notify(progress_cb, pct, f"Rendu de la page {idx + 1}/{page_count}...")

            page = doc.load_page(idx)
            pix = page.get_pixmap(matrix=matrix, alpha=False)
            img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)

            if single_page:
                out_path = resolve_output_path(input_path, target, options)
            else:
                out_path = out_folder / f"{input_path.stem}_page_{idx + 1:03d}.{target}"

            if target == "jpg":
                img.save(out_path, format="JPEG", quality=options.image_quality, optimize=True)
            elif target == "png":
                img.save(out_path, format="PNG", optimize=True)
            elif target == "webp":
                img.save(out_path, format="WEBP", quality=options.image_quality, method=4)
            elif target == "avif":
                img.save(out_path, format="AVIF", quality=options.image_quality)
            elif target == "bmp":
                img.save(out_path, format="BMP")
            elif target == "tiff":
                img.save(out_path, format="TIFF", compression="tiff_deflate")
            output_paths.append(out_path)
    finally:
        doc.close()

    notify(progress_cb, 100, "Terminé")
    msg = (
        f"Converti en {output_paths[0].name}"
        if len(output_paths) == 1
        else f"{len(output_paths)} pages exportées dans {output_paths[0].parent.name}/"
    )
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=output_paths,
        message=msg,
    )


def _pdf_to_docx(
    input_path: Path,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback],
    cancel_check: Optional[CancelCheck],
) -> ConversionResult:
    from pdf2docx import Converter

    check_cancelled(cancel_check)
    out_path = resolve_output_path(input_path, "docx", options)
    notify(progress_cb, 10, "Analyse de la mise en page du PDF...")

    cv = Converter(str(input_path))
    try:
        check_cancelled(cancel_check)
        notify(progress_cb, 35, "Reconstruction du document Word (.docx)...")
        cv.convert(str(out_path), start=0, end=None)
    finally:
        cv.close()

    check_cancelled(cancel_check)
    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format="docx",
        output_paths=[out_path],
        message=f"Converti en {out_path.name}",
    )


def _pdf_to_text_like(
    input_path: Path,
    target: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback],
    cancel_check: Optional[CancelCheck],
) -> ConversionResult:
    out_path = resolve_output_path(input_path, target, options)
    doc = fitz.open(str(input_path))
    try:
        total = max(len(doc), 1)
        chunks: list[str] = []
        for idx, page in enumerate(doc, start=1):
            check_cancelled(cancel_check)
            notify(progress_cb, int((idx / total) * 90), f"Extraction page {idx}/{total}...")
            if target == "txt":
                chunks.append(page.get_text("text").strip())
            elif target == "html":
                chunks.append(f"<section class='pdf-page'>\n{page.get_text('html')}\n</section>")
            elif target == "md":
                # Extraction structurée par blocs de texte / titres
                page_md = _extract_page_markdown(page)
                chunks.append(page_md)
    finally:
        doc.close()

    if target == "html":
        content = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<title>{html.escape(input_path.stem)}</title>{BASE_HTML_CSS}</head><body>"
            + "\n<hr/>\n".join(chunks)
            + "</body></html>"
        )
    elif target == "md":
        content = "\n\n---\n\n".join(c for c in chunks if c.strip())
    else:
        content = "\n\n".join(c for c in chunks if c.strip())

    out_path.write_text(content, encoding="utf-8")
    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=[out_path],
        message=f"Converti en {out_path.name}",
    )


def _extract_page_markdown(page: fitz.Page) -> str:
    """Heuristique simple et propre pour convertir une page PDF en Markdown lisible."""
    page_dict = page.get_text("dict")
    blocks = page_dict.get("blocks", [])
    font_sizes: list[float] = []
    for b in blocks:
        if b.get("type") == 0:
            for line in b.get("lines", []):
                for span in line.get("spans", []):
                    if span.get("text", "").strip():
                        font_sizes.append(float(span.get("size", 11.0)))

    body_size = sorted(font_sizes)[len(font_sizes) // 2] if font_sizes else 11.0
    md_lines: list[str] = []

    for b in blocks:
        if b.get("type") != 0:
            continue
        block_lines: list[str] = []
        max_size = 0.0
        for line in b.get("lines", []):
            line_parts: list[str] = []
            for span in line.get("spans", []):
                txt = span.get("text", "")
                if not txt.strip():
                    line_parts.append(txt)
                    continue
                size = float(span.get("size", body_size))
                max_size = max(max_size, size)
                flags = int(span.get("flags", 0))
                is_bold = bool(flags & 16)
                is_italic = bool(flags & 2)
                formatted = txt
                if is_bold and is_italic:
                    formatted = f"***{txt.strip()}***"
                elif is_bold:
                    formatted = f"**{txt.strip()}**"
                elif is_italic:
                    formatted = f"*{txt.strip()}*"
                line_parts.append(formatted)
            joined = " ".join(p.strip() for p in line_parts if p.strip())
            if joined:
                block_lines.append(joined)
        if not block_lines:
            continue
        text = " ".join(block_lines).strip()
        if max_size >= body_size * 1.45:
            clean = text.replace("**", "").replace("*", "")
            md_lines.append(f"# {clean}")
        elif max_size >= body_size * 1.2:
            clean = text.replace("**", "").replace("*", "")
            md_lines.append(f"## {clean}")
        else:
            md_lines.append(text)

    return "\n\n".join(md_lines)


# ---------------------------------------------------------------------------
# DOCX conversions
# ---------------------------------------------------------------------------

def _iter_docx_blocks(doc: Document):
    """Itère sur les paragraphes et tableaux dans l'ordre exact d'apparition du document Word."""
    body = doc.element.body
    for child in body.iterchildren():
        if isinstance(child, CT_P):
            yield Paragraph(child, doc)
        elif isinstance(child, CT_Tbl):
            yield Table(child, doc)


def _docx_paragraph_to_html(paragraph: Paragraph, doc: Document, archive_files: dict[str, bytes]) -> str:
    style_name = (paragraph.style.name or "").lower() if paragraph.style else ""
    parts: list[str] = []

    # Détecter les images embarquées dans les runs
    for run in paragraph.runs:
        # Images inline (a:blip r:embed)
        blips = run._element.xpath(".//*[local-name()='blip']")
        for blip in blips:
            rel_id = None
            for attr_name, attr_val in blip.attrib.items():
                if attr_name.endswith("embed"):
                    rel_id = attr_val
                    break
            if rel_id and rel_id in doc.part.related_parts:
                image_part = doc.part.related_parts[rel_id]
                img_ext = Path(str(image_part.partname)).suffix.lstrip(".").lower() or "png"
                img_key = f"img_{len(archive_files) + 1}.{img_ext}"
                archive_files[img_key] = image_part.blob
                parts.append(f"<img src='{img_key}' />")

        text = html.escape(run.text or "")
        if not text:
            continue
        text = text.replace("\n", "<br/>")
        if run.bold:
            text = f"<strong>{text}</strong>"
        if run.italic:
            text = f"<em>{text}</em>"
        if run.underline:
            text = f"<u>{text}</u>"
        parts.append(text)

    content = "".join(parts).strip()
    if not content:
        return ""

    heading_match = re.search(r"(?:heading|titre)\s*(\d)", style_name)
    if heading_match:
        level = min(6, max(1, int(heading_match.group(1))))
        return f"<h{level}>{content}</h{level}>"
    if "title" in style_name or style_name == "titre":
        return f"<h1>{content}</h1>"
    if "list" in style_name or "puce" in style_name:
        return f"<ul><li>{content}</li></ul>"
    return f"<p>{content}</p>"


def _docx_to_html_parts(doc: Document) -> tuple[str, dict[str, bytes]]:
    archive_files: dict[str, bytes] = {}
    html_blocks: list[str] = []

    for block in _iter_docx_blocks(doc):
        if isinstance(block, Paragraph):
            rendered = _docx_paragraph_to_html(block, doc, archive_files)
            if rendered:
                html_blocks.append(rendered)
        elif isinstance(block, Table):
            rows_html: list[str] = []
            for row_idx, row in enumerate(block.rows):
                tag = "th" if row_idx == 0 else "td"
                cells = "".join(
                    f"<{tag}>{html.escape(cell.text.strip()).replace(chr(10), '<br/>')}</{tag}>"
                    for cell in row.cells
                )
                rows_html.append(f"<tr>{cells}</tr>")
            if rows_html:
                html_blocks.append(f"<table>{''.join(rows_html)}</table>")

    return "\n".join(html_blocks), archive_files


def _docx_to_markdown(doc: Document) -> str:
    lines: list[str] = []
    for block in _iter_docx_blocks(doc):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if not text:
                continue
            style_name = (block.style.name or "").lower() if block.style else ""
            heading_match = re.search(r"(?:heading|titre)\s*(\d)", style_name)
            if heading_match:
                level = min(6, max(1, int(heading_match.group(1))))
                lines.append(f"{'#' * level} {text}")
            elif "title" in style_name or style_name == "titre":
                lines.append(f"# {text}")
            elif "list" in style_name or "puce" in style_name:
                lines.append(f"- {text}")
            else:
                # Formatage gras/italique inline
                run_parts: list[str] = []
                for run in block.runs:
                    t = run.text or ""
                    if not t:
                        continue
                    if run.bold and run.italic:
                        run_parts.append(f"***{t}***")
                    elif run.bold:
                        run_parts.append(f"**{t}**")
                    elif run.italic:
                        run_parts.append(f"*{t}*")
                    else:
                        run_parts.append(t)
                lines.append("".join(run_parts).strip() or text)
        elif isinstance(block, Table):
            if not block.rows:
                continue
            table_lines: list[str] = []
            for r_idx, row in enumerate(block.rows):
                cells = [c.text.strip().replace("\n", " ").replace("|", "\\|") for c in row.cells]
                table_lines.append("| " + " | ".join(cells) + " |")
                if r_idx == 0:
                    table_lines.append("| " + " | ".join(["---"] * len(cells)) + " |")
            lines.append("\n".join(table_lines))

    return "\n\n".join(lines)


def _docx_to_txt(doc: Document) -> str:
    lines: list[str] = []
    for block in _iter_docx_blocks(doc):
        if isinstance(block, Paragraph):
            text = block.text.strip()
            if text:
                lines.append(text)
        elif isinstance(block, Table):
            for row in block.rows:
                cells = [c.text.strip().replace("\n", " ") for c in row.cells]
                lines.append("\t".join(cells))
            lines.append("")
    return "\n\n".join(lines)


def _convert_docx(
    input_path: Path,
    target: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback],
    cancel_check: Optional[CancelCheck],
) -> ConversionResult:
    check_cancelled(cancel_check)
    notify(progress_cb, 20, f"Lecture du document Word {input_path.name}...")
    doc = Document(str(input_path))
    out_path = resolve_output_path(input_path, target, options)

    check_cancelled(cancel_check)
    notify(progress_cb, 55, f"Conversion vers {target.upper()}...")

    if target == "pdf":
        body_html, archive_files = _docx_to_html_parts(doc)
        if not body_html.strip():
            body_html = "<p></p>"
        render_html_to_pdf(body_html, out_path, archive_files=archive_files)
    elif target == "html":
        body_html, archive_files = _docx_to_html_parts(doc)
        # Remplacer les références d'images locales par des data URI pour un HTML autonome
        for img_key, img_bytes in archive_files.items():
            ext = Path(img_key).suffix.lstrip(".").lower()
            mime = "image/jpeg" if ext in ("jpg", "jpeg") else f"image/{ext}"
            b64 = base64.b64encode(img_bytes).decode("ascii")
            body_html = body_html.replace(f"src='{img_key}'", f"src='data:{mime};base64,{b64}'")
        full_html = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<title>{html.escape(input_path.stem)}</title>{BASE_HTML_CSS}"
            f"</head><body>{body_html}</body></html>"
        )
        out_path.write_text(full_html, encoding="utf-8")
    elif target == "md":
        out_path.write_text(_docx_to_markdown(doc), encoding="utf-8")
    elif target == "txt":
        out_path.write_text(_docx_to_txt(doc), encoding="utf-8")
    else:
        raise ValueError(f"Conversion DOCX -> {target} non supportée.")

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=[out_path],
        message=f"Converti en {out_path.name}",
    )


# ---------------------------------------------------------------------------
# TXT / MD / HTML conversions
# ---------------------------------------------------------------------------

class _HTMLTextExtractor(HTMLParser):
    def __init__(self, as_markdown: bool = False) -> None:
        super().__init__()
        self.as_markdown = as_markdown
        self.parts: list[str] = []
        self._skip = False
        self._heading_level = 0

    def handle_starttag(self, tag: str, attrs) -> None:
        t = tag.lower()
        if t in ("script", "style"):
            self._skip = True
        elif t in ("h1", "h2", "h3", "h4", "h5", "h6"):
            self._heading_level = int(t[1])
            self.parts.append("\n\n" + ("#" * self._heading_level + " " if self.as_markdown else ""))
        elif t in ("p", "div", "section", "tr"):
            self.parts.append("\n\n")
        elif t == "br":
            self.parts.append("\n")
        elif t == "li":
            self.parts.append("\n- " if self.as_markdown else "\n• ")
        elif t in ("strong", "b") and self.as_markdown:
            self.parts.append("**")
        elif t in ("em", "i") and self.as_markdown:
            self.parts.append("*")

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t in ("script", "style"):
            self._skip = False
        elif t in ("strong", "b") and self.as_markdown:
            self.parts.append("**")
        elif t in ("em", "i") and self.as_markdown:
            self.parts.append("*")
        elif t in ("td", "th"):
            self.parts.append("\t")

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)

    def get_result(self) -> str:
        raw = "".join(self.parts)
        cleaned = re.sub(r"\n{3,}", "\n\n", raw)
        return cleaned.strip()


def _text_or_md_to_docx(text: str, is_markdown: bool, out_path: Path) -> None:
    doc = Document()
    for raw_line in text.splitlines():
        line = raw_line.rstrip()
        if not line:
            continue
        if is_markdown:
            h_match = re.match(r"^(#{1,6})\s+(.*)$", line)
            if h_match:
                level = min(len(h_match.group(1)), 6)
                doc.add_heading(h_match.group(2).strip(), level=level)
                continue
            b_match = re.match(r"^[-*+]\s+(.*)$", line)
            if b_match:
                doc.add_paragraph(b_match.group(1).strip(), style="List Bullet")
                continue
        doc.add_paragraph(line)
    doc.save(str(out_path))


def _convert_text_like(
    input_path: Path,
    source: str,
    target: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback],
    cancel_check: Optional[CancelCheck],
) -> ConversionResult:
    check_cancelled(cancel_check)
    notify(progress_cb, 20, f"Lecture de {input_path.name}...")
    raw_text = _read_text_smart(input_path)
    out_path = resolve_output_path(input_path, target, options)

    check_cancelled(cancel_check)
    notify(progress_cb, 60, f"Conversion vers {target.upper()}...")

    if target == "html":
        if source == "md":
            body = md_lib.markdown(raw_text, extensions=["extra", "tables", "fenced_code", "nl2br"])
        else:
            body = f"<pre>{html.escape(raw_text)}</pre>"
        full_html = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<title>{html.escape(input_path.stem)}</title>{BASE_HTML_CSS}"
            f"</head><body>{body}</body></html>"
        )
        out_path.write_text(full_html, encoding="utf-8")
    elif target == "pdf":
        if source == "html":
            # Extraire le body s'il existe, sinon envelopper directement
            m = re.search(r"<body[^>]*>(.*)</body>", raw_text, flags=re.IGNORECASE | re.DOTALL)
            body = m.group(1) if m else raw_text
        elif source == "md":
            body = md_lib.markdown(raw_text, extensions=["extra", "tables", "fenced_code", "nl2br"])
        else:
            paragraphs = [
                f"<p>{html.escape(p).replace(chr(10), '<br/>')}</p>"
                for p in raw_text.split("\n\n")
                if p.strip()
            ]
            body = "\n".join(paragraphs) if paragraphs else f"<pre>{html.escape(raw_text)}</pre>"
        render_html_to_pdf(body, out_path)
    elif target == "docx":
        if source == "html":
            parser = _HTMLTextExtractor(as_markdown=True)
            parser.feed(raw_text)
            _text_or_md_to_docx(parser.get_result(), is_markdown=True, out_path=out_path)
        else:
            _text_or_md_to_docx(raw_text, is_markdown=(source == "md"), out_path=out_path)
    elif target in ("txt", "md"):
        if source == "html":
            parser = _HTMLTextExtractor(as_markdown=(target == "md"))
            parser.feed(raw_text)
            out_path.write_text(parser.get_result(), encoding="utf-8")
        else:
            out_path.write_text(raw_text, encoding="utf-8")
    else:
        raise ValueError(f"Conversion {source} -> {target} non supportée.")

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=[out_path],
        message=f"Converti en {out_path.name}",
    )


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def convert_document(
    input_path: Path,
    target_format: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    source = canonical_ext(input_path.suffix)
    target = canonical_ext(target_format)

    if source == "pdf":
        if target in PDF_IMAGE_FORMATS:
            return _pdf_to_images(input_path, target, options, progress_cb, cancel_check)
        if target == "docx":
            return _pdf_to_docx(input_path, options, progress_cb, cancel_check)
        if target in ("txt", "md", "html"):
            return _pdf_to_text_like(input_path, target, options, progress_cb, cancel_check)
        raise ValueError(f"Conversion PDF -> {target} non prise en charge.")

    if source == "docx":
        return _convert_docx(input_path, target, options, progress_cb, cancel_check)

    if source in ("txt", "md", "html"):
        return _convert_text_like(input_path, source, target, options, progress_cb, cancel_check)

    raise ValueError(f"Format document source non pris en charge : {source}")
