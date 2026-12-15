"""Desktop PDF, Office OOXML (DOCX / PPTX / XLSX), and text/HTML document watermarking engine.

Zero external Office/LibreOffice dependencies and strictly permissive (BSD/Apache/MIT) libraries:
- PDF: pypdfium2 (raster preview) + pypdf (vector/text-preserving multi-page merge)
- DOCX / PPTX / XLSX: pure zipfile + targeted OOXML XML watermark injection
- TXT / MD / CSV: CJK-aware A4 pagination -> watermarked multi-page PDF
- HTML / HTM: non-blocking fixed print-friendly PNG overlay injection
"""

from __future__ import annotations

import base64
import html
import io
import math
from pathlib import Path
import re
from typing import Callable
import xml.etree.ElementTree as ET
import zipfile
import zlib

from PIL import Image, ImageDraw

from .engine import build_watermark_overlay, resolve_output_path
from .fonts import load_truetype_font, resolve_font_path
from .models import (
    ExportConfig,
    OrientationGroup,
    SUPPORTED_DOCUMENT_EXTENSIONS,
    SUPPORTED_PDF_EXTENSIONS,
    WatermarkConfig,
)

# Common OOXML namespaces
_NS_REL_IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image"
_NS_REL_HEADER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header"
_NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
_HEADER_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml"


def is_pdf_file(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_PDF_EXTENSIONS


def is_document_file(path: Path) -> bool:
    return path.suffix.lower() in SUPPORTED_DOCUMENT_EXTENSIONS


# ==============================================================================
# PDF PREVIEW & VECTOR/TEXT-PRESERVING EXPORT
# ==============================================================================

def render_pdf_page(
    path: Path,
    page_index: int = 0,
    max_edge: int = 640,
) -> tuple[Image.Image, int, int, int]:
    """Render page `page_index` of `path` to an RGBA Pillow image.

    Returns (preview_rgba, orig_w_150dpi, orig_h_150dpi, page_count).
    """
    import pypdfium2 as pdfium

    pdf = pdfium.PdfDocument(str(path))
    try:
        page_count = max(1, len(pdf))
        idx = max(0, min(page_count - 1, int(page_index)))
        page = pdf[idx]
        try:
            w_pt, h_pt = page.get_size()
            w_pt = max(1.0, float(w_pt))
            h_pt = max(1.0, float(h_pt))
            orig_w = max(1, int(round(w_pt * 150.0 / 72.0)))
            orig_h = max(1, int(round(h_pt * 150.0 / 72.0)))

            scale = min(max_edge / max(w_pt, h_pt), 4.0)
            scale = max(0.25, scale)
            bitmap = page.render(scale=scale)
            pil_img = bitmap.to_pil().convert("RGBA")
        finally:
            page.close()
    finally:
        pdf.close()

    return pil_img, orig_w, orig_h, page_count


def create_pdf_preview_base(
    path: Path,
    max_edge: int = 640,
) -> tuple[Image.Image, int, int, str, int, int]:
    """Load page 0 preview base of a PDF for gallery display."""
    file_size = path.stat().st_size if path.exists() else 0
    rgba, orig_w, orig_h, page_count = render_pdf_page(path, page_index=0, max_edge=max_edge)
    return rgba, orig_w, orig_h, "PDF", file_size, page_count


def _rgba_image_to_single_page_pdf_bytes(
    overlay_rgba: Image.Image,
    width_pt: float,
    height_pt: float,
) -> bytes:
    """Build a compact 1-page transparent-overlay PDF in memory (zlib FlateDecode + SMask)."""
    rgba = overlay_rgba if overlay_rgba.mode == "RGBA" else overlay_rgba.convert("RGBA")
    pw, ph = rgba.size
    rgb_raw = zlib.compress(rgba.convert("RGB").tobytes(), level=6)
    alpha_raw = zlib.compress(rgba.getchannel("A").tobytes(), level=6)

    content_stream = f"q\n{width_pt:.4f} 0 0 {height_pt:.4f} 0 0 cm\n/Im0 Do\nQ\n".encode("ascii")

    objs: list[bytes] = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            f"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {width_pt:.4f} {height_pt:.4f}] "
            f"/Resources << /XObject << /Im0 4 0 R >> >> /Contents 6 0 R >>\nendobj\n"
        ).encode("ascii"),
        (
            f"4 0 obj\n<< /Type /XObject /Subtype /Image /Width {pw} /Height {ph} "
            f"/ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /SMask 5 0 R "
            f"/Length {len(rgb_raw)} >>\nstream\n"
        ).encode("ascii")
        + rgb_raw
        + b"\nendstream\nendobj\n",
        (
            f"5 0 obj\n<< /Type /XObject /Subtype /Image /Width {pw} /Height {ph} "
            f"/ColorSpace /DeviceGray /BitsPerComponent 8 /Filter /FlateDecode "
            f"/Length {len(alpha_raw)} >>\nstream\n"
        ).encode("ascii")
        + alpha_raw
        + b"\nendstream\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(content_stream)} >>\nstream\n".encode("ascii")
            + content_stream
            + b"endstream\nendobj\n"
        ),
    ]

    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets: list[int] = [0]
    for obj in objs:
        offsets.append(buf.tell())
        buf.write(obj)

    xref_pos = buf.tell()
    buf.write(f"xref\n0 {len(offsets)}\n".encode("ascii"))
    buf.write(b"0000000000 65535 f \n")
    for off in offsets[1:]:
        buf.write(f"{off:010d} 00000 n \n".encode("ascii"))
    buf.write(
        f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{xref_pos}\n%%EOF\n".encode("ascii")
    )
    return buf.getvalue()


