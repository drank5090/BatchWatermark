/**
 * Client-side 1,312-template library catalog, instant multi-keyword search index,
 * favorite persistence, and procedural single-image sample backdrop renderer.
 */

import { cloneConfig } from "./models.js";
import { TEMPLATE_RECIPES } from "./template-recipes.js";

const FAVORITES_LS_KEY = "batch_watermark_template_favorites_v1";

let _cachedCategories = null;
let _cachedTemplates = null;
let _cachedById = null;
const _sampleBackdropCache = new Map();

/**
 * Return the 12 template categories with per-category template counts.
 */
export function getTemplateCategories() {
  if (_cachedCategories) return _cachedCategories;
  const cats = TEMPLATE_RECIPES.categories || [];
  const specs = TEMPLATE_RECIPES.specs || {};
  _cachedCategories = cats.map((cat) => {
    const spec = specs[cat.id] || { themes: [], styles: [] };
    return {
      ...cat,
      count: (spec.themes?.length || 0) * (spec.styles?.length || 0),
    };
  });
  return _cachedCategories;
}

/**
 * Deterministically expand TEMPLATE_RECIPES into 1,312 searchable template objects
 * matching Desktop `batch_watermark/template_library.py` 1:1.
 */
export function getAllTemplates() {
  if (_cachedTemplates) return _cachedTemplates;
  const list = [];
  const byId = new Map();
  const cats = TEMPLATE_RECIPES.categories || [];
  const specs = TEMPLATE_RECIPES.specs || {};

  for (const cat of cats) {
    const cid = cat.id;
    const spec = specs[cid];
    if (!spec) continue;
    const catI18n = cat.i18n ? Object.values(cat.i18n) : [];
    const catSearchBits = [cat.name, cat.description, cid, ...catI18n];

    for (const theme of spec.themes) {
      for (const style of spec.styles) {
        const id = `${cid}__${theme.id}__${style.id}`;
        const name = `${theme.title} · ${style.name}`;
        const cfg = cloneConfig({
          ...style.cfg,
          watermark_type: "text",
          text: theme.text,
          proportional_size: true,
          line_spacing: 1.25,
        });

        const tags = Array.from(new Set([...(theme.tags || []), ...(style.tags || [])]));
        const layoutKw =
          cfg.layout_mode === "tiled"
            ? "tiled 平铺 满版"
            : `single 单点 角标 ${cfg.anchor}`;
        const searchText = [
          id,
          name,
          theme.text,
          cat.name,
          ...catSearchBits,
          ...tags,
          layoutKw,
          cfg.font_name,
          cfg.text_color,
        ]
          .join(" ")
          .toLowerCase();

        const tpl = {
          id,
          category: cid,
          categoryName: cat.name,
          name,
          tags,
          previewBackdrop: cat.default_backdrop || "photo",
          config: cfg,
          searchText,
        };
        list.push(tpl);
        byId.set(id, tpl);
      }
    }
  }

  _cachedTemplates = list;
  _cachedById = byId;
  return _cachedTemplates;
}

export function getTemplateById(id) {
  if (!_cachedById) getAllTemplates();
  return _cachedById.get(id) || null;
}

/**
 * Multi-token AND filter across all 1,312 templates (completes in < 5 ms).
 */
export function searchTemplates({
  query = "",
  category = "all",
  layout = "all",
  favoriteIds = null,
  onlyFavorites = false,
} = {}) {
  const all = getAllTemplates();
  const tokens = String(query || "")
    .trim()
    .toLowerCase()
    .split(/\s+/)
    .filter(Boolean);
  const favSet = favoriteIds instanceof Set ? favoriteIds : new Set();
  const wantFav = onlyFavorites || category === "__favorites__" || layout === "favorites";

  const results = [];
  for (let i = 0; i < all.length; i++) {
    const tpl = all[i];
    if (wantFav && !favSet.has(tpl.id)) continue;
    if (category && category !== "all" && category !== "__favorites__" && tpl.category !== category) {
      continue;
    }
    if (layout === "tiled" && tpl.config.layout_mode !== "tiled") continue;
    if (layout === "single" && tpl.config.layout_mode !== "single") continue;

    if (tokens.length > 0) {
      let ok = true;
      for (let t = 0; t < tokens.length; t++) {
        if (!tpl.searchText.includes(tokens[t])) {
          ok = false;
          break;
        }
      }
      if (!ok) continue;
    }
    results.push(tpl);
  }
  return results;
}

export function loadFavoriteTemplateIds() {
  try {
    const raw = localStorage.getItem(FAVORITES_LS_KEY);
    if (!raw) return new Set();
    const arr = JSON.parse(raw);
    return new Set(Array.isArray(arr) ? arr.filter((x) => typeof x === "string") : []);
  } catch {
    return new Set();
  }
}

export function saveFavoriteTemplateIds(favSet) {
  try {
    localStorage.setItem(FAVORITES_LS_KEY, JSON.stringify(Array.from(favSet)));
  } catch {
    // Ignore storage quota / private mode failures
  }
}

export function toggleFavoriteTemplateId(id) {
  const favs = loadFavoriteTemplateIds();
  let added = false;
  if (favs.has(id)) {
    favs.delete(id);
  } else {
    favs.add(id);
    added = true;
  }
  saveFavoriteTemplateIds(favs);
  return { favoriteIds: favs, added };
}

/**
 * Procedural cached sample canvas backdrops ("photo" | "document" | "dark" | "art")
 * for crisp zero-network live single-image template rendering.
 */
