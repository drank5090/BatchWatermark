/**
 * Browser PDF, Office OOXML (.docx / .pptx / .xlsx), Text/Markdown/CSV, and HTML watermarking engine.
 * Zero backend uploads — 100% local processing in browser memory with self-hosted vendor libraries.
 */

import { getFileExtension } from "./models.js";
import { loadPdfJs, loadPdfLib } from "./vendor-loader.js";
import { buildOverlayCanvas, drawWatermarkOverlay } from "./watermark-engine.js";
import { ZipBuilder, readZipEntries } from "./zip.js";

const NS_REL_IMAGE = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/image";
const NS_REL_HEADER = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/header";
const NS_R = "http://schemas.openxmlformats.org/officeDocument/2006/relationships";
const HEADER_CT = "application/vnd.openxmlformats-officedocument.wordprocessingml.header+xml";

const _pdfDocCache = new WeakMap();
const _docModelCache = new WeakMap();

async function canvasToPngBytes(canvas) {
  const blob = await new Promise((resolve, reject) => {
    canvas.toBlob((b) => (b ? resolve(b) : reject(new Error("PNG 编码失败"))), "image/png");
  });
  return new Uint8Array(await blob.arrayBuffer());
}

async function uint8ToBase64(bytes) {
  let binary = "";
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    binary += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(binary);
}

function decodeTextBytes(rawBytes) {
  for (const enc of ["utf-8", "gb18030", "latin1"]) {
    try {
      const dec = new TextDecoder(enc, { fatal: enc === "utf-8" });
      let text = dec.decode(rawBytes);
      if (text.charCodeAt(0) === 0xfeff) text = text.slice(1);
      return text;
    } catch {
      // try next encoding
    }
  }
  return new TextDecoder("utf-8").decode(rawBytes);
}

function escapeRegExp(str) {
  return str.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

// ==============================================================================
// PDF PREVIEW & VECTOR/TEXT-PRESERVING EXPORT
// ==============================================================================

async function getCachedPdfDocument(file) {
  if (_pdfDocCache.has(file)) {
    return _pdfDocCache.get(file);
  }
  const promise = (async () => {
    const pdfjsLib = await loadPdfJs();
    const bytes = new Uint8Array(await file.arrayBuffer());
    const task = pdfjsLib.getDocument({ data: bytes });
    return task.promise;
  })();
  _pdfDocCache.set(file, promise);
  try {
    return await promise;
  } catch (err) {
    _pdfDocCache.delete(file);
    throw err;
  }
}

/**
 * Render requested 0-based page of a PDF file to Canvas using self-hosted pdfjs-dist.
 */
export async function probePdfAndRenderPage(file, pageIndex = 0, maxEdge = 640) {
  const pdfDoc = await getCachedPdfDocument(file);
  const pageCount = Math.max(1, pdfDoc.numPages || 1);
  const idx = Math.max(0, Math.min(pageCount - 1, Math.trunc(pageIndex || 0)));
  const page = await pdfDoc.getPage(idx + 1);

  const vp1 = page.getViewport({ scale: 1 });
  const origW = Math.max(1, Math.round((vp1.width * 150) / 72));
  const origH = Math.max(1, Math.round((vp1.height * 150) / 72));

  const scale = Math.max(0.25, Math.min(4.0, maxEdge / Math.max(1, vp1.width, vp1.height)));
  const viewport = page.getViewport({ scale });

  const canvas = document.createElement("canvas");
  canvas.width = Math.max(1, Math.round(viewport.width));
  canvas.height = Math.max(1, Math.round(viewport.height));
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, canvas.width, canvas.height);

  await page.render({ canvasContext: ctx, viewport }).promise;
  page.cleanup?.();

  return { previewCanvas: canvas, origW, origH, pageCount };
}

/**
 * Watermark every page of a PDF file using pdf-lib while preserving selectable text,
 * vector graphics, links, bookmarks, and rotated page orientations.
 */