def export_single_pdf(
    src_path: Path,
    wm_config: WatermarkConfig,
    export_config: ExportConfig,
    *,
    progress_callback: Callable[[float], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> Path:
    """Apply vector-sharp watermark overlay to all pages of a PDF while preserving selectable text & links."""
    from pypdf import PdfReader, PdfWriter, Transformation

    reader = PdfReader(str(src_path))
    writer = PdfWriter(clone_from=reader)
    total_pages = max(1, len(writer.pages))
    stamp_cache: dict[tuple[int, int], bytes] = {}
    first_orient: OrientationGroup | None = None

    for idx, page in enumerate(writer.pages):
        if is_cancelled and is_cancelled():
            raise InterruptedError("cancelled")

        try:
            page.transfer_rotation_to_content()
        except Exception:  # noqa: BLE001
            pass

        mb = page.mediabox
        x0 = float(mb.left)
        y0 = float(mb.bottom)
        w_pt = max(1.0, float(mb.width))
        h_pt = max(1.0, float(mb.height))

        if first_orient is None:
            first_orient = OrientationGroup.PORTRAIT if h_pt > w_pt else OrientationGroup.LANDSCAPE

        cache_key = (int(round(w_pt)), int(round(h_pt)))
        if cache_key not in stamp_cache:
            # Render at ~150 DPI capped at 2400px max edge for crisp quality + fast output
            px_w = max(100, int(round(w_pt * 150.0 / 72.0)))
            px_h = max(100, int(round(h_pt * 150.0 / 72.0)))
            if max(px_w, px_h) > 2400:
                sc = 2400.0 / max(px_w, px_h)
                px_w = max(100, int(round(px_w * sc)))
                px_h = max(100, int(round(px_h * sc)))
            overlay = build_watermark_overlay((px_w, px_h), wm_config, reference_size=(px_w, px_h))
            stamp_cache[cache_key] = _rgba_image_to_single_page_pdf_bytes(overlay, w_pt, h_pt)

        stamp_page = PdfReader(io.BytesIO(stamp_cache[cache_key])).pages[0]
        if abs(x0) > 0.01 or abs(y0) > 0.01:
            page.merge_transformed_page(stamp_page, Transformation().translate(tx=x0, ty=y0), over=True)
        else:
            page.merge_page(stamp_page, over=True)

        if progress_callback:
            progress_callback((idx + 1) / total_pages)

    out_path = resolve_output_path(
        src_path,
        export_config,
        ".pdf",
        orientation=first_orient or OrientationGroup.PORTRAIT,
    )
    with out_path.open("wb") as fh:
        writer.write(fh)
    return out_path


# ==============================================================================
# DOCUMENT TEXT / OFFICE PREVIEW RENDERING & NATIVE EXPORT
# ==============================================================================

def _wrap_text_lines(lines: list[str], font, max_w: int) -> list[str]:
    """CJK-aware monospace/proportional wrapping using Pillow textlength."""
    dummy = ImageDraw.Draw(Image.new("RGBA", (1, 1)))
    wrapped: list[str] = []
    for raw in lines:
        if not raw:
            wrapped.append("")
            continue
        cur = ""
        for ch in raw:
            cand = cur + ch
            if dummy.textlength(cand, font=font) <= max_w:
                cur = cand
            else:
                if cur:
                    wrapped.append(cur)
                cur = ch
        if cur:
            wrapped.append(cur)
    return wrapped


def _render_text_pages_pil(
    title: str,
    lines: list[str],
    *,
    width: int = 1240,
    height: int = 1754,
) -> list[Image.Image]:
    """Render wrapped lines onto clean paginated A4 paper RGBA images."""
    font_path = resolve_font_path("微软雅黑", "")
    title_font = load_truetype_font(font_path, 34)
    body_font = load_truetype_font(font_path, 25)
    meta_font = load_truetype_font(font_path, 20)

    margin_x = 96
    top_y = 148
    bottom_y = height - 92
    line_h = 39
    wrapped = _wrap_text_lines(lines, body_font, width - margin_x * 2)
    lines_per_page = max(1, (bottom_y - top_y) // line_h)
    chunks = [
        wrapped[i : i + lines_per_page]
        for i in range(0, max(1, len(wrapped)), lines_per_page)
    ] or [[""]]

    pages: list[Image.Image] = []
    total = len(chunks)
    for idx, chunk in enumerate(chunks, start=1):
        canvas = Image.new("RGBA", (width, height), (255, 255, 255, 255))
        draw = ImageDraw.Draw(canvas)
        # Subtle header bar & separator
        draw.rectangle((0, 0, width, 96), fill=(244, 246, 251, 255))
        draw.text((margin_x, 30), title[:54], font=title_font, fill=(30, 41, 59, 255))
        page_tag = f"{idx} / {total}"
        tag_w = draw.textlength(page_tag, font=meta_font)
        draw.text((width - margin_x - tag_w, 38), page_tag, font=meta_font, fill=(100, 116, 139, 255))
        draw.line([(margin_x, 108), (width - margin_x, 108)], fill=(226, 232, 240, 255), width=2)

        y = top_y
        for line in chunk:
            draw.text((margin_x, y), line, font=body_font, fill=(31, 41, 55, 255))
            y += line_h
        pages.append(canvas)
    return pages


def _extract_docx_data(path: Path) -> tuple[int, int, list[str]]:
    """Return (page_px_w, page_px_h, paragraphs) from a .docx ZIP archive."""
    w_px, h_px = 1240, 1754
    lines: list[str] = []
    with zipfile.ZipFile(path, "r") as zf:
        if "word/document.xml" not in zf.namelist():
            return w_px, h_px, [f"[DOCX] {path.name}"]
        xml_bytes = zf.read("word/document.xml")
        root = ET.fromstring(xml_bytes)

        # Page dimensions in DXA (1440 DXA = 1 inch -> scale cleanly to 150 DPI)
        pg_w_dxa, pg_h_dxa = 11906, 16838
        for el in root.iter():
            if el.tag.endswith("}pgSz"):
                try:
                    pg_w_dxa = int(el.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}w") or 11906)
                    pg_h_dxa = int(el.attrib.get("{http://schemas.openxmlformats.org/wordprocessingml/2006/main}h") or 16838)
                except ValueError:
                    pass
        w_px = max(600, min(2000, int(round(pg_w_dxa * 150.0 / 1440.0))))
        h_px = max(600, min(2400, int(round(pg_h_dxa * 150.0 / 1440.0))))

        for p in root.iter():
            if p.tag.endswith("}p"):
                texts = [t_el.text or "" for t_el in p.iter() if t_el.tag.endswith("}t")]
                para = "".join(texts).strip()
                if para:
                    lines.append(para)
                elif lines and lines[-1] != "":
                    lines.append("")

    if not any(lines):
        lines = [path.name, "(空 Word 文档 / Blank Word Document)"]
    return w_px, h_px, lines


def _extract_pptx_slides(path: Path) -> tuple[int, int, list[list[str]]]:
    """Return (slide_w_px, slide_h_px, list_of_slide_lines) from a .pptx ZIP archive."""
    w_px, h_px = 1280, 720
    slides: list[list[str]] = []
    with zipfile.ZipFile(path, "r") as zf:
        if "ppt/presentation.xml" in zf.namelist():
            proot = ET.fromstring(zf.read("ppt/presentation.xml"))
            for el in proot.iter():
                if el.tag.endswith("}sldSz"):
                    try:
                        cx = int(el.attrib.get("cx") or 12192000)
                        cy = int(el.attrib.get("cy") or 6858000)
                        h_px = max(540, min(1440, int(round(1280 * cy / max(1, cx)))))
                    except ValueError:
                        pass

        slide_names = sorted(
            [n for n in zf.namelist() if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
            key=lambda s: int(re.search(r"(\d+)\.xml$", s).group(1)),
        )
        for sname in slide_names:
            sroot = ET.fromstring(zf.read(sname))
            slines: list[str] = []
            for p in sroot.iter():
                if p.tag.endswith("}p"):
                    txt = "".join(t_el.text or "" for t_el in p.iter() if t_el.tag.endswith("}t")).strip()
                    if txt:
                        slines.append(txt)
            slides.append(slines or [f"(幻灯片 {len(slides) + 1})"])
    return w_px, h_px, slides or [["(空白演示文稿)"]]


def _extract_xlsx_sheets(path: Path) -> list[tuple[str, list[list[str]]]]:
    """Return list of (sheet_name, rows_of_strings) from a .xlsx ZIP archive."""
    sheets: list[tuple[str, list[list[str]]]] = []
    with zipfile.ZipFile(path, "r") as zf:
        shared: list[str] = []
        if "xl/sharedStrings.xml" in zf.namelist():
            sroot = ET.fromstring(zf.read("xl/sharedStrings.xml"))
            for si in sroot:
                if si.tag.endswith("}si"):
                    shared.append("".join(t_el.text or "" for t_el in si.iter() if t_el.tag.endswith("}t")))

        sheet_names_meta: list[str] = []
        if "xl/workbook.xml" in zf.namelist():
            wroot = ET.fromstring(zf.read("xl/workbook.xml"))
            for sh in wroot.iter():
                if sh.tag.endswith("}sheet") and sh.attrib.get("name"):
                    sheet_names_meta.append(sh.attrib["name"])

        sheet_files = sorted(
            [n for n in zf.namelist() if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)],
            key=lambda s: int(re.search(r"(\d+)\.xml$", s).group(1)),
        )
        for idx, sf in enumerate(sheet_files):
            label = sheet_names_meta[idx] if idx < len(sheet_names_meta) else f"Sheet{idx + 1}"
            sroot = ET.fromstring(zf.read(sf))
            rows: list[list[str]] = []
            for row_el in sroot.iter():
                if row_el.tag.endswith("}row"):
                    vals: list[str] = []
                    for c_el in row_el:
                        if not c_el.tag.endswith("}c"):
                            continue
                        ctype = c_el.attrib.get("t", "")
                        val = ""
                        if ctype == "inlineStr":
                            val = "".join(t_el.text or "" for t_el in c_el.iter() if t_el.tag.endswith("}t"))
                        else:
                            v_el = next((ch for ch in c_el if ch.tag.endswith("}v")), None)
                            if v_el is not None and v_el.text is not None:
                                if ctype == "s":
                                    try:
                                        val = shared[int(v_el.text)]
                                    except (ValueError, IndexError):
                                        val = v_el.text
                                else:
                                    val = v_el.text
                        vals.append(val)
                        if len(vals) >= 6:
                            break
                    if any(vals):
                        rows.append(vals)
                    if len(rows) >= 16:
                        break
            sheets.append((label, rows))
    return sheets or [("Sheet1", [])]


def _render_pptx_slide_pil(
    title: str,
    slide_lines: list[str],
    slide_idx: int,
    slide_total: int,
    w: int,
    h: int,
) -> Image.Image:
    font_path = resolve_font_path("微软雅黑", "")
    head_font = load_truetype_font(font_path, 38)
    body_font = load_truetype_font(font_path, 26)
    meta_font = load_truetype_font(font_path, 20)

    canvas = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, w, 74), fill=(241, 245, 249, 255))
    draw.text((48, 22), f"PPTX · {title[:36]}", font=meta_font, fill=(51, 65, 85, 255))
    tag = f"{slide_idx + 1} / {slide_total}"
    tw = draw.textlength(tag, font=meta_font)
    draw.text((w - 48 - tw, 22), tag, font=meta_font, fill=(100, 116, 139, 255))

    y = 112
    for li, raw in enumerate(slide_lines):
        fnt = head_font if li == 0 else body_font
        col = (15, 23, 42, 255) if li == 0 else (51, 65, 85, 255)
        for wl in _wrap_text_lines([raw], fnt, w - 96):
            if y > h - 64:
                break
            draw.text((48, y), wl, font=fnt, fill=col)
            y += 50 if li == 0 else 38
    return canvas


def _render_xlsx_sheet_pil(
    filename: str,
    sheet_name: str,
    rows: list[list[str]],
    sheet_idx: int,
    sheet_total: int,
    w: int = 1280,
    h: int = 860,
) -> Image.Image:
    font_path = resolve_font_path("微软雅黑", "")
    head_font = load_truetype_font(font_path, 24)
    cell_font = load_truetype_font(font_path, 20)

    canvas = Image.new("RGBA", (w, h), (255, 255, 255, 255))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, w, 68), fill=(236, 253, 245, 255))
    draw.text((36, 20), f"XLSX · {filename[:30]} [{sheet_name}]", font=head_font, fill=(6, 95, 70, 255))
    tag = f"{sheet_idx + 1} / {sheet_total}"
    tw = draw.textlength(tag, font=cell_font)
    draw.text((w - 36 - tw, 22), tag, font=cell_font, fill=(5, 150, 105, 255))

    cols = 6
    col_w = (w - 72) // cols
    row_h = 44
    start_x, start_y = 36, 88
    max_rows = min(16, max(8, len(rows) + 1))

    for r in range(max_rows + 1):
        y = start_y + r * row_h
        draw.line([(start_x, y), (start_x + col_w * cols, y)], fill=(203, 213, 225, 255), width=1)
    for c in range(cols + 1):
        x = start_x + c * col_w
        draw.line([(x, start_y), (x, start_y + row_h * max_rows)], fill=(203, 213, 225, 255), width=1)

    for r_idx, row in enumerate(rows[:max_rows]):
        y = start_y + r_idx * row_h + 10
        for c_idx in range(min(cols, len(row))):
            val = row[c_idx][:18]
            x = start_x + c_idx * col_w + 10
            draw.text((x, y), val, font=cell_font, fill=(30, 41, 59, 255))
    return canvas


