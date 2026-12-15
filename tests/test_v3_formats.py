"""Comprehensive unit & integration tests for BatchWatermark v3.0 formats:
- Mainstream images: SVG (vector keep + raster), animated GIF, animated WebP, HEIC, AVIF, ICO
- Creative Mode SVG sticker import & vector canvas export
- Multi-page & rotated PDF watermarking preserving selectable text
- Native OOXML Office documents (.docx, .pptx, .xlsx)
- Text / Markdown -> paginated A4 PDF and print-ready HTML overlays
"""

from __future__ import annotations

import io
import os
from pathlib import Path
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PIL import Image, ImageChops
from PySide6.QtWidgets import QApplication
from pypdf import PdfReader

from batch_watermark.creative_engine import export_creative_image
from batch_watermark.creative_library import image_file_to_asset
from batch_watermark.creative_models import CreativePlacement
from batch_watermark.document_engine import (
    create_document_preview_base,
    create_pdf_preview_base,
    export_single_document,
    export_single_pdf,
    render_document_page,
    render_pdf_page,
)
from batch_watermark.engine import (
    _ensure_heif_registered,
    create_preview_base,
    export_single_image,
    scan_media_files,
)
from batch_watermark.models import (
    ConflictPolicy,
    ExportConfig,
    LayoutMode,
    MediaType,
    OutputFormat,
    WatermarkConfig,
)


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


def _diff_pixels(img_a: Image.Image, img_b: Image.Image, threshold: int = 10) -> int:
    a = img_a.convert("RGB")
    b = img_b.convert("RGB")
    if a.size != b.size:
        b = b.resize(a.size, Image.Resampling.BILINEAR)
    diff = ImageChops.difference(a, b)
    raw = diff.tobytes()
    return sum(
        1
        for i in range(0, len(raw), 3)
        if raw[i] > threshold or raw[i + 1] > threshold or raw[i + 2] > threshold
    )


def _make_sample_svg(path: Path, w: int = 480, h: int = 320) -> Path:
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}">'
        f'<rect id="bgRect" x="0" y="0" width="{w}" height="{h}" fill="#1E3A8A"/>'
        f'<circle id="heroDot" cx="{w // 2}" cy="{h // 2}" r="64" fill="#FBBF24"/>'
        "</svg>"
    )
    path.write_text(svg, encoding="utf-8")
    return path


def _make_selectable_two_page_pdf(path: Path) -> Path:
    """Create a 2-page PDF with built-in Helvetica selectable text (page 2 rotated 90 deg)."""
    page1_stream = b"BT /F1 20 Tf 60 720 Td (CONFIDENTIAL PAGE 1 WATERMARK TEST) Tj ET"
    page2_stream = b"BT /F1 20 Tf 60 500 Td (CONFIDENTIAL PAGE 2 ROTATED TEST) Tj ET"

    objs = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R 4 0 R] /Count 2 >>\nendobj\n",
        b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Resources << /Font << /F1 5 0 R >> >> /Contents 6 0 R >>\nendobj\n",
        b"4 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Rotate 90 /Resources << /Font << /F1 5 0 R >> >> /Contents 7 0 R >>\nendobj\n",
        b"5 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"6 0 obj\n<< /Length {len(page1_stream)} >>\nstream\n".encode("ascii")
            + page1_stream
            + b"\nendstream\nendobj\n"
        ),
        (
            f"7 0 obj\n<< /Length {len(page2_stream)} >>\nstream\n".encode("ascii")
            + page2_stream
            + b"\nendstream\nendobj\n"
        ),
    ]
    buf = io.BytesIO()
    buf.write(b"%PDF-1.4\n")
    offs = [0]
    for obj in objs:
        offs.append(buf.tell())
        buf.write(obj)
    xref = buf.tell()
    buf.write(f"xref\n0 {len(offs)}\n0000000000 65535 f \n".encode("ascii"))
    for o in offs[1:]:
        buf.write(f"{o:010d} 00000 n \n".encode("ascii"))
    buf.write(f"trailer\n<< /Size {len(offs)} /Root 1 0 R >>\nstartxref\n{xref}\n%%EOF\n".encode("ascii"))
    path.write_bytes(buf.getvalue())
    return path


def _make_sample_docx(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        zf.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        )
        zf.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            "<w:body>"
            "<w:p><w:r><w:t>Confidential Word Clause 001</w:t></w:r></w:p>"
            "<w:sectPr><w:pgSz w:w=\"11906\" w:h=\"16838\"/></w:sectPr>"
            "</w:body></w:document>",
        )
    return path


