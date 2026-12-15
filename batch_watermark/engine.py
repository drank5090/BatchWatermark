"""Core Pillow watermarking engine with exact WYSIWYG preview/export scaling."""

from __future__ import annotations

import base64
from functools import lru_cache
import io
import math
import os
from pathlib import Path
import re
import threading
from typing import Iterable
import xml.etree.ElementTree as ET

from PIL import Image, ImageColor, ImageDraw, ImageOps, ImageSequence

from .fonts import load_truetype_font, resolve_font_path
from .models import (
    AnchorPosition,
    ConflictPolicy,
    ExportConfig,
    LayoutMode,
    OrientationGroup,
    OutputFormat,
    SUPPORTED_DOCUMENT_EXTENSIONS,
    SUPPORTED_INPUT_EXTENSIONS,
    SUPPORTED_MEDIA_EXTENSIONS,
    SUPPORTED_PDF_EXTENSIONS,
    WatermarkConfig,
    WatermarkType,
)


PREVIEW_MAX_EDGE = 640

_HEIF_LOCK = threading.Lock()
_HEIF_READY = False
_QT_APP_LOCK = threading.Lock()
_QT_OFFSCREEN_APP = None


def _ensure_heif_registered() -> bool:
    """Register pillow-heif opener/saver lazily and idempotently."""
    global _HEIF_READY
    if _HEIF_READY:
        return True
    with _HEIF_LOCK:
        if _HEIF_READY:
            return True
        try:
            import pillow_heif

            pillow_heif.register_heif_opener()
            _HEIF_READY = True
        except Exception:  # noqa: BLE001
            _HEIF_READY = False
    return _HEIF_READY


_ensure_heif_registered()


def _ensure_qt_gui_app() -> None:
    """Ensure a QGuiApplication exists when rendering SVG in headless/worker contexts."""
    global _QT_OFFSCREEN_APP
    from PySide6.QtGui import QGuiApplication

    if QGuiApplication.instance() is not None:
        return
    with _QT_APP_LOCK:
        if QGuiApplication.instance() is None:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            _QT_OFFSCREEN_APP = QGuiApplication([])


def _parse_svg_number(raw: str | None) -> float | None:
    if not raw:
        return None
    s = raw.strip().lower()
    if s.endswith("%"):
        return None
    m = re.match(r"^\s*([+-]?\d+(?:\.\d+)?)\s*(px|pt|pc|mm|cm|in)?", s)
    if not m:
        return None
    val = float(m.group(1))
    unit = m.group(2) or "px"
    scale = {
        "px": 1.0,
        "pt": 96.0 / 72.0,
        "pc": 16.0,
        "in": 96.0,
        "cm": 96.0 / 2.54,
        "mm": 96.0 / 25.4,
    }.get(unit, 1.0)
    return val * scale


def _parse_svg_dimensions(svg_bytes: bytes) -> tuple[int, int, tuple[float, float, float, float]]:
    """Return (raster_w, raster_h, (vb_x, vb_y, vb_w, vb_h)) for an SVG document."""
    vb_x = 0.0
    vb_y = 0.0
    vb_w = 1000.0
    vb_h = 1000.0
    attr_w: float | None = None
    attr_h: float | None = None

    try:
        root = ET.fromstring(svg_bytes)
        attr_w = _parse_svg_number(root.get("width"))
        attr_h = _parse_svg_number(root.get("height"))
        vb_raw = root.get("viewBox") or root.get("viewbox")
        if vb_raw:
            parts = [p for p in re.split(r"[\s,]+", vb_raw.strip()) if p]
            if len(parts) == 4:
                vx, vy, vw, vh = (float(x) for x in parts)
                if vw > 0 and vh > 0:
                    vb_x, vb_y, vb_w, vb_h = vx, vy, vw, vh
        elif attr_w and attr_h and attr_w > 0 and attr_h > 0:
            vb_w, vb_h = attr_w, attr_h
    except Exception:  # noqa: BLE001
        pass

    nat_w = attr_w if (attr_w and attr_w > 0) else vb_w
    nat_h = attr_h if (attr_h and attr_h > 0) else vb_h
    if nat_w <= 0 or nat_h <= 0:
        nat_w, nat_h = 1000.0, 1000.0

    # Ensure crisp raster dimensions clamped to [64, 4096]
    max_nat = max(nat_w, nat_h)
    scale = 1.0
    if max_nat < 512:
        scale = 1024.0 / max_nat
    elif max_nat > 4096:
        scale = 4096.0 / max_nat

    rw = max(64, min(4096, int(round(nat_w * scale))))
    rh = max(64, min(4096, int(round(nat_h * scale))))
    return rw, rh, (vb_x, vb_y, vb_w, vb_h)