export async function exportWatermarkedPdf(item, config, renderOpts, onProgress, isCancelled) {
  const PDFLib = await loadPdfLib();
  const srcBytes = await item.file.arrayBuffer();
  const pdfDoc = await PDFLib.PDFDocument.load(srcBytes, { ignoreEncryption: true });
  const pages = pdfDoc.getPages();
  const total = Math.max(1, pages.length);
  const overlayCache = new Map();

  for (let i = 0; i < pages.length; i++) {
    if (isCancelled?.()) throw new Error("__CANCELLED__");
    const page = pages[i];
    const { width: pw, height: ph } = page.getSize();
    const rawAngle = page.getRotation()?.angle || 0;
    const rot = ((Math.round(rawAngle / 90) * 90) % 360 + 360) % 360;
    const swapped = rot === 90 || rot === 270;
    const visW = swapped ? ph : pw;
    const visH = swapped ? pw : ph;

    const dpiScale = Math.min(150 / 72, 1800 / Math.max(1, visW, visH));
    const ovW = Math.max(16, Math.round(visW * dpiScale));
    const ovH = Math.max(16, Math.round(visH * dpiScale));
    const cacheKey = `${ovW}x${ovH}`;

    let embeddedImg = overlayCache.get(cacheKey);
    if (!embeddedImg) {
      const ovCanvas = buildOverlayCanvas(ovW, ovH, config, renderOpts);
      const pngBytes = await canvasToPngBytes(ovCanvas);
      embeddedImg = await pdfDoc.embedPng(pngBytes);
      overlayCache.set(cacheKey, embeddedImg);
    }

    if (rot === 90) {
      page.drawImage(embeddedImg, { x: pw, y: 0, width: ph, height: pw, rotate: PDFLib.degrees(90) });
    } else if (rot === 180) {
      page.drawImage(embeddedImg, { x: pw, y: ph, width: pw, height: ph, rotate: PDFLib.degrees(180) });
    } else if (rot === 270) {
      page.drawImage(embeddedImg, { x: 0, y: ph, width: ph, height: pw, rotate: PDFLib.degrees(270) });
    } else {
      page.drawImage(embeddedImg, { x: 0, y: 0, width: pw, height: ph });
    }

    onProgress?.((i + 1) / total);
    if (i % 5 === 4) {
      await new Promise((r) => setTimeout(r, 0));
    }
  }

  const outBytes = await pdfDoc.save();
  return {
    blob: new Blob([outBytes], { type: "application/pdf" }),
    ext: ".pdf",
  };
}

// ==============================================================================
// OFFICE (.DOCX / .PPTX / .XLSX), TEXT / MARKDOWN / CSV & HTML PREVIEW
// ==============================================================================

function wrapParagraphLines(ctx, paragraphs, maxWidth) {
  const out = [];
  for (const para of paragraphs) {
    if (!para.trim()) {
      out.push("");
      continue;
    }
    let cur = "";
    for (const ch of para) {
      if (ch === "\r" || ch === "\n") {
        out.push(cur);
        cur = "";
        continue;
      }
      const next = cur + ch;
      if (cur && ctx.measureText(next).width > maxWidth) {
        out.push(cur);
        cur = ch;
      } else {
        cur = next;
      }
    }
    out.push(cur);
  }
  return out.length ? out : [""];
}

function paginateTextToCanvases(headerLabel, paragraphs, width = 1240, height = 1754) {
  const mCanvas = document.createElement("canvas");
  mCanvas.width = 10;
  mCanvas.height = 10;
  const mCtx = mCanvas.getContext("2d");
  const bodyFont = '28px "Microsoft YaHei UI", "PingFang SC", "Noto Sans SC", sans-serif';
  const hdrFont = '22px "Microsoft YaHei UI", "PingFang SC", sans-serif';
  mCtx.font = bodyFont;

  const padX = Math.max(48, Math.round(width * 0.072));
  const padTop = Math.max(72, Math.round(height * 0.068));
  const lineH = 44;
  const maxLinesPerPage = Math.max(8, Math.floor((height - padTop - padX) / lineH));
  const wrapped = wrapParagraphLines(mCtx, paragraphs, width - padX * 2);

  const chunks = [];
  for (let i = 0; i < wrapped.length; i += maxLinesPerPage) {
    chunks.push(wrapped.slice(i, i + maxLinesPerPage));
  }
  if (!chunks.length) chunks.push([" "]);

  const totalPages = chunks.length;
  return chunks.map((lines, idx) => {
    const pageCanvas = document.createElement("canvas");
    pageCanvas.width = width;
    pageCanvas.height = height;
    const ctx = pageCanvas.getContext("2d");

    ctx.fillStyle = "#FFFFFF";
    ctx.fillRect(0, 0, width, height);

    ctx.fillStyle = "#94A3B8";
    ctx.font = hdrFont;
    ctx.textBaseline = "top";
    ctx.fillText(headerLabel, padX, Math.round(padTop * 0.42));
    const pageStr = `${idx + 1} / ${totalPages}`;
    const pW = ctx.measureText(pageStr).width;
    ctx.fillText(pageStr, width - padX - pW, Math.round(padTop * 0.42));

    ctx.strokeStyle = "#E2E8F0";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.moveTo(padX, padTop - 18);
    ctx.lineTo(width - padX, padTop - 18);
    ctx.stroke();

    ctx.fillStyle = "#1E293B";
    ctx.font = bodyFont;
    let y = padTop;
    for (const ln of lines) {
      if (ln) ctx.fillText(ln, padX, y);
      y += lineH;
    }
    return pageCanvas;
  });
}

