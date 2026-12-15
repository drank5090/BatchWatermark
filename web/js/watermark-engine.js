/**
 * Pure HTML5 Canvas 2D watermarking engine with exact WYSIWYG parity
 * across thumbnail previews, full-res image export, and video overlays.
 */

import { FONT_FAMILY_MAP, getFileExtension } from "./models.js";
import { loadGifEnc, loadHeic2Any } from "./vendor-loader.js";

export const PREVIEW_MAX_EDGE = 640;

function resolveCanvasFont(config, fontPx, customFontFamily) {
  if (customFontFamily) {
    return `${fontPx}px "${customFontFamily}", sans-serif`;
  }
  const spec = FONT_FAMILY_MAP[config.font_name] || FONT_FAMILY_MAP["微软雅黑"];
  if (spec.startsWith("bold ")) {
    return `bold ${fontPx}px ${spec.slice(5)}`;
  }
  return `${fontPx}px ${spec}`;
}

function buildTextStampCanvas(config, canvasW, canvasH, refW, refH, customFontFamily) {
  const rawText = String(config.text || "");
  if (!rawText.trim()) return null;

  const lines = rawText.split(/\r?\n/);
  const previewRatio = canvasW / Math.max(1, refW);
  const refShort = Math.min(refW, refH);

  let fontPx;
  let unitScale;
  if (config.proportional_size) {
    fontPx = config.font_size * (refShort / 1000) * previewRatio;
    unitScale = (refShort / 1000) * previewRatio;
  } else {
    fontPx = config.font_size * previewRatio;
    unitScale = previewRatio;
  }
  fontPx = Math.max(6, Math.round(fontPx));

  let strokeW = config.stroke_enabled ? Math.round(config.stroke_width * unitScale) : 0;
  if (config.stroke_enabled && config.stroke_width > 0 && strokeW === 0) strokeW = 1;

  let shadowOff = config.shadow_enabled ? Math.round(config.shadow_offset * unitScale) : 0;
  if (config.shadow_enabled && config.shadow_offset > 0 && shadowOff === 0) shadowOff = 1;

  const lineHeight = Math.max(fontPx, Math.round(fontPx * Math.max(1.0, config.line_spacing || 1.25)));
  const fontCss = resolveCanvasFont(config, fontPx, customFontFamily);

  // Measure lines accurately
  const measureCanvas = document.createElement("canvas");
  const mctx = measureCanvas.getContext("2d");
  mctx.font = fontCss;
  let maxLineW = 1;
  for (const line of lines) {
    const metrics = mctx.measureText(line || " ");
    maxLineW = Math.max(maxLineW, Math.ceil(metrics.width));
  }

  const textW = maxLineW;
  const textH = Math.ceil(fontPx + (lines.length - 1) * lineHeight);
  const pad = strokeW + 6;
  const stampW = Math.max(2, textW + pad * 2 + shadowOff);
  const stampH = Math.max(2, textH + pad * 2 + shadowOff);

  const stamp = document.createElement("canvas");
  stamp.width = stampW;
  stamp.height = stampH;
  const ctx = stamp.getContext("2d");
  ctx.font = fontCss;
  ctx.textAlign = "center";
  ctx.textBaseline = "top";
  ctx.lineJoin = "round";
  ctx.miterLimit = 2;

  const centerX = pad + textW / 2;
  const startY = pad;

  // Drop shadow pass
  if (shadowOff > 0) {
    ctx.save();
    ctx.globalAlpha = 0.65;
    ctx.fillStyle = config.shadow_color || "#000000";
    ctx.strokeStyle = config.shadow_color || "#000000";
    ctx.lineWidth = strokeW * 2;
    for (let i = 0; i < lines.length; i++) {
      const y = startY + i * lineHeight + shadowOff;
      if (strokeW > 0) ctx.strokeText(lines[i], centerX + shadowOff, y);
      ctx.fillText(lines[i], centerX + shadowOff, y);
    }
    ctx.restore();
  }

  // Main stroke + fill pass
  if (strokeW > 0) {
    ctx.strokeStyle = config.stroke_color || "#000000";
    ctx.lineWidth = strokeW * 2;
    for (let i = 0; i < lines.length; i++) {
      ctx.strokeText(lines[i], centerX, startY + i * lineHeight);
    }
  }

  ctx.fillStyle = config.text_color || "#FFFFFF";
  for (let i = 0; i < lines.length; i++) {
    ctx.fillText(lines[i], centerX, startY + i * lineHeight);
  }

  return stamp;
}