def _decode_text_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "gb18030", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _extract_html_preview_lines(raw_html: str) -> tuple[str, list[str]]:
    title_m = re.search(r"<title[^>]*>(.*?)</title>", raw_html, re.IGNORECASE | re.S)
    title = html.unescape(title_m.group(1)).strip() if title_m else "HTML 文档"
    cleaned = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", "", raw_html, flags=re.IGNORECASE | re.S)
    cleaned = re.sub(r"<(br|p|div|li|h[1-6]|tr)[^>]*>", "\n", cleaned, flags=re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    text = html.unescape(cleaned)
    lines = [re.sub(r"[ \t]+", " ", ln).strip() for ln in text.splitlines()]
    non_empty = [ln for ln in lines if ln]
    return title, non_empty or ["(HTML 网页文档)"]


def _build_document_pages(path: Path) -> tuple[list[Image.Image], int, int]:
    """Build full-res RGBA preview page list for any supported document."""
    ext = path.suffix.lower()
    if ext == ".docx":
        w, h, lines = _extract_docx_data(path)
        pages = _render_text_pages_pil(f"DOCX · {path.name}", lines, width=w, height=h)
        return pages, w, h
    if ext == ".pptx":
        w, h, slides = _extract_pptx_slides(path)
        pages = [
            _render_pptx_slide_pil(path.name, sl, i, len(slides), w, h)
            for i, sl in enumerate(slides)
        ]
        return pages, w, h
    if ext == ".xlsx":
        sheets = _extract_xlsx_sheets(path)
        w, h = 1280, 860
        pages = [
            _render_xlsx_sheet_pil(path.name, sname, rows, i, len(sheets), w, h)
            for i, (sname, rows) in enumerate(sheets)
        ]
        return pages, w, h
    if ext in {".html", ".htm"}:
        raw = _decode_text_bytes(path.read_bytes())
        title, lines = _extract_html_preview_lines(raw)
        pages = _render_text_pages_pil(f"HTML · {title}", lines, width=1240, height=1754)
        return pages, 1240, 1754

    # .txt / .md / .markdown / .csv
    raw = _decode_text_bytes(path.read_bytes())
    lines = raw.splitlines() or ["(空文本文件)"]
    pages = _render_text_pages_pil(path.name, lines, width=1240, height=1754)
    return pages, 1240, 1754


def render_document_page(
    path: Path,
    page_index: int = 0,
    max_edge: int = 640,
) -> tuple[Image.Image, int, int, int]:
    """Render page `page_index` of an Office/Text/HTML document as RGBA Pillow image."""
    pages, orig_w, orig_h = _build_document_pages(path)
    page_count = max(1, len(pages))
    idx = max(0, min(page_count - 1, int(page_index)))
    img = pages[idx]
    if max(orig_w, orig_h) > max_edge:
        sc = max_edge / max(orig_w, orig_h)
        img = img.resize((max(1, int(round(orig_w * sc))), max(1, int(round(orig_h * sc)))), Image.Resampling.LANCZOS)
    return img, orig_w, orig_h, page_count


def create_document_preview_base(
    path: Path,
    max_edge: int = 640,
) -> tuple[Image.Image, int, int, str, int, int]:
    """Load page 0 preview base of a document for the multi-media gallery."""
    file_size = path.stat().st_size if path.exists() else 0
    rgba, orig_w, orig_h, page_count = render_document_page(path, page_index=0, max_edge=max_edge)
    fmt = path.suffix.lstrip(".").upper() or "DOC"
    return rgba, orig_w, orig_h, fmt, file_size, page_count


# ---- Native OOXML XML Injection Helpers ----

def _ensure_png_in_content_types(ct_xml: str, extra_overrides: list[tuple[str, str]] | None = None) -> str:
    if 'Extension="png"' not in ct_xml and "Extension='png'" not in ct_xml:
        ct_xml = re.sub(
            r"(</Types\s*>)",
            '<Default Extension="png" ContentType="image/png"/>\\1',
            ct_xml,
            count=1,
            flags=re.IGNORECASE,
        )
    for part_name, ct_type in extra_overrides or []:
        if f'PartName="{part_name}"' not in ct_xml and f"PartName='{part_name}'" not in ct_xml:
            ct_xml = re.sub(
                r"(</Types\s*>)",
                f'<Override PartName="{part_name}" ContentType="{ct_type}"/>\\1',
                ct_xml,
                count=1,
                flags=re.IGNORECASE,
            )
    return ct_xml


def _add_relationship(rels_xml: str | None, rel_id: str, rel_type: str, target: str) -> str:
    tag = f'<Relationship Id="{rel_id}" Type="{rel_type}" Target="{target}"/>'
    if not rels_xml:
        return (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            f"{tag}</Relationships>"
        )
    if f'Id="{rel_id}"' in rels_xml or f"Id='{rel_id}'" in rels_xml:
        return re.sub(
            rf'<Relationship[^>]*\bId=["\']{re.escape(rel_id)}["\'][^>]*/?>',
            tag,
            rels_xml,
            count=1,
        )
    return re.sub(r"(</Relationships\s*>)", f"{tag}\\1", rels_xml, count=1, flags=re.IGNORECASE)


def _export_docx_watermarked(src_path: Path, wm_config: WatermarkConfig, out_path: Path) -> Path:
    w_px, h_px, _ = _extract_docx_data(src_path)
    cx_emu = w_px * 914400 // 150
    cy_emu = h_px * 914400 // 150

    overlay = build_watermark_overlay((w_px, h_px), wm_config, reference_size=(w_px, h_px))
    png_buf = io.BytesIO()
    overlay.save(png_buf, format="PNG", optimize=True)
    png_bytes = png_buf.getvalue()

    img_rel_id = "rIdBwmWm"
    hdr_rel_id = "rIdBwmHdr"

    drawing_para = (
        '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:r><w:drawing>'
        '<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" '
        'distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251658240" '
        'behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1">'
        '<wp:simplePos x="0" y="0"/>'
        '<wp:positionH relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionH>'
        '<wp:positionV relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionV>'
        f'<wp:extent cx="{cx_emu}" cy="{cy_emu}"/>'
        '<wp:effectExtent l="0" t="0" r="0" b="0"/>'
        '<wp:wrapNone/>'
        '<wp:docPr id="98001" name="BatchWatermarkOverlay"/>'
        '<wp:cNvGraphicFramePr/>'
        '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">'
        '<pic:nvPicPr><pic:cNvPr id="98002" name="bwm_watermark.png"/><pic:cNvPicPr/></pic:nvPicPr>'
        '<pic:blipFill>'
        f'<a:blip xmlns:r="{_NS_R}" r:embed="{img_rel_id}"/>'
        '<a:stretch><a:fillRect/></a:stretch>'
        '</pic:blipFill>'
        '<pic:spPr>'
        f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx_emu}" cy="{cy_emu}"/></a:xfrm>'
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
        '</pic:spPr>'
        '</pic:pic>'
        '</a:graphicData>'
        '</a:graphic>'
        '</wp:anchor>'
        '</w:drawing></w:r></w:p>'
    )

    with zipfile.ZipFile(src_path, "r") as zin:
        items = {name: zin.read(name) for name in zin.namelist()}

    doc_xml = items["word/document.xml"].decode("utf-8", errors="replace")
    doc_rels = items.get("word/_rels/document.xml.rels", b"").decode("utf-8", errors="replace") or None
    ct_xml = items["[Content_Types].xml"].decode("utf-8", errors="replace")

    # Find existing default header references mapped in document.xml.rels
    existing_hdr_targets: set[str] = set()
    if doc_rels:
        rel_root = ET.fromstring(doc_rels.encode("utf-8"))
        id_to_target = {
            rel.attrib.get("Id", ""): rel.attrib.get("Target", "")
            for rel in rel_root
            if rel.attrib.get("Type") == _NS_REL_HEADER
        }
    else:
        id_to_target = {}

    need_new_header = False

    def _patch_sect(m: re.Match[str]) -> str:
        nonlocal need_new_header
        sect_block = m.group(0)
        hdr_m = re.search(r'<w:headerReference[^>]*w:type=["\']default["\'][^>]*r:id=["\']([^"\']+)["\']', sect_block)
        if hdr_m and hdr_m.group(1) in id_to_target:
            existing_hdr_targets.add(id_to_target[hdr_m.group(1)])
            return sect_block
        need_new_header = True
        if re.search(r'<w:headerReference[^>]*r:id=["\']' + hdr_rel_id + r'["\']', sect_block):
            return sect_block
        return re.sub(
            r"(<w:sectPr\b[^>]*>)",
            f'\\1<w:headerReference w:type="default" r:id="{hdr_rel_id}"/>',
            sect_block,
            count=1,
        )

    if re.search(r"<w:sectPr\b", doc_xml):
        doc_xml = re.sub(r"<w:sectPr\b[^>]*>.*?</w:sectPr>", _patch_sect, doc_xml, flags=re.S)
    else:
        need_new_header = True
        doc_xml = re.sub(
            r"(</w:body\s*>)",
            f'<w:sectPr><w:headerReference w:type="default" r:id="{hdr_rel_id}"/></w:sectPr>\\1',
            doc_xml,
            count=1,
        )

    overrides: list[tuple[str, str]] = []
    if need_new_header:
        items["word/header_bwm.xml"] = (
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"{drawing_para}</w:hdr>"
        ).encode("utf-8")
        items["word/_rels/header_bwm.xml.rels"] = _add_relationship(
            None, img_rel_id, _NS_REL_IMAGE, "media/bwm_watermark.png"
        ).encode("utf-8")
        doc_rels = _add_relationship(doc_rels, hdr_rel_id, _NS_REL_HEADER, "header_bwm.xml")
        overrides.append(("/word/header_bwm.xml", _HEADER_CT))

    # Also patch any existing default headers seamlessly
    for rel_target in existing_hdr_targets:
        clean_target = rel_target.lstrip("/")
        hdr_part = clean_target if clean_target.startswith("word/") else f"word/{clean_target}"
        if hdr_part not in items:
            continue
        hxml = items[hdr_part].decode("utf-8", errors="replace")
        if "BatchWatermarkOverlay" not in hxml:
            hxml = re.sub(r"(<w:hdr\b[^>]*>)", f"\\1{drawing_para}", hxml, count=1)
            items[hdr_part] = hxml.encode("utf-8")
        hdr_rels_part = str(Path(hdr_part).parent / "_rels" / f"{Path(hdr_part).name}.rels").replace("\\", "/")
        cur_rels = items.get(hdr_rels_part, b"").decode("utf-8", errors="replace") or None
        items[hdr_rels_part] = _add_relationship(cur_rels, img_rel_id, _NS_REL_IMAGE, "media/bwm_watermark.png").encode("utf-8")

    items["word/media/bwm_watermark.png"] = png_bytes
    items["word/document.xml"] = doc_xml.encode("utf-8")
    if doc_rels is not None:
        items["word/_rels/document.xml.rels"] = doc_rels.encode("utf-8")
    items["[Content_Types].xml"] = _ensure_png_in_content_types(ct_xml, overrides).encode("utf-8")

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in items.items():
            zout.writestr(name, data)
    return out_path