def _make_sample_pptx(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            "</Types>",
        )
        zf.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main">'
            '<p:sldSz cx="12192000" cy="6858000"/>'
            "</p:presentation>",
        )
        for idx in (1, 2):
            zf.writestr(
                f"ppt/slides/slide{idx}.xml",
                '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
                '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
                'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                f"<p:cSld><p:spTree><p:sp><p:txBody><a:p><a:r><a:t>Pitch Deck Slide {idx}</a:t></a:r></a:p></p:txBody></p:sp></p:spTree></p:cSld>"
                "</p:sld>",
            )
    return path


def _make_sample_xlsx(path: Path) -> Path:
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            "</Types>",
        )
        zf.writestr(
            "xl/workbook.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheets><sheet name="Summary" sheetId="1"/><sheet name="Revenue" sheetId="2"/></sheets>'
            "</workbook>",
        )
        zf.writestr(
            "xl/worksheets/sheet1.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Quarter</t></is></c><c r="B1"><v>420</v></c></row></sheetData>'
            "</worksheet>",
        )
        zf.writestr(
            "xl/worksheets/sheet2.xml",
            '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
            '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
            '<sheetData><row r="1"><c r="A1" t="inlineStr"><is><t>Forecast</t></is></c><c r="B1"><v>999</v></c></row></sheetData>'
            "</worksheet>",
        )
    return path


def test_scan_media_files_covers_all_v3_formats(tmp_path: Path) -> None:
    _make_sample_svg(tmp_path / "vector.svg")
    _make_selectable_two_page_pdf(tmp_path / "contract.pdf")
    _make_sample_docx(tmp_path / "memo.docx")
    _make_sample_pptx(tmp_path / "deck.pptx")
    _make_sample_xlsx(tmp_path / "sheet.xlsx")
    (tmp_path / "notes.md").write_text("# Heading\nLine 1", encoding="utf-8")
    (tmp_path / "page.html").write_text("<html><body><h1>Hi</h1></body></html>", encoding="utf-8")
    (tmp_path / "anim.gif").write_bytes(b"GIF89a")
    (tmp_path / "photo.heic").write_bytes(b"fake")
    (tmp_path / "clip.mp4").write_bytes(b"mp4")
    (tmp_path / "ignored.bin").write_bytes(b"binary")

    found = scan_media_files([tmp_path], include_videos=True, include_documents=True)
    names = {p.name for p in found}
    assert names == {
        "vector.svg",
        "anim.gif",
        "photo.heic",
        "contract.pdf",
        "memo.docx",
        "deck.pptx",
        "sheet.xlsx",
        "notes.md",
        "page.html",
        "clip.mp4",
    }

    images_only = scan_media_files([tmp_path], include_videos=False, include_documents=False)
    assert {p.name for p in images_only} == {"vector.svg", "anim.gif", "photo.heic"}


def test_svg_vector_keep_original_and_raster_export(qapp: QApplication, tmp_path: Path) -> None:
    del qapp
    svg_path = _make_sample_svg(tmp_path / "icon.svg", w=480, h=320)
    base, ow, oh, fmt, _ = create_preview_base(svg_path)
    assert fmt == "SVG"
    # Small SVGs (< 512px) upscale cleanly to 1024px long edge while preserving aspect ratio
    assert (ow, oh) == (1024, 683)
    assert base.size == (640, 427)

    wm_cfg = WatermarkConfig(text="VECTOR WM", opacity=85, font_size=44, layout_mode=LayoutMode.TILED)

    out_dir = tmp_path / "out"
    out_svg = export_single_image(
        svg_path,
        wm_cfg,
        ExportConfig(output_dir=out_dir, output_format=OutputFormat.KEEP_ORIGINAL, conflict_policy=ConflictPolicy.OVERWRITE),
    )
    assert out_svg.suffix == ".svg"
    out_text = out_svg.read_text(encoding="utf-8")
    assert 'id="bgRect"' in out_text and 'id="heroDot"' in out_text
    assert "<image " in out_text and "data:image/png;base64," in out_text

    # Rasterizing the exported SVG proves the watermark altered pixels
    reopened, rw, rh, _, _ = create_preview_base(out_svg)
    assert (rw, rh) == (1024, 683)
    assert _diff_pixels(base, reopened) > 100

    out_png = export_single_image(
        svg_path,
        wm_cfg,
        ExportConfig(output_dir=out_dir, output_format=OutputFormat.PNG, conflict_policy=ConflictPolicy.OVERWRITE),
    )
    assert out_png.suffix == ".png"
    with Image.open(out_png) as png_im:
        assert png_im.size == (1024, 683)