function buildLogoStampCanvas(config, canvasW, canvasH, refW, logoImage) {
  if (!logoImage) return null;
  const lw = logoImage.naturalWidth || logoImage.width || 0;
  const lh = logoImage.naturalHeight || logoImage.height || 0;
  if (lw <= 0 || lh <= 0) return null;

  const previewRatio = canvasW / Math.max(1, refW);
  const scalePct = Math.max(1, Math.min(300, Number(config.logo_scale_percent) || 22));

  let targetW;
  if (config.proportional_size) {
    targetW = Math.max(8, Math.round(refW * (scalePct / 100) * previewRatio));
  } else {
    targetW = Math.max(8, Math.round(lw * (scalePct / 100) * previewRatio));
  }
  const targetH = Math.max(8, Math.round(targetW * (lh / lw)));

  const stamp = document.createElement("canvas");
  stamp.width = targetW;
  stamp.height = targetH;
  const ctx = stamp.getContext("2d");
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(logoImage, 0, 0, targetW, targetH);
  return stamp;
}

function rotateStampCanvas(stamp, angleDeg) {
  if (Math.abs(angleDeg) < 0.01) return stamp;
  // Pillow positive rotation is CCW; Canvas positive rotation is CW -> negate angle
  const canvasRad = (-angleDeg * Math.PI) / 180;
  const cos = Math.abs(Math.cos(canvasRad));
  const sin = Math.abs(Math.sin(canvasRad));
  const rw = Math.max(2, Math.ceil(stamp.width * cos + stamp.height * sin));
  const rh = Math.max(2, Math.ceil(stamp.width * sin + stamp.height * cos));

  const out = document.createElement("canvas");
  out.width = rw;
  out.height = rh;
  const ctx = out.getContext("2d");
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.translate(rw / 2, rh / 2);
  ctx.rotate(canvasRad);
  ctx.drawImage(stamp, -stamp.width / 2, -stamp.height / 2);
  return out;
}

function computeSinglePosition(canvasW, canvasH, rw, rh, config) {
  const marginX = canvasW * ((config.margin_x_percent || 0) / 100);
  const marginY = canvasH * ((config.margin_y_percent || 0) / 100);
  const anchor = config.anchor || "bottom_right";

  let x;
  if (anchor === "top_left" || anchor === "middle_left" || anchor === "bottom_left") {
    x = marginX;
  } else if (anchor === "top_center" || anchor === "center" || anchor === "bottom_center") {
    x = (canvasW - rw) / 2;
  } else {
    x = canvasW - rw - marginX;
  }

  let y;
  if (anchor === "top_left" || anchor === "top_center" || anchor === "top_right") {
    y = marginY;
  } else if (anchor === "middle_left" || anchor === "center" || anchor === "middle_right") {
    y = (canvasH - rh) / 2;
  } else {
    y = canvasH - rh - marginY;
  }

  x += canvasW * ((config.offset_x_percent || 0) / 100);
  y += canvasH * ((config.offset_y_percent || 0) / 100);
  return { x: Math.round(x), y: Math.round(y) };
}

/**
 * Draw configured watermark directly onto `ctx` (which may be a transparent overlay
 * canvas or a composited image canvas).
 */