def _export_pptx_watermarked(src_path: Path, wm_config: WatermarkConfig, out_path: Path) -> Path:
    with zipfile.ZipFile(src_path, "r") as zin:
        items = {name: zin.read(name) for name in zin.namelist()}

    cx_emu, cy_emu = 12192000, 6858000
    if "ppt/presentation.xml" in items:
        proot = ET.fromstring(items["ppt/presentation.xml"])
        for el in proot.iter():
            if el.tag.endswith("}sldSz"):
                try:
                    cx_emu = int(el.attrib.get("cx") or cx_emu)
                    cy_emu = int(el.attrib.get("cy") or cy_emu)
                except ValueError:
                    pass

    w_px = 1280
    h_px = max(360, int(round(w_px * cy_emu / max(1, cx_emu))))
    overlay = build_watermark_overlay((w_px, h_px), wm_config, reference_size=(w_px, h_px))
    png_buf = io.BytesIO()
    overlay.save(png_buf, format="PNG", optimize=True)
    items["ppt/media/bwm_watermark.png"] = png_buf.getvalue()

    img_rel_id = "rIdBwmWm"
    slide_files = sorted(
        [n for n in items if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)],
        key=lambda s: int(re.search(r"(\d+)\.xml$", s).group(1)),
    )

    for idx, sname in enumerate(slide_files, start=1):
        sxml = items[sname].decode("utf-8", errors="replace")
        if "BatchWatermarkOverlay" not in sxml:
            pic_xml = (
                '<p:pic xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" '
                f'xmlns:r="{_NS_R}">'
                '<p:nvPicPr>'
                f'<p:cNvPr id="{990000 + idx}" name="BatchWatermarkOverlay"/>'
                '<p:cNvPicPr/><p:nvPr/>'
                '</p:nvPicPr>'
                '<p:blipFill>'
                f'<a:blip r:embed="{img_rel_id}"/>'
                '<a:stretch><a:fillRect/></a:stretch>'
                '</p:blipFill>'
                '<p:spPr>'
                f'<a:xfrm><a:off x="0" y="0"/><a:ext cx="{cx_emu}" cy="{cy_emu}"/></a:xfrm>'
                '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>'
                '</p:spPr>'
                '</p:pic>'
            )
            sxml = re.sub(r"(</p:spTree\s*>)", f"{pic_xml}\\1", sxml, count=1)
            items[sname] = sxml.encode("utf-8")

        rels_name = f"ppt/slides/_rels/{Path(sname).name}.rels"
        cur_rels = items.get(rels_name, b"").decode("utf-8", errors="replace") or None
        items[rels_name] = _add_relationship(
            cur_rels, img_rel_id, _NS_REL_IMAGE, "../media/bwm_watermark.png"
        ).encode("utf-8")

    ct_xml = items["[Content_Types].xml"].decode("utf-8", errors="replace")
    items["[Content_Types].xml"] = _ensure_png_in_content_types(ct_xml).encode("utf-8")

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in items.items():
            zout.writestr(name, data)
    return out_path