def _render_svg_to_pil(path: Path, max_edge: int | None = None) -> Image.Image:
    """Rasterize an SVG file into an RGBA Pillow image using QtSvg."""
    from PySide6.QtCore import QByteArray
    from PySide6.QtGui import QImage, QPainter
    from PySide6.QtSvg import QSvgRenderer

    svg_bytes = path.read_bytes()
    rw, rh, _ = _parse_svg_dimensions(svg_bytes)
    if max_edge and max(rw, rh) > max_edge:
        scale = max_edge / max(rw, rh)
        rw = max(1, int(round(rw * scale)))
        rh = max(1, int(round(rh * scale)))

    _ensure_qt_gui_app()
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    if not renderer.isValid():
        raise ValueError(f"无法解析 SVG 文件：{path.name}")

    qimg = QImage(rw, rh, QImage.Format.Format_RGBA8888)
    qimg.fill(0)
    painter = QPainter(qimg)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, True)
    renderer.render(painter)
    painter.end()

    bpl = qimg.bytesPerLine()
    raw_bytes = bytes(qimg.constBits())[: bpl * rh]
    return Image.frombytes("RGBA", (rw, rh), raw_bytes, "raw", "RGBA", bpl, 1).copy()


def _scan_files_by_extensions(
    paths: Iterable[Path],
    allowed_exts: set[str],
    recursive: bool = True,
) -> list[Path]:
    result: list[Path] = []
    seen: set[str] = set()

    def _add_file(fp: Path) -> None:
        if fp.suffix.lower() not in allowed_exts:
            return
        try:
            key = str(fp.resolve()).lower()
        except OSError:
            key = str(fp).lower()
        if key not in seen:
            seen.add(key)
            result.append(fp)

    for p in paths:
        p = Path(p)
        if p.is_file():
            _add_file(p)
        elif p.is_dir():
            iterator = p.rglob("*") if recursive else p.iterdir()
            try:
                children = sorted(iterator, key=lambda x: str(x).lower())
            except OSError:
                children = []
            for child in children:
                if child.is_file():
                    _add_file(child)
    return result


def scan_image_files(paths: Iterable[Path], recursive: bool = True) -> list[Path]:
    """Collect supported image files from file/directory paths, deduplicated in order."""
    return _scan_files_by_extensions(paths, set(SUPPORTED_INPUT_EXTENSIONS), recursive=recursive)


def scan_media_files(
    paths: Iterable[Path],
    recursive: bool = True,
    include_videos: bool = True,
    include_documents: bool = True,
) -> list[Path]:
    """Collect supported image (and optionally video / PDF / document) files from paths."""
    allowed = set(SUPPORTED_INPUT_EXTENSIONS)
    if include_videos:
        allowed.update(SUPPORTED_MEDIA_EXTENSIONS)
        if not include_documents:
            allowed -= set(SUPPORTED_PDF_EXTENSIONS) | set(SUPPORTED_DOCUMENT_EXTENSIONS)
    elif include_documents:
        allowed.update(SUPPORTED_PDF_EXTENSIONS)
        allowed.update(SUPPORTED_DOCUMENT_EXTENSIONS)
    return _scan_files_by_extensions(paths, allowed, recursive=recursive)