export function drawWatermarkOverlay(
  ctx,
  canvasW,
  canvasH,
  config,
  refW,
  refH,
  { logoImage = null, customFontFamily = "" } = {},
) {
  const opacity = Math.max(0, Math.min(100, Number(config.opacity) ?? 55)) / 100;
  if (opacity <= 0.001) return;

  const stamp =
    config.watermark_type === "image"
      ? buildLogoStampCanvas(config, canvasW, canvasH, refW, logoImage)
      : buildTextStampCanvas(config, canvasW, canvasH, refW, refH, customFontFamily);

  if (!stamp) return;

  const origSW = stamp.width;
  const origSH = stamp.height;
  const angle = Number(config.rotation) || 0;
  const rotStamp = rotateStampCanvas(stamp, angle);
  const rw = rotStamp.width;
  const rh = rotStamp.height;

  ctx.save();
  ctx.globalAlpha = opacity;
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";

  if (config.layout_mode === "single") {
    const { x, y } = computeSinglePosition(canvasW, canvasH, rw, rh, config);
    ctx.drawImage(rotStamp, x, y);
  } else {
    const previewRatio = canvasW / Math.max(1, refW);
    const refShort = Math.min(refW, refH);
    const unitScale = config.proportional_size ? (refShort / 1000) * previewRatio : previewRatio;

    const gapX = Math.max(0, (config.tile_spacing_x || 0) * unitScale);
    const gapY = Math.max(0, (config.tile_spacing_y || 0) * unitScale);

    const stepX = Math.max(12, origSW + gapX);
    const stepY = Math.max(12, origSH + gapY);

    const rad = (angle * Math.PI) / 180;
    const cosA = Math.cos(rad);
    const sinA = Math.sin(rad);

    // Rotated basis vectors aligned with CCW rotation
    const ux = cosA;
    const uy = -sinA;
    const vx = sinA;
    const vy = cosA;

    const cxCanvas = canvasW / 2 + canvasW * ((config.offset_x_percent || 0) / 100);
    const cyCanvas = canvasH / 2 + canvasH * ((config.offset_y_percent || 0) / 100);

    const radius = Math.hypot(canvasW, canvasH) * 0.55 + Math.max(rw, rh);
    const maxI = Math.min(80, Math.ceil(radius / stepX) + 1);
    const maxJ = Math.min(80, Math.ceil(radius / stepY) + 1);

    const halfRW = rw / 2;
    const halfRH = rh / 2;

    for (let j = -maxJ; j <= maxJ; j++) {
      const staggerShift = config.tile_stagger && j % 2 !== 0 ? 0.5 : 0;
      for (let i = -maxI; i <= maxI; i++) {
        const lx = (i + staggerShift) * stepX;
        const ly = j * stepY;

        const centerX = cxCanvas + lx * ux + ly * vx;
        const centerY = cyCanvas + lx * uy + ly * vy;

        const px = Math.round(centerX - halfRW);
        const py = Math.round(centerY - halfRH);

        if (px >= canvasW || py >= canvasH || px + rw <= 0 || py + rh <= 0) continue;
        ctx.drawImage(rotStamp, px, py);
      }
    }
  }

  ctx.restore();
}

/**
 * Create a standalone transparent overlay canvas for fast reuse across video frames.
 */
export function buildOverlayCanvas(width, height, config, renderOpts) {
  const overlay = document.createElement("canvas");
  overlay.width = width;
  overlay.height = height;
  const ctx = overlay.getContext("2d");
  drawWatermarkOverlay(ctx, width, height, config, width, height, renderOpts);
  return overlay;
}

/**
 * Parse binary GIF structure to detect animated GIFs (>= 2 image descriptors)
 * without false positives from LZW image data bytes.
 */
export async function detectAnimatedGif(file) {
  if (!file) return false;
  const ext = getFileExtension(file.name);
  if (ext !== ".gif" && file.type !== "image/gif") return false;
  try {
    const slice = file.size > 4 * 1024 * 1024 ? file.slice(0, 2 * 1024 * 1024) : file;
    const bytes = new Uint8Array(await slice.arrayBuffer());
    if (bytes.length < 14) return false;
    // Check "GIF87a" or "GIF89a"
    if (bytes[0] !== 0x47 || bytes[1] !== 0x49 || bytes[2] !== 0x46) return false;

    let pos = 6;
    const lsdPacked = bytes[pos + 4];
    pos += 7;
    if (lsdPacked & 0x80) {
      const gctColors = 1 << ((lsdPacked & 0x07) + 1);
      pos += 3 * gctColors;
    }

    let frames = 0;
    while (pos < bytes.length) {
      const sep = bytes[pos++];
      if (sep === 0x3b) break; // Trailer
      if (sep === 0x21) {
        if (pos >= bytes.length) break;
        pos++; // Extension label
        while (pos < bytes.length) {
          const subLen = bytes[pos++];
          if (subLen === 0) break;
          pos += subLen;
        }
      } else if (sep === 0x2c) {
        frames++;
        if (frames >= 2) return true;
        if (pos + 9 > bytes.length) break;
        const imgPacked = bytes[pos + 8];
        pos += 9;
        if (imgPacked & 0x80) {
          const lctColors = 1 << ((imgPacked & 0x07) + 1);
          pos += 3 * lctColors;
        }
        if (pos >= bytes.length) break;
        pos++; // LZW minimum code size
        while (pos < bytes.length) {
          const subLen = bytes[pos++];
          if (subLen === 0) break;
          pos += subLen;
        }
      } else {
        break;
      }
    }
    return false;
  } catch {
    return false;
  }
}