def test_animated_gif_and_animated_webp_multiframe_preservation(tmp_path: Path) -> None:
    f1 = Image.new("RGBA", (220, 160), (20, 40, 90, 255))
    f2 = Image.new("RGBA", (220, 160), (80, 20, 90, 255))
    f3 = Image.new("RGBA", (220, 160), (20, 90, 60, 255))

    gif_path = tmp_path / "anim.gif"
    f1.save(gif_path, format="GIF", save_all=True, append_images=[f2, f3], duration=[80, 100, 120], loop=0)

    webp_path = tmp_path / "anim.webp"
    f1.save(webp_path, format="WEBP", save_all=True, append_images=[f2], duration=[90, 110], loop=0)

    wm_cfg = WatermarkConfig(text="FRAME CHECK", opacity=80, font_size=36, layout_mode=LayoutMode.TILED)
    out_dir = tmp_path / "out"

    out_gif = export_single_image(
        gif_path,
        wm_cfg,
        ExportConfig(output_dir=out_dir, output_format=OutputFormat.KEEP_ORIGINAL),
    )
    assert out_gif.suffix == ".gif"
    with Image.open(out_gif) as g_im:
        assert getattr(g_im, "is_animated", False)
        assert getattr(g_im, "n_frames", 1) == 3
        g_im.seek(1)
        assert _diff_pixels(f2, g_im) > 40

    out_webp = export_single_image(
        webp_path,
        wm_cfg,
        ExportConfig(output_dir=out_dir, output_format=OutputFormat.KEEP_ORIGINAL),
    )
    assert out_webp.suffix == ".webp"
    with Image.open(out_webp) as w_im:
        assert getattr(w_im, "is_animated", False)
        assert getattr(w_im, "n_frames", 1) == 2
        w_im.seek(1)
        assert _diff_pixels(f2, w_im) > 40


def test_heic_avif_and_ico_watermark_roundtrip(tmp_path: Path) -> None:
    _ensure_heif_registered()
    src = Image.new("RGB", (256, 256), (30, 70, 130))

    heic_path = tmp_path / "photo.heic"
    avif_path = tmp_path / "modern.avif"
    ico_path = tmp_path / "favicon.ico"
    src.save(heic_path, format="HEIF", quality=90)
    src.save(avif_path, format="AVIF", quality=85)
    src.save(ico_path, format="ICO", sizes=[(128, 128), (64, 64)])

    wm_cfg = WatermarkConfig(text="MODERN IMG", opacity=85, font_size=40, layout_mode=LayoutMode.TILED)
    out_dir = tmp_path / "out"

    for p, expected_ext in ((heic_path, ".heic"), (avif_path, ".avif"), (ico_path, ".ico")):
        out = export_single_image(
            p,
            wm_cfg,
            ExportConfig(output_dir=out_dir, output_format=OutputFormat.KEEP_ORIGINAL),
        )
        assert out.suffix == expected_ext
        assert out.stat().st_size > 200
        with Image.open(out) as check_im:
            assert _diff_pixels(src, check_im) > 40


def test_creative_mode_svg_sticker_and_svg_canvas_export(qapp: QApplication, tmp_path: Path) -> None:
    del qapp
    sticker_svg = _make_sample_svg(tmp_path / "sticker.svg", w=160, h=160)
    canvas_svg = _make_sample_svg(tmp_path / "artwork.svg", w=600, h=400)

    asset = image_file_to_asset(sticker_svg)
    assert asset.kind == "image"
    assert asset.image_data_url.startswith("data:image/png;base64,")

    placement = CreativePlacement(asset_id=asset.id, x=0.5, y=0.5, scale=0.35, opacity=90, rotation=15)
    out = export_creative_image(
        canvas_svg,
        [placement],
        {asset.id: asset},
        ExportConfig(output_dir=tmp_path / "creative_out", output_format=OutputFormat.KEEP_ORIGINAL),
    )
    assert out.suffix == ".svg"
    xml = out.read_text(encoding="utf-8")
    assert 'id="heroDot"' in xml
    assert "<image " in xml and "data:image/png;base64," in xml


def test_pdf_multipage_and_rotated_selectable_text_preserved(tmp_path: Path) -> None:
    pdf_path = _make_selectable_two_page_pdf(tmp_path / "contract.pdf")

    prev0, ow, oh, fmt, _, pg_cnt = create_pdf_preview_base(pdf_path, max_edge=640)
    assert fmt == "PDF"
    assert pg_cnt == 2
    assert oh > ow  # Page 1 is portrait A4

    orig_p1, _, _, _ = render_pdf_page(pdf_path, page_index=0, max_edge=600)
    orig_p2, _, _, _ = render_pdf_page(pdf_path, page_index=1, max_edge=600)

    wm_cfg = WatermarkConfig(text="INTERNAL COPY", opacity=75, font_size=46, layout_mode=LayoutMode.TILED)
    out_pdf = export_single_pdf(
        pdf_path,
        wm_cfg,
        ExportConfig(output_dir=tmp_path / "out_pdf"),
    )
    assert out_pdf.suffix == ".pdf"

    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) == 2
    assert "CONFIDENTIAL PAGE 1 WATERMARK TEST" in (reader.pages[0].extract_text() or "")
    assert "CONFIDENTIAL PAGE 2 ROTATED TEST" in (reader.pages[1].extract_text() or "")

    wm_p1, _, _, _ = render_pdf_page(out_pdf, page_index=0, max_edge=600)
    wm_p2, _, _, _ = render_pdf_page(out_pdf, page_index=1, max_edge=600)
    assert _diff_pixels(orig_p1, wm_p1) > 200
    assert _diff_pixels(orig_p2, wm_p2) > 200