def _export_xlsx_watermarked(src_path: Path, wm_config: WatermarkConfig, out_path: Path) -> Path:
    with zipfile.ZipFile(src_path, "r") as zin:
        items = {name: zin.read(name) for name in zin.namelist()}

    overlay = build_watermark_overlay((1280, 860), wm_config, reference_size=(1280, 860))
    png_buf = io.BytesIO()
    overlay.save(png_buf, format="PNG", optimize=True)
    items["xl/media/bwm_watermark.png"] = png_buf.getvalue()

    img_rel_id = "rIdBwmWm"
    sheet_files = sorted(
        [n for n in items if re.fullmatch(r"xl/worksheets/sheet\d+\.xml", n)],
        key=lambda s: int(re.search(r"(\d+)\.xml$", s).group(1)),
    )

    for sname in sheet_files:
        sxml = items[sname].decode("utf-8", errors="replace")
        if "xmlns:r=" not in sxml:
            sxml = re.sub(r"(<worksheet\b)", f'\\1 xmlns:r="{_NS_R}"', sxml, count=1)

        pic_tag = f'<picture r:id="{img_rel_id}"/>'
        if re.search(r"<picture\b[^>]*/>", sxml):
            sxml = re.sub(r"<picture\b[^>]*/>", pic_tag, sxml, count=1)
        elif "<extLst" in sxml:
            sxml = re.sub(r"(<extLst\b)", f"{pic_tag}\\1", sxml, count=1)
        else:
            sxml = re.sub(r"(</worksheet\s*>)", f"{pic_tag}\\1", sxml, count=1)
        items[sname] = sxml.encode("utf-8")

        rels_name = f"xl/worksheets/_rels/{Path(sname).name}.rels"
        cur_rels = items.get(rels_name, b"").decode("utf-8", errors="replace") or None
        items[rels_name] = _add_relationship(
            cur_rels, img_rel_id, _NS_REL_IMAGE, "../media/bwm_watermark.png"
        ).encode("utf-8")

    ct_xml = items["[Content_Types].xml"].decode("utf-8", errors="replace")
    items["[Content_Types].xml"] = _ensure_png_in_content_types(ct_xml).encode("utf-8")

    with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for name, data in items.items():
            zout.writestr(name, data)
    return out_path