function parseSvgLengthPx(raw) {
  if (!raw) return 0;
  const s = String(raw).trim();
  if (!s || s.endsWith("%")) return 0;
  const m = s.match(/^([+-]?(?:\d+\.?\d*|\.\d+))\s*(px|pt|pc|mm|cm|in)?$/i);
  if (!m) return 0;
  const val = parseFloat(m[1]);
  if (!Number.isFinite(val) || val <= 0) return 0;
  const unit = (m[2] || "px").toLowerCase();
  if (unit === "pt") return (val * 96) / 72;
  if (unit === "pc") return val * 16;
  if (unit === "mm") return (val * 96) / 25.4;
  if (unit === "cm") return (val * 96) / 2.54;
  if (unit === "in") return val * 96;
  return val;
}

function parseSvgDimensions(svgText) {
  let width = 0;
  let height = 0;
  let vb = [0, 0, 1200, 900];
  let hasViewBox = false;
  try {
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    const svg = doc.documentElement;
    if (svg && svg.nodeName.toLowerCase() === "svg") {
      width = parseSvgLengthPx(svg.getAttribute("width"));
      height = parseSvgLengthPx(svg.getAttribute("height"));
      const rawVb = (svg.getAttribute("viewBox") || "").trim();
      if (rawVb) {
        const parts = rawVb.split(/[\s,]+/).map(Number);
        if (parts.length === 4 && parts.every(Number.isFinite) && parts[2] > 0 && parts[3] > 0) {
          vb = parts;
          hasViewBox = true;
        }
      }
      if (!width && hasViewBox) width = vb[2];
      if (!height && hasViewBox) height = vb[3];
    }
  } catch {
    // Fallback below
  }
  const w = Math.max(1, Math.round(width || (hasViewBox ? vb[2] : 1200)));
  const h = Math.max(1, Math.round(height || (hasViewBox ? vb[3] : 900)));
  if (!hasViewBox) vb = [0, 0, w, h];
  return { width: w, height: h, viewBox: vb, hasViewBox };
}

function ensureSvgHasSizeAttributes(svgText) {
  const info = parseSvgDimensions(svgText);
  try {
    const doc = new DOMParser().parseFromString(svgText, "image/svg+xml");
    const svg = doc.documentElement;
    if (svg && svg.nodeName.toLowerCase() === "svg") {
      if (!parseSvgLengthPx(svg.getAttribute("width"))) {
        svg.setAttribute("width", String(info.width));
      }
      if (!parseSvgLengthPx(svg.getAttribute("height"))) {
        svg.setAttribute("height", String(info.height));
      }
      if (!svg.getAttribute("viewBox")) {
        svg.setAttribute("viewBox", info.viewBox.join(" "));
      }
      return { svgText: new XMLSerializer().serializeToString(doc), info };
    }
  } catch {
    // Fallback raw text
  }
  return { svgText, info };
}

async function decodeRasterBlobToSource(blob, filename) {
  if (typeof createImageBitmap === "function") {
    try {
      const bm = await createImageBitmap(blob, { imageOrientation: "from-image" });
      return {
        source: bm,
        width: bm.width,
        height: bm.height,
        close: () => { try { bm.close(); } catch {} },
      };
    } catch {
      try {
        const bm = await createImageBitmap(blob);
        return {
          source: bm,
          width: bm.width,
          height: bm.height,
          close: () => { try { bm.close(); } catch {} },
        };
      } catch {
        // Fall through to HTMLImageElement
      }
    }
  }
  const img = await loadHtmlImageFromFile(blob, filename);
  return {
    source: img,
    width: img.naturalWidth || img.width || 1,
    height: img.naturalHeight || img.height || 1,
    close: () => {},
  };
}

/**
 * Unified image decoder supporting JPG/PNG/WebP/BMP/GIF/AVIF/ICO/TIFF,
 * SVG (normalizing missing width/height), and HEIC/HEIF (native or heic2any).
 */
export async function decodeImageFileToSource(file) {
  const ext = getFileExtension(file.name);

  if (ext === ".svg" || file.type === "image/svg+xml") {
    const rawSvg = await file.text();
    const { svgText, info } = ensureSvgHasSizeAttributes(rawSvg);
    const svgBlob = new Blob([svgText], { type: "image/svg+xml;charset=utf-8" });
    const img = await loadHtmlImageFromFile(svgBlob, file.name);
    return {
      source: img,
      width: Math.max(1, img.naturalWidth || info.width),
      height: Math.max(1, img.naturalHeight || info.height),
      close: () => {},
    };
  }

  if (ext === ".heic" || ext === ".heif" || file.type === "image/heic" || file.type === "image/heif") {
    try {
      return await decodeRasterBlobToSource(file, file.name);
    } catch {
      const heic2any = await loadHeic2Any();
      const converted = await heic2any({ blob: file, toType: "image/png", quality: 0.96 });
      const outBlob = Array.isArray(converted) ? converted[0] : converted;
      if (!(outBlob instanceof Blob)) {
        throw new Error(`HEIC 解码失败：${file.name}`);
      }
      return decodeRasterBlobToSource(outBlob, file.name);
    }
  }

  return decodeRasterBlobToSource(file, file.name);
}