def load_image_oriented(path: Path) -> tuple[Image.Image, str, bytes | None]:
    """Open an image, apply EXIF orientation, and return (image, orig_format, normalized_exif)."""
    if path.suffix.lower() == ".svg":
        rgba = _render_svg_to_pil(path)
        return rgba, "SVG", None

    _ensure_heif_registered()
    with Image.open(path) as img:
        orig_format = (img.format or "").upper()
        had_exif = bool(img.info.get("exif"))
        # Transpose FIRST before touching EXIF tags (img.getexif() is cached on img!)
        transposed = ImageOps.exif_transpose(img)
        if transposed is None:
            transposed = img.copy()
        else:
            transposed = transposed.copy()

        exif_bytes: bytes | None = None
        if had_exif or transposed.info.get("exif"):
            try:
                exif = transposed.getexif()
                exif[274] = 1  # Pixels are already oriented upright
                exif_bytes = exif.tobytes()
            except Exception:  # noqa: BLE001
                exif_bytes = None
    return transposed, orig_format, exif_bytes


def create_preview_base(
    path: Path,
    max_edge: int = PREVIEW_MAX_EDGE,
) -> tuple[Image.Image, int, int, str, int]:
    """Load an image and return (rgba_preview_base, orig_w, orig_h, orig_format, file_size)."""
    file_size = path.stat().st_size if path.exists() else 0
    img, orig_format, _ = load_image_oriented(path)
    orig_w, orig_h = img.size

    if max(orig_w, orig_h) > max_edge:
        scale = max_edge / max(orig_w, orig_h)
        new_w = max(1, int(round(orig_w * scale)))
        new_h = max(1, int(round(orig_h * scale)))
        img = img.resize((new_w, new_h), Image.Resampling.LANCZOS)

    rgba = img.convert("RGBA")
    return rgba, orig_w, orig_h, orig_format, file_size


def _parse_hex_rgba(hex_color: str, alpha: int = 255) -> tuple[int, int, int, int]:
    try:
        r, g, b = ImageColor.getrgb(hex_color)[:3]
    except ValueError:
        r, g, b = 255, 255, 255
    return (r, g, b, max(0, min(255, int(alpha))))


@lru_cache(maxsize=16)
def _load_logo_cached(logo_path: str, mtime_ns: int) -> Image.Image | None:
    """Load and cache logo watermark as RGBA."""
    del mtime_ns  # Used only as cache invalidation key
    try:
        with Image.open(logo_path) as im:
            im = ImageOps.exif_transpose(im)
            return im.convert("RGBA")
    except OSError:
        return None


def _get_logo_image(logo_path: str) -> Image.Image | None:
    if not logo_path:
        return None
    p = Path(logo_path)
    if not p.is_file():
        return None
    try:
        stat = p.stat()
    except OSError:
        return None
    return _load_logo_cached(str(p), stat.st_mtime_ns)


def _scale_alpha(img: Image.Image, opacity_percent: int) -> Image.Image:
    """Multiply the alpha channel of an RGBA image by opacity_percent / 100."""
    factor = max(0.0, min(1.0, opacity_percent / 100.0))
    if factor >= 0.999:
        return img
    out = img.copy()
    alpha = out.getchannel("A")
    alpha = alpha.point(lambda a: int(round(a * factor)))
    out.putalpha(alpha)
    return out