function renderPptxSlideCanvas(filename, lines, slideIdx, totalSlides, width, height) {
  const c = document.createElement("canvas");
  c.width = width;
  c.height = height;
  const ctx = c.getContext("2d");

  ctx.fillStyle = "#F8FAFC";
  ctx.fillRect(0, 0, width, height);
  ctx.strokeStyle = "#CBD5E1";
  ctx.lineWidth = 4;
  ctx.strokeRect(24, 24, width - 48, height - 48);

  ctx.fillStyle = "#3B82F6";
  ctx.fillRect(24, 24, width - 48, 12);

  ctx.fillStyle = "#64748B";
  ctx.font = '22px "Microsoft YaHei UI", "PingFang SC", sans-serif';
  ctx.textBaseline = "top";
  ctx.fillText(`PPTX · ${filename}`, 56, 52);
  const tag = `Slide ${slideIdx + 1} / ${totalSlides}`;
  ctx.fillText(tag, width - 56 - ctx.measureText(tag).width, 52);

  const title = lines[0] || `Slide ${slideIdx + 1}`;
  ctx.fillStyle = "#0F172A";
  ctx.font = 'bold 40px "Microsoft YaHei UI", "PingFang SC", sans-serif';
  ctx.fillText(title.slice(0, 48), 56, 118);

  ctx.font = '28px "Microsoft YaHei UI", "PingFang SC", sans-serif';
  const bodyLines = wrapParagraphLines(ctx, lines.slice(1), width - 112);
  ctx.fillStyle = "#334155";
  let y = 192;
  for (const ln of bodyLines.slice(0, 12)) {
    ctx.fillText(ln, 56, y);
    y += 44;
  }
  return c;
}

function renderXlsxSheetCanvas(filename, sheetName, rows, sheetIdx, totalSheets, width = 1280, height = 860) {
  const c = document.createElement("canvas");
  c.width = width;
  c.height = height;
  const ctx = c.getContext("2d");

  ctx.fillStyle = "#FFFFFF";
  ctx.fillRect(0, 0, width, height);

  ctx.fillStyle = "#10B981";
  ctx.fillRect(0, 0, width, 54);
  ctx.fillStyle = "#FFFFFF";
  ctx.font = 'bold 22px "Microsoft YaHei UI", "PingFang SC", sans-serif';
  ctx.textBaseline = "middle";
  ctx.fillText(`XLSX · ${filename} · ${sheetName}`, 24, 27);
  const tag = `Sheet ${sheetIdx + 1}/${totalSheets}`;
  ctx.fillText(tag, width - 24 - ctx.measureText(tag).width, 27);

  const cols = Math.min(8, Math.max(3, ...rows.map((r) => r.length)));
  const maxRows = 14;
  const startX = 28;
  const startY = 82;
  const colW = Math.floor((width - startX * 2) / cols);
  const rowH = 50;

  ctx.lineWidth = 1.5;
  ctx.strokeStyle = "#CBD5E1";
  for (let r = 0; r <= maxRows; r++) {
    const y = startY + r * rowH;
    ctx.beginPath();
    ctx.moveTo(startX, y);
    ctx.lineTo(startX + cols * colW, y);
    ctx.stroke();
  }
  for (let col = 0; col <= cols; col++) {
    const x = startX + col * colW;
    ctx.beginPath();
    ctx.moveTo(x, startY);
    ctx.lineTo(x, startY + maxRows * rowH);
    ctx.stroke();
  }

  ctx.fillStyle = "#0F172A";
  ctx.font = '20px "Microsoft YaHei UI", "PingFang SC", sans-serif';
  ctx.textBaseline = "middle";
  for (let r = 0; r < Math.min(maxRows, rows.length); r++) {
    const row = rows[r];
    for (let col = 0; col < Math.min(cols, row.length); col++) {
      const txt = String(row[col] || "").slice(0, 16);
      if (txt) ctx.fillText(txt, startX + col * colW + 10, startY + r * rowH + rowH / 2);
    }
  }
  return c;
}

function collectElementsByLocalName(root, localName) {
  const out = [];
  const walker = (node) => {
    if (!node) return;
    if (node.nodeType === 1) {
      if (node.localName === localName) out.push(node);
      for (let ch = node.firstElementChild; ch; ch = ch.nextElementSibling) {
        walker(ch);
      }
    }
  };
  walker(root);
  return out;
}

function collectParagraphTexts(xmlDoc) {
  const paras = [];
  const pEls = collectElementsByLocalName(xmlDoc.documentElement, "p");
  for (const p of pEls) {
    const tEls = collectElementsByLocalName(p, "t");
    const txt = tEls.map((el) => el.textContent || "").join("").trim();
    if (txt) {
      paras.push(txt);
    } else if (paras.length && paras[paras.length - 1] !== "") {
      paras.push("");
    }
  }
  return paras;
}

function extractDocxData(entries, filename) {
  const raw = entries.get("word/document.xml");
  let wPx = 1240;
  let hPx = 1754;
  let lines = [];
  if (raw) {
    const xmlStr = decodeTextBytes(raw);
    const doc = new DOMParser().parseFromString(xmlStr, "application/xml");
    const pgSz = collectElementsByLocalName(doc.documentElement, "pgSz")[0];
    if (pgSz) {
      const wDxa = parseInt(
        pgSz.getAttribute("w:w") || pgSz.getAttributeNS("http://schemas.openxmlformats.org/wordprocessingml/2006/main", "w") || "0",
        10,
      );
      const hDxa = parseInt(
        pgSz.getAttribute("w:h") || pgSz.getAttributeNS("http://schemas.openxmlformats.org/wordprocessingml/2006/main", "h") || "0",
        10,
      );
      if (wDxa > 0) wPx = Math.max(600, Math.min(2000, Math.round((wDxa * 150) / 1440)));
      if (hDxa > 0) hPx = Math.max(600, Math.min(2400, Math.round((hDxa * 150) / 1440)));
    }
    lines = collectParagraphTexts(doc);
  }
  if (!lines.some((l) => l.trim())) {
    lines = [filename, "(空 Word 文档 / Blank Word Document)"];
  }
  return { wPx, hPx, lines };
}