/**
 * Load an image File with browser EXIF auto-orientation, SVG/HEIC support, and fast preview canvas.
 */
export async function loadImagePreview(file, maxEdge = PREVIEW_MAX_EDGE) {
  const decoded = await decodeImageFileToSource(file);
  const origW = decoded.width;
  const origH = decoded.height;
  let pw = origW;
  let ph = origH;
  if (Math.max(origW, origH) > maxEdge) {
    const scale = maxEdge / Math.max(origW, origH);
    pw = Math.max(1, Math.round(origW * scale));
    ph = Math.max(1, Math.round(origH * scale));
  }

  const previewCanvas = document.createElement("canvas");
  previewCanvas.width = pw;
  previewCanvas.height = ph;
  const ctx = previewCanvas.getContext("2d");
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(decoded.source, 0, 0, pw, ph);
  decoded.close();

  const isAnimated = await detectAnimatedGif(file);
  return { previewCanvas, origW, origH, isAnimated };
}

export function loadHtmlImageFromFile(file, label = "") {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve(img);
    };
    img.onerror = () => {
      URL.revokeObjectURL(url);
      reject(new Error(`无法解析图片：${label || file.name || "image"}`));
    };
    img.src = url;
  });
}

/**
 * Preserve vector SVG markup while layering the rasterized watermark overlay cleanly.
 */
export async function exportSvgWithOverlayCanvas(svgFile, overlayCanvas) {
  const rawSvg = await svgFile.text();
  const overlayUrl = overlayCanvas.toDataURL("image/png");
  const doc = new DOMParser().parseFromString(rawSvg, "image/svg+xml");
  const svg = doc.documentElement;
  if (!svg || svg.nodeName.toLowerCase() !== "svg") {
    throw new Error(`无效的 SVG 文件：${svgFile.name}`);
  }

  const info = parseSvgDimensions(rawSvg);
  if (!svg.getAttribute("viewBox")) {
    svg.setAttribute("viewBox", info.viewBox.join(" "));
  }
  if (!svg.getAttribute("width")) {
    svg.setAttribute("width", String(info.width));
  }
  if (!svg.getAttribute("height")) {
    svg.setAttribute("height", String(info.height));
  }

  const ns = "http://www.w3.org/2000/svg";
  const imgEl = doc.createElementNS(ns, "image");
  imgEl.setAttribute("href", overlayUrl);
  imgEl.setAttribute("x", String(info.viewBox[0]));
  imgEl.setAttribute("y", String(info.viewBox[1]));
  imgEl.setAttribute("width", String(info.viewBox[2]));
  imgEl.setAttribute("height", String(info.viewBox[3]));
  imgEl.setAttribute("preserveAspectRatio", "none");
  imgEl.setAttribute("style", "pointer-events:none");
  imgEl.setAttribute("data-bw-watermark", "1");
  svg.appendChild(imgEl);

  const serialized = new XMLSerializer().serializeToString(doc);
  return {
    blob: new Blob([serialized], { type: "image/svg+xml;charset=utf-8" }),
    ext: ".svg",
  };
}

/**
 * Watermark multi-frame animated GIFs (via WebCodecs ImageDecoder + gifenc)
 * with clean single-frame GIF fallback when ImageDecoder is unavailable.
 */