def test_office_docx_pptx_xlsx_native_ooxml_watermark(tmp_path: Path) -> None:
    docx_path = _make_sample_docx(tmp_path / "report.docx")
    pptx_path = _make_sample_pptx(tmp_path / "slides.pptx")
    xlsx_path = _make_sample_xlsx(tmp_path / "budget.xlsx")

    # Verify previews & multi-page counts
    _, _, _, fmt_d, _, cnt_d = create_document_preview_base(docx_path)
    assert fmt_d == "DOCX" and cnt_d >= 1
    _, _, _, fmt_p, _, cnt_p = create_document_preview_base(pptx_path)
    assert fmt_p == "PPTX" and cnt_p == 2
    s2_img, _, _, _ = render_document_page(pptx_path, page_index=1, max_edge=640)
    assert s2_img.width > s2_img.height
    _, _, _, fmt_x, _, cnt_x = create_document_preview_base(xlsx_path)
    assert fmt_x == "XLSX" and cnt_x == 2

    wm_cfg = WatermarkConfig(text="TOP SECRET", opacity=65, font_size=42, layout_mode=LayoutMode.TILED)
    out_cfg = ExportConfig(output_dir=tmp_path / "out_office")

    # 1. DOCX
    out_docx = export_single_document(docx_path, wm_cfg, out_cfg)
    assert out_docx.suffix == ".docx"
    with zipfile.ZipFile(out_docx, "r") as zf:
        names = set(zf.namelist())
        assert "word/media/bwm_watermark.png" in names
        assert "word/header_bwm.xml" in names
        doc_xml = zf.read("word/document.xml").decode("utf-8")
        assert "Confidential Word Clause 001" in doc_xml
        assert "rIdBwmHdr" in doc_xml

    # 2. PPTX
    out_pptx = export_single_document(pptx_path, wm_cfg, out_cfg)
    assert out_pptx.suffix == ".pptx"
    with zipfile.ZipFile(out_pptx, "r") as zf:
        names = set(zf.namelist())
        assert "ppt/media/bwm_watermark.png" in names
        for idx in (1, 2):
            sxml = zf.read(f"ppt/slides/slide{idx}.xml").decode("utf-8")
            assert f"Pitch Deck Slide {idx}" in sxml
            assert "BatchWatermarkOverlay" in sxml
            assert f"ppt/slides/_rels/slide{idx}.xml.rels" in names

    # 3. XLSX
    out_xlsx = export_single_document(xlsx_path, wm_cfg, out_cfg)
    assert out_xlsx.suffix == ".xlsx"
    with zipfile.ZipFile(out_xlsx, "r") as zf:
        names = set(zf.namelist())
        assert "xl/media/bwm_watermark.png" in names
        for idx in (1, 2):
            sxml = zf.read(f"xl/worksheets/sheet{idx}.xml").decode("utf-8")
            assert '<picture r:id="rIdBwmWm"/>' in sxml
            assert f"xl/worksheets/_rels/sheet{idx}.xml.rels" in names


def test_text_markdown_to_pdf_and_html_fixed_overlay(tmp_path: Path) -> None:
    md_path = tmp_path / "readme.md"
    md_path.write_text("# Design Spec\n" + "\n".join(f"Paragraph line {i}: confidential" for i in range(60)), encoding="utf-8")
    html_path = tmp_path / "notice.html"
    html_path.write_text("<html><head><title>Notice</title></head><body><h1>Important Notice</h1></body></html>", encoding="utf-8")

    wm_cfg = WatermarkConfig(text="INTERNAL DOC", opacity=70, font_size=40, layout_mode=LayoutMode.TILED)
    out_cfg = ExportConfig(output_dir=tmp_path / "out_text")

    out_pdf = export_single_document(md_path, wm_cfg, out_cfg)
    assert out_pdf.suffix == ".pdf"
    reader = PdfReader(str(out_pdf))
    assert len(reader.pages) >= 2

    out_html = export_single_document(html_path, wm_cfg, out_cfg)
    assert out_html.suffix == ".html"
    html_txt = out_html.read_text(encoding="utf-8")
    assert "<h1>Important Notice</h1>" in html_txt
    assert "data-bwm-watermark" in html_txt and "data:image/png;base64," in html_txt