function extractPptxData(entries, filename) {
  let wPx = 1280;
  let hPx = 720;
  let cxEmu = 12192000;
  let cyEmu = 6858000;
  const presRaw = entries.get("ppt/presentation.xml");
  if (presRaw) {
    const doc = new DOMParser().parseFromString(decodeTextBytes(presRaw), "application/xml");
    const sldSz = collectElementsByLocalName(doc.documentElement, "sldSz")[0];
    if (sldSz) {
      const cx = parseInt(sldSz.getAttribute("cx") || "0", 10);
      const cy = parseInt(sldSz.getAttribute("cy") || "0", 10);
      if (cx > 0 && cy > 0) {
        cxEmu = cx;
        cyEmu = cy;
        hPx = Math.max(480, Math.min(1440, Math.round((1280 * cy) / cx)));
      }
    }
  }

  const slideNames = Array.from(entries.keys())
    .filter((n) => /^ppt\/slides\/slide\d+\.xml$/.test(n))
    .sort((a, b) => {
      const na = parseInt(a.match(/(\d+)\.xml$/)[1], 10);
      const nb = parseInt(b.match(/(\d+)\.xml$/)[1], 10);
      return na - nb;
    });

  const slides = slideNames.map((sname, idx) => {
    const sdoc = new DOMParser().parseFromString(decodeTextBytes(entries.get(sname)), "application/xml");
    const lines = collectParagraphTexts(sdoc);
    return lines.length ? lines : [`Slide ${idx + 1}`];
  });

  return {
    wPx,
    hPx,
    cxEmu,
    cyEmu,
    slides: slides.length ? slides : [[filename, "(空白演示文稿)"]],
  };
}

function extractXlsxSheets(entries) {
  const shared = [];
  const ssRaw = entries.get("xl/sharedStrings.xml");
  if (ssRaw) {
    const sdoc = new DOMParser().parseFromString(decodeTextBytes(ssRaw), "application/xml");
    for (const si of collectElementsByLocalName(sdoc.documentElement, "si")) {
      const ts = collectElementsByLocalName(si, "t");
      shared.push(ts.map((el) => el.textContent || "").join(""));
    }
  }

  const sheetNamesMeta = [];
  const wbRaw = entries.get("xl/workbook.xml");
  if (wbRaw) {
    const wdoc = new DOMParser().parseFromString(decodeTextBytes(wbRaw), "application/xml");
    for (const sh of collectElementsByLocalName(wdoc.documentElement, "sheet")) {
      const name = sh.getAttribute("name");
      if (name) sheetNamesMeta.push(name);
    }
  }

  const sheetFiles = Array.from(entries.keys())
    .filter((n) => /^xl\/worksheets\/sheet\d+\.xml$/.test(n))
    .sort((a, b) => {
      const na = parseInt(a.match(/(\d+)\.xml$/)[1], 10);
      const nb = parseInt(b.match(/(\d+)\.xml$/)[1], 10);
      return na - nb;
    });

  const sheets = sheetFiles.map((sf, idx) => {
    const label = sheetNamesMeta[idx] || `Sheet${idx + 1}`;
    const sdoc = new DOMParser().parseFromString(decodeTextBytes(entries.get(sf)), "application/xml");
    const rows = [];
    for (const rowEl of collectElementsByLocalName(sdoc.documentElement, "row")) {
      const vals = [];
      for (let c = rowEl.firstElementChild; c; c = c.nextElementSibling) {
        if (c.localName !== "c") continue;
        const ctype = c.getAttribute("t") || "";
        let val = "";
        if (ctype === "inlineStr") {
          val = collectElementsByLocalName(c, "t").map((el) => el.textContent || "").join("");
        } else {
          const vEl = collectElementsByLocalName(c, "v")[0];
          if (vEl && vEl.textContent != null) {
            if (ctype === "s") {
              const sIdx = parseInt(vEl.textContent, 10);
              val = Number.isFinite(sIdx) && sIdx >= 0 && sIdx < shared.length ? shared[sIdx] : vEl.textContent;
            } else {
              val = vEl.textContent;
            }
          }
        }
        vals.push(val);
      }
      if (vals.some((v) => v !== "")) rows.push(vals);
    }
    return { name: label, rows: rows.length ? rows : [["(空白工作表)"]] };
  });

  return sheets.length ? sheets : [{ name: "Sheet1", rows: [["(空白工作表)"]] }];
}