def _export_html_watermarked(src_path: Path, wm_config: WatermarkConfig, out_path: Path) -> Path:
    raw = _decode_text_bytes(src_path.read_bytes())
    # Strip any prior injected overlay before applying new one
    cleaned = re.sub(r'<div[^>]*data-bwm-watermark[^>]*>.*?</div>', "", raw, flags=re.IGNORECASE | re.S)
    cleaned = re.sub(r'<style[^>]*data-bwm-watermark[^>]*>.*?</style>', "", cleaned, flags=re.IGNORECASE | re.S)

    overlay = build_watermark_overlay((1440, 960), wm_config, reference_size=(1440, 960))
    buf = io.BytesIO()
    overlay.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")

    snippet = (
        '\n<style data-bwm-watermark="1">'
        '@media print { [data-bwm-watermark] { position: fixed !important; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; } }'
        '</style>\n'
        '<div data-bwm-watermark="1" aria-hidden="true" '
        f'style="position:fixed;inset:0;width:100vw;height:100vh;z-index:2147483647;pointer-events:none;'
        f'background:url(data:image/png;base64,{b64}) center/cover no-repeat;"></div>\n'
    )
    if re.search(r"</body\s*>", cleaned, re.IGNORECASE):
        out_html = re.sub(r"(</body\s*>)", snippet + r"\1", cleaned, count=1, flags=re.IGNORECASE)
    else:
        out_html = cleaned + snippet

    out_path.write_text(out_html, encoding="utf-8")
    return out_path