def _build_text_stamp(
    config: WatermarkConfig,
    canvas_w: int,
    canvas_h: int,
    ref_w: int,
    ref_h: int,
) -> Image.Image | None:
    """Render an unrotated RGBA text stamp scaled accurately for canvas vs reference size."""
    text = config.text
    if not text or not text.strip():
        return None

    preview_ratio = canvas_w / max(1, ref_w)
    ref_short = min(ref_w, ref_h)

    if config.proportional_size:
        target_font_px = config.font_size * (ref_short / 1000.0) * preview_ratio
        unit_scale = (ref_short / 1000.0) * preview_ratio
    else:
        target_font_px = config.font_size * preview_ratio
        unit_scale = preview_ratio

    font_px = max(6, int(round(target_font_px)))
    font_path = resolve_font_path(config.font_name, config.custom_font_path)
    font = load_truetype_font(font_path, font_px)

    stroke_w = max(0, int(round(config.stroke_width * unit_scale))) if config.stroke_enabled else 0
    if config.stroke_enabled and config.stroke_width > 0 and stroke_w == 0:
        stroke_w = 1

    shadow_off = max(0, int(round(config.shadow_offset * unit_scale))) if config.shadow_enabled else 0
    if config.shadow_enabled and config.shadow_offset > 0 and shadow_off == 0:
        shadow_off = 1

    spacing_px = max(0, int(round(font_px * max(0.0, config.line_spacing - 1.0))))

    dummy = Image.new("RGBA", (1, 1), (0, 0, 0, 0))
    dummy_draw = ImageDraw.Draw(dummy)
    bbox = dummy_draw.multiline_textbbox(
        (0, 0),
        text,
        font=font,
        spacing=spacing_px,
        stroke_width=stroke_w,
        align="center",
    )
    text_w = max(1, int(math.ceil(bbox[2] - bbox[0])))
    text_h = max(1, int(math.ceil(bbox[3] - bbox[1])))

    pad = stroke_w + 4
    stamp_w = text_w + pad * 2 + shadow_off
    stamp_h = text_h + pad * 2 + shadow_off

    stamp = Image.new("RGBA", (stamp_w, stamp_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(stamp)

    draw_x = pad - bbox[0]
    draw_y = pad - bbox[1]

    if shadow_off > 0:
        shadow_rgba = _parse_hex_rgba(config.shadow_color, alpha=165)
        draw.multiline_text(
            (draw_x + shadow_off, draw_y + shadow_off),
            text,
            font=font,
            fill=shadow_rgba,
            spacing=spacing_px,
            align="center",
            stroke_width=stroke_w,
            stroke_fill=shadow_rgba if stroke_w > 0 else None,
        )

    fill_rgba = _parse_hex_rgba(config.text_color, alpha=255)
    stroke_rgba = _parse_hex_rgba(config.stroke_color, alpha=255) if stroke_w > 0 else None
    draw.multiline_text(
        (draw_x, draw_y),
        text,
        font=font,
        fill=fill_rgba,
        spacing=spacing_px,
        align="center",
        stroke_width=stroke_w,
        stroke_fill=stroke_rgba,
    )

    return _scale_alpha(stamp, config.opacity)


def _build_logo_stamp(
    config: WatermarkConfig,
    canvas_w: int,
    canvas_h: int,
    ref_w: int,
    ref_h: int,
) -> Image.Image | None:
    """Render an unrotated RGBA logo stamp scaled accurately for canvas vs reference size."""
    logo = _get_logo_image(config.logo_path)
    if logo is None:
        return None

    preview_ratio = canvas_w / max(1, ref_w)
    scale_pct = max(1, min(300, int(config.logo_scale_percent)))

    if config.proportional_size:
        target_w = max(8, int(round(ref_w * (scale_pct / 100.0) * preview_ratio)))
    else:
        target_w = max(8, int(round(logo.width * (scale_pct / 100.0) * preview_ratio)))

    aspect = logo.height / max(1, logo.width)
    target_h = max(8, int(round(target_w * aspect)))

    resized = logo.resize((target_w, target_h), Image.Resampling.LANCZOS)
    return _scale_alpha(resized, config.opacity)


def _alpha_composite_clipped(
    canvas: Image.Image,
    stamp: Image.Image,
    x: int,
    y: int,
) -> None:
    """Composite `stamp` onto `canvas` at `(x, y)` with safe boundary clipping."""
    cw, ch = canvas.size
    sw, sh = stamp.size

    if x >= cw or y >= ch or x + sw <= 0 or y + sh <= 0:
        return

    dest_x = max(0, x)
    dest_y = max(0, y)
    src_x = max(0, -x)
    src_y = max(0, -y)

    canvas.alpha_composite(stamp, dest=(dest_x, dest_y), source=(src_x, src_y))


def _compute_single_position(
    canvas_w: int,
    canvas_h: int,
    stamp_w: int,
    stamp_h: int,
    config: WatermarkConfig,
) -> tuple[int, int]:
    """Compute top-left coordinates for single watermark mode."""
    margin_x = canvas_w * (config.margin_x_percent / 100.0)
    margin_y = canvas_h * (config.margin_y_percent / 100.0)

    anchor = config.anchor
    if anchor in (AnchorPosition.TOP_LEFT, AnchorPosition.MIDDLE_LEFT, AnchorPosition.BOTTOM_LEFT):
        x = margin_x
    elif anchor in (AnchorPosition.TOP_CENTER, AnchorPosition.CENTER, AnchorPosition.BOTTOM_CENTER):
        x = (canvas_w - stamp_w) / 2.0
    else:
        x = canvas_w - stamp_w - margin_x

    if anchor in (AnchorPosition.TOP_LEFT, AnchorPosition.TOP_CENTER, AnchorPosition.TOP_RIGHT):
        y = margin_y
    elif anchor in (AnchorPosition.MIDDLE_LEFT, AnchorPosition.CENTER, AnchorPosition.MIDDLE_RIGHT):
        y = (canvas_h - stamp_h) / 2.0
    else:
        y = canvas_h - stamp_h - margin_y

    x += canvas_w * (config.offset_x_percent / 100.0)
    y += canvas_h * (config.offset_y_percent / 100.0)

    return int(round(x)), int(round(y))


def build_watermark_overlay(
    canvas_size: tuple[int, int],
    config: WatermarkConfig,
    reference_size: tuple[int, int] | None = None,
) -> Image.Image:
    """Build a standalone transparent RGBA watermark overlay matching `canvas_size`.

    Shared by both image watermarking and video FFmpeg overlay compositing for 100% WYSIWYG parity.
    """
    canvas_w, canvas_h = max(1, int(canvas_size[0])), max(1, int(canvas_size[1]))
    ref_w, ref_h = reference_size if reference_size else (canvas_w, canvas_h)

    overlay = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    if config.opacity <= 0:
        return overlay

    if config.watermark_type == WatermarkType.TEXT:
        stamp = _build_text_stamp(config, canvas_w, canvas_h, ref_w, ref_h)
    else:
        stamp = _build_logo_stamp(config, canvas_w, canvas_h, ref_w, ref_h)

    if stamp is None:
        return overlay

    orig_sw, orig_sh = stamp.size
    angle = float(config.rotation)
    if abs(angle) > 0.01:
        rot_stamp = stamp.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    else:
        rot_stamp = stamp

    rw, rh = rot_stamp.size

    if config.layout_mode == LayoutMode.SINGLE:
        px, py = _compute_single_position(canvas_w, canvas_h, rw, rh, config)
        _alpha_composite_clipped(overlay, rot_stamp, px, py)
    else:
        preview_ratio = canvas_w / max(1, ref_w)
        ref_short = min(ref_w, ref_h)
        if config.proportional_size:
            unit_scale = (ref_short / 1000.0) * preview_ratio
        else:
            unit_scale = preview_ratio

        gap_x = max(0.0, config.tile_spacing_x * unit_scale)
        gap_y = max(0.0, config.tile_spacing_y * unit_scale)

        step_x = max(12.0, orig_sw + gap_x)
        step_y = max(12.0, orig_sh + gap_y)

        rad = math.radians(angle)
        cos_a = math.cos(rad)
        sin_a = math.sin(rad)

        ux, uy = cos_a, -sin_a
        vx, vy = sin_a, cos_a

        cx_canvas = canvas_w / 2.0 + canvas_w * (config.offset_x_percent / 100.0)
        cy_canvas = canvas_h / 2.0 + canvas_h * (config.offset_y_percent / 100.0)

        radius = math.hypot(canvas_w, canvas_h) * 0.55 + max(rw, rh)
        max_i = min(80, int(math.ceil(radius / step_x)) + 1)
        max_j = min(80, int(math.ceil(radius / step_y)) + 1)

        half_rw = rw / 2.0
        half_rh = rh / 2.0

        for j in range(-max_j, max_j + 1):
            stagger_shift = 0.5 if (config.tile_stagger and (j % 2 != 0)) else 0.0
            for i in range(-max_i, max_i + 1):
                lx = (i + stagger_shift) * step_x
                ly = j * step_y

                center_x = cx_canvas + lx * ux + ly * vx
                center_y = cy_canvas + lx * uy + ly * vy

                px = int(round(center_x - half_rw))
                py = int(round(center_y - half_rh))

                if px >= canvas_w or py >= canvas_h or px + rw <= 0 or py + rh <= 0:
                    continue
                _alpha_composite_clipped(overlay, rot_stamp, px, py)

    return overlay


def apply_watermark(
    base_image: Image.Image,
    config: WatermarkConfig,
    reference_size: tuple[int, int] | None = None,
) -> Image.Image:
    """Apply configured watermark onto `base_image` and return a new RGBA image."""
    base_rgba = base_image if base_image.mode == "RGBA" else base_image.convert("RGBA")
    if config.opacity <= 0:
        return base_rgba.copy()

    overlay = build_watermark_overlay(base_rgba.size, config, reference_size=reference_size)
    return Image.alpha_composite(base_rgba, overlay)


def _resolve_target_format_and_ext(src_path: Path, orig_format: str, out_format: OutputFormat) -> tuple[str, str]:
    """Return (PIL_format_or_special, file_extension_with_dot)."""
    if out_format == OutputFormat.PNG:
        return "PNG", ".png"
    if out_format == OutputFormat.JPEG:
        return "JPEG", ".jpg"
    if out_format == OutputFormat.WEBP:
        return "WEBP", ".webp"

    ext = src_path.suffix.lower()
    fmt_map = {
        ".jpg": ("JPEG", ".jpg"),
        ".jpeg": ("JPEG", ".jpeg"),
        ".jpe": ("JPEG", ".jpe"),
        ".jfif": ("JPEG", ".jfif"),
        ".png": ("PNG", ".png"),
        ".gif": ("GIF", ".gif"),
        ".webp": ("WEBP", ".webp"),
        ".svg": ("SVG", ".svg"),
        ".heic": ("HEIF", ".heic"),
        ".heif": ("HEIF", ".heif"),
        ".avif": ("AVIF", ".avif"),
        ".bmp": ("BMP", ".bmp"),
        ".tif": ("TIFF", ".tif"),
        ".tiff": ("TIFF", ".tiff"),
        ".ico": ("ICO", ".ico"),
    }
    if ext in fmt_map:
        return fmt_map[ext]
    if orig_format in {"JPEG", "PNG", "WEBP", "BMP", "TIFF", "GIF", "AVIF", "HEIF", "ICO"}:
        default_ext = ".jpg" if orig_format == "JPEG" else f".{orig_format.lower()}"
        return orig_format, default_ext
    return "PNG", ".png"


def _export_svg_with_overlay(
    src_path: Path,
    overlay_rgba: Image.Image,
    out_path: Path,
) -> Path:
    """Inject a full-canvas rasterized watermark overlay inside the SVG root preserving vector geometry."""
    svg_text = src_path.read_text(encoding="utf-8", errors="replace")
    _, _, (vb_x, vb_y, vb_w, vb_h) = _parse_svg_dimensions(svg_text.encode("utf-8"))

    buf = io.BytesIO()
    overlay_rgba.save(buf, format="PNG", optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode("ascii")
    img_tag = (
        f'\n  <image id="bwm-watermark-overlay" href="data:image/png;base64,{b64}" '
        f'x="{vb_x:g}" y="{vb_y:g}" width="{vb_w:g}" height="{vb_h:g}" '
        f'preserveAspectRatio="none" style="pointer-events:none;" />\n'
    )
    if re.search(r"</svg\s*>", svg_text, re.IGNORECASE):
        patched = re.sub(r"(</svg\s*>)", img_tag + r"\1", svg_text, count=1, flags=re.IGNORECASE)
    else:
        patched = svg_text + img_tag
    out_path.write_text(patched, encoding="utf-8")
    return out_path


def _save_composited_image(
    composited_rgba: Image.Image,
    out_path: Path,
    pil_fmt: str,
    export_config: ExportConfig,
    *,
    exif_bytes: bytes | None = None,
    orig_mode: str = "RGBA",
) -> Path:
    """Save an already-watermarked RGBA Pillow image respecting target format quirks."""
    _ensure_heif_registered()
    save_kwargs: dict[str, object] = {}

    if pil_fmt in {"JPEG", "BMP"}:
        bg = Image.new("RGB", composited_rgba.size, (255, 255, 255))
        bg.paste(composited_rgba, mask=composited_rgba.getchannel("A"))
        to_save = bg
    elif pil_fmt == "TIFF":
        to_save = composited_rgba if orig_mode in {"RGBA", "LA", "PA"} else composited_rgba.convert("RGB")
    elif pil_fmt == "GIF":
        to_save = composited_rgba
    elif pil_fmt == "ICO":
        # ICO caps dimensions cleanly at <= 256px
        w, h = composited_rgba.size
        if max(w, h) > 256:
            scale = 256.0 / max(w, h)
            to_save = composited_rgba.resize(
                (max(1, int(round(w * scale))), max(1, int(round(h * scale)))),
                Image.Resampling.LANCZOS,
            )
        else:
            to_save = composited_rgba
        save_kwargs["sizes"] = [to_save.size]
    else:
        to_save = composited_rgba

    if pil_fmt == "JPEG":
        save_kwargs["quality"] = max(1, min(100, int(export_config.quality)))
        save_kwargs["subsampling"] = 0
        save_kwargs["optimize"] = True
        if export_config.keep_exif and exif_bytes:
            save_kwargs["exif"] = exif_bytes
    elif pil_fmt in {"WEBP", "AVIF", "HEIF"}:
        save_kwargs["quality"] = max(1, min(100, int(export_config.quality)))
        if pil_fmt == "WEBP":
            save_kwargs["method"] = 4
        if export_config.keep_exif and exif_bytes and pil_fmt in {"WEBP", "HEIF"}:
            save_kwargs["exif"] = exif_bytes
    elif pil_fmt == "PNG":
        save_kwargs["optimize"] = True

    try:
        to_save.save(out_path, format=pil_fmt, **save_kwargs)
    except Exception:
        if pil_fmt == "HEIF":
            # Fallback to lossless PNG inside .png if encoder fails on unusual color profile
            fallback_path = out_path.with_suffix(".png")
            composited_rgba.save(fallback_path, format="PNG", optimize=True)
            return fallback_path
        raise
    return out_path


def _export_animated_frames(
    src_path: Path,
    overlay_fn,
    out_path: Path,
    pil_fmt: str,
    export_config: ExportConfig,
) -> Path | None:
    """If src_path is multi-frame animated GIF/WebP, watermark every frame cleanly."""
    if pil_fmt not in {"GIF", "WEBP"} or src_path.suffix.lower() not in {".gif", ".webp"}:
        return None
    _ensure_heif_registered()
    with Image.open(src_path) as im:
        n_frames = getattr(im, "n_frames", 1)
        if n_frames <= 1:
            return None
        orig_w, orig_h = im.size
        overlay = overlay_fn((orig_w, orig_h))
        loop = im.info.get("loop", 0)
        frames: list[Image.Image] = []
        durations: list[int] = []
        for frame in ImageSequence.Iterator(im):
            durations.append(int(frame.info.get("duration", im.info.get("duration", 100)) or 100))
            fr_rgba = frame.convert("RGBA")
            if fr_rgba.size != overlay.size:
                fr_rgba = fr_rgba.resize(overlay.size, Image.Resampling.LANCZOS)
            composited = Image.alpha_composite(fr_rgba, overlay)
            frames.append(composited)

    if not frames:
        return None

    save_kwargs: dict[str, object] = {
        "save_all": True,
        "append_images": frames[1:],
        "duration": durations,
        "loop": loop,
    }
    if pil_fmt == "GIF":
        save_kwargs["disposal"] = 2
    elif pil_fmt == "WEBP":
        save_kwargs["quality"] = max(1, min(100, int(export_config.quality)))

    frames[0].save(out_path, format=pil_fmt, **save_kwargs)
    return out_path


def resolve_output_path(
    src_path: Path,
    export_config: ExportConfig,
    ext: str,
    orientation: OrientationGroup | None = None,
) -> Path:
    """Compute final output file path respecting orientation isolation & conflict policy."""
    out_dir = Path(export_config.output_dir)
    if export_config.isolate_orientation and orientation is not None:
        sub = (
            export_config.portrait_subfolder
            if orientation == OrientationGroup.PORTRAIT
            else export_config.landscape_subfolder
        )
        out_dir = out_dir / (sub.strip() or ("竖版" if orientation == OrientationGroup.PORTRAIT else "横版"))

    out_dir.mkdir(parents=True, exist_ok=True)

    stem = f"{export_config.filename_prefix}{src_path.stem}{export_config.filename_suffix}"
    candidate = out_dir / f"{stem}{ext}"

    if export_config.conflict_policy == ConflictPolicy.OVERWRITE or not candidate.exists():
        return candidate

    counter = 1
    while True:
        alt = out_dir / f"{stem}_{counter}{ext}"
        if not alt.exists():
            return alt
        counter += 1


def export_single_image(
    src_path: Path,
    wm_config: WatermarkConfig,
    export_config: ExportConfig,
) -> Path:
    """Apply full-resolution watermark to `src_path` and save to `export_config.output_dir`."""
    img, orig_format, exif_bytes = load_image_oriented(src_path)
    orig_w, orig_h = img.size
    orientation = OrientationGroup.PORTRAIT if orig_h > orig_w else OrientationGroup.LANDSCAPE

    pil_fmt, ext = _resolve_target_format_and_ext(src_path, orig_format, export_config.output_format)
    out_path = resolve_output_path(src_path, export_config, ext, orientation=orientation)

    # 1. Vector-preserving SVG export
    if pil_fmt == "SVG" and src_path.suffix.lower() == ".svg":
        overlay = build_watermark_overlay((orig_w, orig_h), wm_config, reference_size=(orig_w, orig_h))
        return _export_svg_with_overlay(src_path, overlay, out_path)

    # 2. Animated GIF / WebP multi-frame preservation
    animated_out = _export_animated_frames(
        src_path,
        lambda sz: build_watermark_overlay(sz, wm_config, reference_size=sz),
        out_path,
        pil_fmt,
        export_config,
    )
    if animated_out is not None:
        return animated_out

    # 3. Standard static raster export (JPEG/PNG/WebP/HEIC/AVIF/BMP/TIFF/ICO/static GIF)
    watermarked_rgba = apply_watermark(img, wm_config, reference_size=(orig_w, orig_h))
    return _save_composited_image(
        watermarked_rgba,
        out_path,
        pil_fmt,
        export_config,
        exif_bytes=exif_bytes,
        orig_mode=img.mode,
    )