function extractHtmlLines(rawHtml) {
  const titleM = rawHtml.match(/<title[^>]*>([\s\S]*?)<\/title>/i);
  const doc = new DOMParser().parseFromString(rawHtml, "text/html");
  doc.querySelectorAll("script, style, noscript").forEach((el) => el.remove());
  const title = (doc.title || titleM?.[1] || "HTML 文档").trim();
  const bodyText = (doc.body?.innerText || doc.body?.textContent || "").trim();
  const lines = bodyText
    .split(/\r?\n/)
    .map((ln) => ln.replace(/[ \t]+/g, " ").trim())
    .filter(Boolean);
  return { title, lines: lines.length ? lines : ["(HTML 网页文档)"] };
}

async function getCachedDocumentPages(file) {
  if (_docModelCache.has(file)) {
    return _docModelCache.get(file);
  }
  const promise = (async () => {
    const ext = getFileExtension(file.name);
    const bytes = new Uint8Array(await file.arrayBuffer());

    if (ext === ".docx") {
      const entries = await readZipEntries(bytes);
      const { wPx, hPx, lines } = extractDocxData(entries, file.name);
      const pages = paginateTextToCanvases(`DOCX · ${file.name}`, lines, wPx, hPx);
      return { origW: wPx, origH: hPx, pageCount: pages.length, pages };
    }
    if (ext === ".pptx") {
      const entries = await readZipEntries(bytes);
      const { wPx, hPx, slides } = extractPptxData(entries, file.name);
      const pages = slides.map((sl, i) => renderPptxSlideCanvas(file.name, sl, i, slides.length, wPx, hPx));
      return { origW: wPx, origH: hPx, pageCount: pages.length, pages };
    }
    if (ext === ".xlsx") {
      const entries = await readZipEntries(bytes);
      const sheets = extractXlsxSheets(entries);
      const wPx = 1280;
      const hPx = 860;
      const pages = sheets.map((sh, i) => renderXlsxSheetCanvas(file.name, sh.name, sh.rows, i, sheets.length, wPx, hPx));
      return { origW: wPx, origH: hPx, pageCount: pages.length, pages };
    }
    if (ext === ".html" || ext === ".htm") {
      const raw = decodeTextBytes(bytes);
      const { title, lines } = extractHtmlLines(raw);
      const pages = paginateTextToCanvases(`HTML · ${title}`, lines, 1240, 1754);
      return { origW: 1240, origH: 1754, pageCount: pages.length, pages };
    }

    const raw = decodeTextBytes(bytes);
    const lines = raw.split(/\r?\n/);
    const pages = paginateTextToCanvases(file.name, lines.length ? lines : ["(空文本文档)"], 1240, 1754);
    return { origW: 1240, origH: 1754, pageCount: pages.length, pages };
  })();

  _docModelCache.set(file, promise);
  try {
    return await promise;
  } catch (err) {
    _docModelCache.delete(file);
    throw err;
  }
}

export async function probeDocumentAndRenderPage(file, pageIndex = 0, maxEdge = 640) {
  const model = await getCachedDocumentPages(file);
  const idx = Math.max(0, Math.min(model.pageCount - 1, Math.trunc(pageIndex || 0)));
  const srcPage = model.pages[idx];

  const scale = Math.max(0.1, Math.min(1.0, maxEdge / Math.max(1, srcPage.width, srcPage.height)));
  const pw = Math.max(1, Math.round(srcPage.width * scale));
  const ph = Math.max(1, Math.round(srcPage.height * scale));
  const out = document.createElement("canvas");
  out.width = pw;
  out.height = ph;
  const ctx = out.getContext("2d");
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(srcPage, 0, 0, pw, ph);

  return {
    previewCanvas: out,
    origW: model.origW,
    origH: model.origH,
    pageCount: model.pageCount,
  };
}

// ==============================================================================
// NATIVE OOXML / TEXT->PDF / HTML WATERMARK EXPORT
// ==============================================================================