export function getSampleBackdropCanvas(kind = "photo", width = 360, height = 240) {
  const w = Math.max(120, Math.round(width));
  const h = Math.max(80, Math.round(height));
  const key = `${kind}:${w}x${h}`;
  if (_sampleBackdropCache.has(key)) return _sampleBackdropCache.get(key);

  const c = document.createElement("canvas");
  c.width = w;
  c.height = h;
  const ctx = c.getContext("2d");

  if (kind === "document") {
    ctx.fillStyle = "#E2E8F0";
    ctx.fillRect(0, 0, w, h);
    const padX = Math.max(12, Math.round(w / 14));
    const padY = Math.max(8, Math.round(h / 14));
    ctx.fillStyle = "#FFFFFF";
    ctx.strokeStyle = "#CBD5E1";
    ctx.lineWidth = 1.5;
    ctx.fillRect(padX, padY, w - padX * 2, h - padY * 2);
    ctx.strokeRect(padX, padY, w - padX * 2, h - padY * 2);

    ctx.fillStyle = "#1E293B";
    ctx.fillRect(padX + 14, padY + 14, Math.round(w * 0.48), 12);
    ctx.strokeStyle = "#3B82F6";
    ctx.beginPath();
    ctx.moveTo(padX + 14, padY + 33);
    ctx.lineTo(w - padX - 14, padY + 33);
    ctx.stroke();

    ctx.fillStyle = "rgba(148, 163, 184, 0.78)";
    let y = padY + 44;
    let idx = 0;
    while (y < h - padY - 18) {
      const lw = Math.round((w - padX * 2 - 28) * (idx % 3 === 0 ? 0.7 : 0.94));
      ctx.fillRect(padX + 14, y, lw, 5);
      y += 14;
      idx++;
    }
  } else if (kind === "dark") {
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, "#080C18");
    grad.addColorStop(1, "#161B32");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    const step = Math.max(20, Math.round(w / 14));
    ctx.lineWidth = 1;
    ctx.strokeStyle = "rgba(56, 189, 248, 0.14)";
    for (let x = 0; x < w; x += step) {
      ctx.beginPath();
      ctx.moveTo(x, 0);
      ctx.lineTo(x, h);
      ctx.stroke();
    }
    ctx.strokeStyle = "rgba(168, 85, 247, 0.12)";
    for (let y = 0; y < h; y += step) {
      ctx.beginPath();
      ctx.moveTo(0, y);
      ctx.lineTo(w, y);
      ctx.stroke();
    }
    const g1 = ctx.createRadialGradient(w * 0.3, h * 0.42, 6, w * 0.3, h * 0.42, w * 0.28);
    g1.addColorStop(0, "rgba(14, 165, 233, 0.25)");
    g1.addColorStop(1, "rgba(14, 165, 233, 0)");
    ctx.fillStyle = g1;
    ctx.fillRect(0, 0, w, h);

    const g2 = ctx.createRadialGradient(w * 0.72, h * 0.55, 6, w * 0.72, h * 0.55, w * 0.28);
    g2.addColorStop(0, "rgba(236, 72, 153, 0.22)");
    g2.addColorStop(1, "rgba(236, 72, 153, 0)");
    ctx.fillStyle = g2;
    ctx.fillRect(0, 0, w, h);
  } else if (kind === "art") {
    const grad = ctx.createLinearGradient(0, 0, w, h);
    grad.addColorStop(0, "#312E81");
    grad.addColorStop(0.5, "#4C1D95");
    grad.addColorStop(1, "#164E63");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, w, h);

    ctx.save();
    ctx.fillStyle = "rgba(254, 243, 199, 0.22)";
    ctx.strokeStyle = "rgba(253, 230, 138, 0.65)";
    ctx.lineWidth = 2;
    ctx.beginPath();
    ctx.ellipse(w * 0.5, h * 0.46, w * 0.18, h * 0.25, 0, 0, Math.PI * 2);
    ctx.fill();
    ctx.stroke();
    ctx.strokeStyle = "rgba(248, 250, 252, 0.35)";
    ctx.strokeRect(10, 10, w - 20, h - 20);
    ctx.restore();
  } else {
    // "photo" scenic sky + sun + mountain silhouettes
    const sky = ctx.createLinearGradient(0, 0, 0, h * 0.74);
    sky.addColorStop(0, "#1C3A76");
    sky.addColorStop(0.65, "#3B82F6");
    sky.addColorStop(1, "#F59E0B");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, w, h);

    const sunR = Math.max(14, Math.round(Math.min(w, h) / 7));
    const sx = w * 0.72;
    const sy = h * 0.44;
    const glow = ctx.createRadialGradient(sx, sy, 2, sx, sy, sunR * 2.2);
    glow.addColorStop(0, "rgba(254, 249, 195, 0.95)");
    glow.addColorStop(0.5, "rgba(253, 224, 71, 0.35)");
    glow.addColorStop(1, "rgba(253, 224, 71, 0)");
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, w, h);

    ctx.fillStyle = "#1E293B";
    ctx.beginPath();
    ctx.moveTo(0, h * 0.72);
    ctx.lineTo(w * 0.24, h * 0.50);
    ctx.lineTo(w * 0.48, h * 0.66);
    ctx.lineTo(w * 0.76, h * 0.46);
    ctx.lineTo(w, h * 0.68);
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#0F172A";
    ctx.beginPath();
    ctx.moveTo(0, h * 0.84);
    ctx.lineTo(w * 0.34, h * 0.64);
    ctx.lineTo(w * 0.64, h * 0.78);
    ctx.lineTo(w, h * 0.66);
    ctx.lineTo(w, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    ctx.fill();
  }

  _sampleBackdropCache.set(key, c);
  return c;
}