def export_single_document(
    src_path: Path,
    wm_config: WatermarkConfig,
    export_config: ExportConfig,
    *,
    progress_callback: Callable[[float], None] | None = None,
    is_cancelled: Callable[[], bool] | None = None,
) -> Path:
    """Export watermarked DOCX, PPTX, XLSX, HTML, or TXT/MD/CSV -> paginated PDF."""
    ext = src_path.suffix.lower()
    if ext == ".docx":
        w, h, _ = _extract_docx_data(src_path)
        orient = OrientationGroup.PORTRAIT if h > w else OrientationGroup.LANDSCAPE
        out_path = resolve_output_path(src_path, export_config, ".docx", orientation=orient)
        res = _export_docx_watermarked(src_path, wm_config, out_path)
        if progress_callback:
            progress_callback(1.0)
        return res

    if ext == ".pptx":
        out_path = resolve_output_path(src_path, export_config, ".pptx", orientation=OrientationGroup.LANDSCAPE)
        res = _export_pptx_watermarked(src_path, wm_config, out_path)
        if progress_callback:
            progress_callback(1.0)
        return res

    if ext == ".xlsx":
        out_path = resolve_output_path(src_path, export_config, ".xlsx", orientation=OrientationGroup.LANDSCAPE)
        res = _export_xlsx_watermarked(src_path, wm_config, out_path)
        if progress_callback:
            progress_callback(1.0)
        return res

    if ext in {".html", ".htm"}:
        out_path = resolve_output_path(src_path, export_config, ext, orientation=OrientationGroup.LANDSCAPE)
        res = _export_html_watermarked(src_path, wm_config, out_path)
        if progress_callback:
            progress_callback(1.0)
        return res

    # .txt / .md / .markdown / .csv -> crisp paginated watermarked multi-page PDF
    pages, orig_w, orig_h = _build_document_pages(src_path)
    overlay = build_watermark_overlay((orig_w, orig_h), wm_config, reference_size=(orig_w, orig_h))
    watermarked_pages: list[Image.Image] = []
    total = max(1, len(pages))
    for i, pg in enumerate(pages):
        if is_cancelled and is_cancelled():
            raise InterruptedError("cancelled")
        comp = Image.alpha_composite(pg, overlay).convert("RGB")
        watermarked_pages.append(comp)
        if progress_callback:
            progress_callback((i + 1) / total)

    out_path = resolve_output_path(src_path, export_config, ".pdf", orientation=OrientationGroup.PORTRAIT)
    watermarked_pages[0].save(
        out_path,
        "PDF",
        resolution=150.0,
        save_all=True,
        append_images=watermarked_pages[1:],
    )
    return out_path