function ensurePngInContentTypes(ctXml, extraOverrides = []) {
  let out = ctXml;
  if (!/Extension=["']png["']/i.test(out)) {
    out = out.replace(/(<\/Types\s*>)/i, '<Default Extension="png" ContentType="image/png"/>$1');
  }
  for (const [partName, ctType] of extraOverrides) {
    if (!out.includes(`PartName="${partName}"`) && !out.includes(`PartName='${partName}'`)) {
      out = out.replace(
        /(<\/Types\s*>)/i,
        `<Override PartName="${partName}" ContentType="${ctType}"/>$1`,
      );
    }
  }
  return out;
}

function addRelationship(relsXml, relId, relType, target) {
  const tag = `<Relationship Id="${relId}" Type="${relType}" Target="${target}"/>`;
  if (!relsXml) {
    return (
      '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
      '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">' +
      `${tag}</Relationships>`
    );
  }
  const idRegex = new RegExp(`<Relationship[^>]*\\bId=["']${escapeRegExp(relId)}["'][^>]*/?>`);
  if (idRegex.test(relsXml)) {
    return relsXml.replace(idRegex, tag);
  }
  return relsXml.replace(/(<\/Relationships\s*>)/i, `${tag}$1`);
}

async function packEntriesToBlob(entriesMap, mimeType) {
  const zip = new ZipBuilder();
  for (const [name, data] of entriesMap.entries()) {
    await zip.addFile(name, data);
  }
  return zip.buildBlob(mimeType);
}

async function exportDocxWatermarked(file, config, renderOpts) {
  const entries = await readZipEntries(await file.arrayBuffer());
  const { wPx, hPx } = extractDocxData(entries, file.name);
  const cxEmu = Math.round((wPx * 914400) / 150);
  const cyEmu = Math.round((hPx * 914400) / 150);

  const ovCanvas = buildOverlayCanvas(wPx, hPx, config, renderOpts);
  const pngBytes = await canvasToPngBytes(ovCanvas);

  const imgRelId = "rIdBwmWm";
  const hdrRelId = "rIdBwmHdr";
  const drawingPara =
    '<w:p xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">' +
    '<w:r><w:drawing>' +
    '<wp:anchor xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing" ' +
    'distT="0" distB="0" distL="0" distR="0" simplePos="0" relativeHeight="251658240" ' +
    'behindDoc="1" locked="0" layoutInCell="1" allowOverlap="1">' +
    '<wp:simplePos x="0" y="0"/>' +
    '<wp:positionH relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionH>' +
    '<wp:positionV relativeFrom="page"><wp:posOffset>0</wp:posOffset></wp:positionV>' +
    `<wp:extent cx="${cxEmu}" cy="${cyEmu}"/>` +
    '<wp:effectExtent l="0" t="0" r="0" b="0"/>' +
    '<wp:wrapNone/>' +
    '<wp:docPr id="98001" name="BatchWatermarkOverlay"/>' +
    '<wp:cNvGraphicFramePr/>' +
    '<a:graphic xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">' +
    '<a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/picture">' +
    '<pic:pic xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture">' +
    '<pic:nvPicPr><pic:cNvPr id="98002" name="bwm_watermark.png"/><pic:cNvPicPr/></pic:nvPicPr>' +
    '<pic:blipFill>' +
    `<a:blip xmlns:r="${NS_R}" r:embed="${imgRelId}"/>` +
    '<a:stretch><a:fillRect/></a:stretch>' +
    '</pic:blipFill>' +
    '<pic:spPr>' +
    `<a:xfrm><a:off x="0" y="0"/><a:ext cx="${cxEmu}" cy="${cyEmu}"/></a:xfrm>` +
    '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' +
    '</pic:spPr>' +
    '</pic:pic>' +
    '</a:graphicData>' +
    '</a:graphic>' +
    '</wp:anchor>' +
    '</w:drawing></w:r></w:p>';

  const docXmlRaw = entries.get("word/document.xml");
  if (!docXmlRaw) throw new Error("DOCX 缺少 word/document.xml");
  let docXml = decodeTextBytes(docXmlRaw);
  let docRels = entries.has("word/_rels/document.xml.rels")
    ? decodeTextBytes(entries.get("word/_rels/document.xml.rels"))
    : null;
  const ctXml = decodeTextBytes(entries.get("[Content_Types].xml") || new Uint8Array());

  const idToTarget = new Map();
  if (docRels) {
    const rdoc = new DOMParser().parseFromString(docRels, "application/xml");
    for (const rel of collectElementsByLocalName(rdoc.documentElement, "Relationship")) {
      if (rel.getAttribute("Type") === NS_REL_HEADER) {
        idToTarget.set(rel.getAttribute("Id") || "", rel.getAttribute("Target") || "");
      }
    }
  }

  let needNewHeader = false;
  const existingHdrTargets = new Set();

  const patchSect = (sectBlock) => {
    const m = sectBlock.match(/<w:headerReference[^>]*w:type=["']default["'][^>]*r:id=["']([^"']+)["']/);
    if (m && idToTarget.has(m[1])) {
      existingHdrTargets.add(idToTarget.get(m[1]));
      return sectBlock;
    }
    needNewHeader = true;
    if (new RegExp(`<w:headerReference[^>]*r:id=["']${hdrRelId}["']`).test(sectBlock)) {
      return sectBlock;
    }
    return sectBlock.replace(/(<w:sectPr\b[^>]*>)/, `$1<w:headerReference w:type="default" r:id="${hdrRelId}"/>`);
  };

  if (/<w:sectPr\b/.test(docXml)) {
    docXml = docXml.replace(/<w:sectPr\b[^>]*>[\s\S]*?<\/w:sectPr>/g, patchSect);
  } else {
    needNewHeader = true;
    docXml = docXml.replace(
      /(<\/w:body\s*>)/,
      `<w:sectPr><w:headerReference w:type="default" r:id="${hdrRelId}"/></w:sectPr>$1`,
    );
  }

  const overrides = [];
  const enc = new TextEncoder();
  if (needNewHeader) {
    entries.set(
      "word/header_bwm.xml",
      enc.encode(
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>' +
        `<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">${drawingPara}</w:hdr>`,
      ),
    );
    entries.set(
      "word/_rels/header_bwm.xml.rels",
      enc.encode(addRelationship(null, imgRelId, NS_REL_IMAGE, "media/bwm_watermark.png")),
    );
    docRels = addRelationship(docRels, hdrRelId, NS_REL_HEADER, "header_bwm.xml");
    overrides.push(["/word/header_bwm.xml", HEADER_CT]);
  }

  for (const relTarget of existingHdrTargets) {
    const clean = relTarget.replace(/^\/+/, "");
    const hdrPart = clean.startsWith("word/") ? clean : `word/${clean}`;
    if (!entries.has(hdrPart)) continue;
    let hxml = decodeTextBytes(entries.get(hdrPart));
    if (!hxml.includes("BatchWatermarkOverlay")) {
      hxml = hxml.replace(/(<w:hdr\b[^>]*>)/, `$1${drawingPara}`);
      entries.set(hdrPart, enc.encode(hxml));
    }
    const parts = hdrPart.split("/");
    const hdrFile = parts.pop();
    const hdrRelsPart = `${parts.join("/")}/_rels/${hdrFile}.rels`;
    const curRels = entries.has(hdrRelsPart) ? decodeTextBytes(entries.get(hdrRelsPart)) : null;
    entries.set(hdrRelsPart, enc.encode(addRelationship(curRels, imgRelId, NS_REL_IMAGE, "media/bwm_watermark.png")));
  }

  entries.set("word/media/bwm_watermark.png", pngBytes);
  entries.set("word/document.xml", enc.encode(docXml));
  if (docRels !== null) entries.set("word/_rels/document.xml.rels", enc.encode(docRels));
  if (ctXml) entries.set("[Content_Types].xml", enc.encode(ensurePngInContentTypes(ctXml, overrides)));

  const blob = await packEntriesToBlob(
    entries,
    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
  );
  return { blob, ext: ".docx" };
}

async function exportPptxWatermarked(file, config, renderOpts) {
  const entries = await readZipEntries(await file.arrayBuffer());
  const { wPx, hPx, cxEmu, cyEmu } = extractPptxData(entries, file.name);

  const ovCanvas = buildOverlayCanvas(wPx, hPx, config, renderOpts);
  const pngBytes = await canvasToPngBytes(ovCanvas);
  entries.set("ppt/media/bwm_watermark.png", pngBytes);

  const imgRelId = "rIdBwmWm";
  const enc = new TextEncoder();
  const slideFiles = Array.from(entries.keys())
    .filter((n) => /^ppt\/slides\/slide\d+\.xml$/.test(n))
    .sort((a, b) => parseInt(a.match(/(\d+)\.xml$/)[1], 10) - parseInt(b.match(/(\d+)\.xml$/)[1], 10));

  slideFiles.forEach((sname, idx) => {
    let sxml = decodeTextBytes(entries.get(sname));
    if (!sxml.includes("BatchWatermarkOverlay")) {
      const picXml =
        '<p:pic xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" ' +
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" ' +
        `xmlns:r="${NS_R}">` +
        '<p:nvPicPr>' +
        `<p:cNvPr id="${990001 + idx}" name="BatchWatermarkOverlay"/>` +
        '<p:cNvPicPr/><p:nvPr/>' +
        '</p:nvPicPr>' +
        `<p:blipFill><a:blip r:embed="${imgRelId}"/><a:stretch><a:fillRect/></a:stretch></p:blipFill>` +
        '<p:spPr>' +
        `<a:xfrm><a:off x="0" y="0"/><a:ext cx="${cxEmu}" cy="${cyEmu}"/></a:xfrm>` +
        '<a:prstGeom prst="rect"><a:avLst/></a:prstGeom>' +
        '</p:spPr></p:pic>';
      sxml = sxml.replace(/(<\/p:spTree\s*>)/, `${picXml}$1`);
      entries.set(sname, enc.encode(sxml));
    }
    const baseName = sname.split("/").pop();
    const relsName = `ppt/slides/_rels/${baseName}.rels`;
    const curRels = entries.has(relsName) ? decodeTextBytes(entries.get(relsName)) : null;
    entries.set(relsName, enc.encode(addRelationship(curRels, imgRelId, NS_REL_IMAGE, "../media/bwm_watermark.png")));
  });

  if (entries.has("[Content_Types].xml")) {
    const ctXml = decodeTextBytes(entries.get("[Content_Types].xml"));
    entries.set("[Content_Types].xml", enc.encode(ensurePngInContentTypes(ctXml)));
  }

  const blob = await packEntriesToBlob(
    entries,
    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
  );
  return { blob, ext: ".pptx" };
}

async function exportXlsxWatermarked(file, config, renderOpts) {
  const entries = await readZipEntries(await file.arrayBuffer());
  const ovCanvas = buildOverlayCanvas(1280, 860, config, renderOpts);
  const pngBytes = await canvasToPngBytes(ovCanvas);
  entries.set("xl/media/bwm_watermark.png", pngBytes);

  const imgRelId = "rIdBwmWm";
  const enc = new TextEncoder();
  const sheetFiles = Array.from(entries.keys())
    .filter((n) => /^xl\/worksheets\/sheet\d+\.xml$/.test(n))
    .sort((a, b) => parseInt(a.match(/(\d+)\.xml$/)[1], 10) - parseInt(b.match(/(\d+)\.xml$/)[1], 10));

  for (const sname of sheetFiles) {
    let sxml = decodeTextBytes(entries.get(sname));
    if (!sxml.includes("xmlns:r=")) {
      sxml = sxml.replace(/(<worksheet\b)/, `$1 xmlns:r="${NS_R}"`);
    }
    const picTag = `<picture r:id="${imgRelId}"/>`;
    if (/<picture\b[^>]*\/>/.test(sxml)) {
      sxml = sxml.replace(/<picture\b[^>]*\/>/, picTag);
    } else if (sxml.includes("<extLst")) {
      sxml = sxml.replace(/(<extLst\b)/, `${picTag}$1`);
    } else {
      sxml = sxml.replace(/(<\/worksheet\s*>)/, `${picTag}$1`);
    }
    entries.set(sname, enc.encode(sxml));

    const baseName = sname.split("/").pop();
    const relsName = `xl/worksheets/_rels/${baseName}.rels`;
    const curRels = entries.has(relsName) ? decodeTextBytes(entries.get(relsName)) : null;
    entries.set(relsName, enc.encode(addRelationship(curRels, imgRelId, NS_REL_IMAGE, "../media/bwm_watermark.png")));
  }

  if (entries.has("[Content_Types].xml")) {
    const ctXml = decodeTextBytes(entries.get("[Content_Types].xml"));
    entries.set("[Content_Types].xml", enc.encode(ensurePngInContentTypes(ctXml)));
  }

  const blob = await packEntriesToBlob(
    entries,
    "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
  );
  return { blob, ext: ".xlsx" };
}

async function exportTextAsWatermarkedPdf(file, config, renderOpts, onProgress) {
  const PDFLib = await loadPdfLib();
  const raw = decodeTextBytes(new Uint8Array(await file.arrayBuffer()));
  const lines = raw.split(/\r?\n/);
  const pages = paginateTextToCanvases(file.name, lines.length ? lines : ["(空文本文档)"], 1240, 1754);

  const pdfDoc = await PDFLib.PDFDocument.create();
  const a4W = 595.28;
  const a4H = 841.89;

  for (let i = 0; i < pages.length; i++) {
    const canvas = pages[i];
    const ctx = canvas.getContext("2d");
    drawWatermarkOverlay(ctx, canvas.width, canvas.height, config, canvas.width, canvas.height, renderOpts);
    const pngBytes = await canvasToPngBytes(canvas);
    const img = await pdfDoc.embedPng(pngBytes);
    const pdfPage = pdfDoc.addPage([a4W, a4H]);
    pdfPage.drawImage(img, { x: 0, y: 0, width: a4W, height: a4H });
    onProgress?.((i + 1) / Math.max(1, pages.length));
  }

  const outBytes = await pdfDoc.save();
  return {
    blob: new Blob([outBytes], { type: "application/pdf" }),
    ext: ".pdf",
  };
}

async function exportHtmlWatermarked(file, config, renderOpts) {
  const raw = decodeTextBytes(new Uint8Array(await file.arrayBuffer()));
  let cleaned = raw
    .replace(/<div[^>]*data-bwm-watermark[^>]*>[\s\S]*?<\/div>/gi, "")
    .replace(/<style[^>]*data-bwm-watermark[^>]*>[\s\S]*?<\/style>/gi, "");

  const ovCanvas = buildOverlayCanvas(1440, 960, config, renderOpts);
  const pngBytes = await canvasToPngBytes(ovCanvas);
  const b64 = await uint8ToBase64(pngBytes);

  const snippet =
    '\n<style data-bwm-watermark="1">' +
    "@media print { [data-bwm-watermark] { position: fixed !important; -webkit-print-color-adjust: exact !important; print-color-adjust: exact !important; } }" +
    "</style>\n" +
    '<div data-bwm-watermark="1" aria-hidden="true" ' +
    'style="position:fixed;inset:0;width:100vw;height:100vh;z-index:2147483647;pointer-events:none;' +
    `background:url(data:image/png;base64,${b64}) center/cover no-repeat;"></div>\n`;

  const outHtml = /<\/body\s*>/i.test(cleaned)
    ? cleaned.replace(/(<\/body\s*>)/i, `${snippet}$1`)
    : `${cleaned}${snippet}`;

  return {
    blob: new Blob([outHtml], { type: "text/html;charset=utf-8" }),
    ext: ".html",
  };
}

/**
 * Export any supported non-PDF document with watermark applied cleanly.
 */
export async function exportWatermarkedDocument(item, config, renderOpts, onProgress) {
  const ext = getFileExtension(item.filename);
  if (ext === ".docx") return exportDocxWatermarked(item.file, config, renderOpts);
  if (ext === ".pptx") return exportPptxWatermarked(item.file, config, renderOpts);
  if (ext === ".xlsx") return exportXlsxWatermarked(item.file, config, renderOpts);
  if (ext === ".html" || ext === ".htm") return exportHtmlWatermarked(item.file, config, renderOpts);
  return exportTextAsWatermarkedPdf(item.file, config, renderOpts, onProgress);
}