export async function exportAnimatedGifWithOverlay(file, overlayCanvas) {
  const { GIFEncoder, quantize, applyPalette } = await loadGifEnc();
  const encoder = GIFEncoder();

  const w = overlayCanvas.width;
  const h = overlayCanvas.height;
  const work = document.createElement("canvas");
  work.width = w;
  work.height = h;
  const wCtx = work.getContext("2d", { willReadFrequently: true });

  let encodedFrames = 0;
  if (typeof ImageDecoder === "function") {
    let decoder = null;
    try {
      const buf = await file.arrayBuffer();
      decoder = new ImageDecoder({ data: buf, type: "image/gif" });
      await decoder.tracks.ready;
      const track = decoder.tracks.selectedTrack;
      const frameCount = Math.max(1, track?.frameCount || 1);

      for (let i = 0; i < frameCount; i++) {
        const res = await decoder.decode({ frameIndex: i });
        const vf = res.image;
        const delayMs = Math.max(20, Math.round((vf.duration || 100000) / 1000));
        wCtx.clearRect(0, 0, w, h);
        wCtx.drawImage(vf, 0, 0, w, h);
        vf.close();
        wCtx.drawImage(overlayCanvas, 0, 0, w, h);

        const rgba = wCtx.getImageData(0, 0, w, h).data;
        const palette = quantize(rgba, 256, { format: "rgba4444" });
        const index = applyPalette(rgba, palette, "rgba4444");
        encoder.writeFrame(index, w, h, {
          palette,
          delay: delayMs,
          repeat: i === 0 ? 0 : undefined,
        });
        encodedFrames++;
      }
    } catch {
      encodedFrames = 0;
    } finally {
      try { decoder?.close(); } catch {}
    }
  }

  if (encodedFrames === 0) {
    const decoded = await decodeImageFileToSource(file);
    wCtx.clearRect(0, 0, w, h);
    wCtx.drawImage(decoded.source, 0, 0, w, h);
    decoded.close();
    wCtx.drawImage(overlayCanvas, 0, 0, w, h);

    const rgba = wCtx.getImageData(0, 0, w, h).data;
    const palette = quantize(rgba, 256, { format: "rgba4444" });
    const index = applyPalette(rgba, palette, "rgba4444");
    encoder.writeFrame(index, w, h, { palette });
  }

  encoder.finish();
  return {
    blob: new Blob([encoder.bytes()], { type: "image/gif" }),
    ext: ".gif",
  };
}

function resolveImageMimeAndExt(filename, outputFormat) {
  if (outputFormat === "jpeg") return { mime: "image/jpeg", ext: ".jpg" };
  if (outputFormat === "png") return { mime: "image/png", ext: ".png" };
  if (outputFormat === "webp") return { mime: "image/webp", ext: ".webp" };

  const origExt = getFileExtension(filename);
  if (origExt === ".jpg" || origExt === ".jpeg" || origExt === ".jpe" || origExt === ".jfif") {
    return { mime: "image/jpeg", ext: origExt === ".jpeg" ? ".jpeg" : ".jpg" };
  }
  if (origExt === ".webp") return { mime: "image/webp", ext: ".webp" };
  if (origExt === ".svg") return { mime: "image/svg+xml", ext: ".svg" };
  if (origExt === ".gif") return { mime: "image/gif", ext: ".gif" };
  if (origExt === ".heic" || origExt === ".heif") return { mime: "image/jpeg", ext: ".jpg" };
  return { mime: "image/png", ext: ".png" };
}

/**
 * Render full-resolution watermarked image Blob ready for ZIP or File System write.
 * Preserves SVG vector layers and animated GIF frames on KEEP_ORIGINAL.
 */
export async function exportImageBlob(item, config, exportConfig, renderOpts) {
  const decoded = await decodeImageFileToSource(item.file);
  const w = decoded.width;
  const h = decoded.height;
  const { mime, ext } = resolveImageMimeAndExt(item.filename, exportConfig.outputFormat);

  if (ext === ".svg") {
    decoded.close();
    const overlayCanvas = buildOverlayCanvas(w, h, config, renderOpts);
    return exportSvgWithOverlayCanvas(item.file, overlayCanvas);
  }

  if (ext === ".gif") {
    decoded.close();
    const overlayCanvas = buildOverlayCanvas(w, h, config, renderOpts);
    return exportAnimatedGifWithOverlay(item.file, overlayCanvas);
  }

  const canvas = document.createElement("canvas");
  canvas.width = w;
  canvas.height = h;
  const ctx = canvas.getContext("2d");

  if (mime === "image/jpeg") {
    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, w, h);
  }
  ctx.drawImage(decoded.source, 0, 0, w, h);
  decoded.close();

  drawWatermarkOverlay(ctx, w, h, config, w, h, renderOpts);

  const quality = Math.max(0.5, Math.min(1.0, (exportConfig.quality || 92) / 100));
  const blob = await new Promise((resolve, reject) => {
    canvas.toBlob(
      (b) => (b ? resolve(b) : reject(new Error("图片编码失败"))),
      mime,
      mime === "image/png" ? undefined : quality,
    );
  });

  return { blob, ext };
}
