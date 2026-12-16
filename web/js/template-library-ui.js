/**
 * Interactive 1,312-template browser modal with category filtering, multi-keyword instant search,
 * lazy 60 FPS Canvas 2D thumbnail rendering, live single-image inspector, and 1-click apply.
 */

import { getLocale, t } from "./i18n.js";
import { cloneConfig } from "./models.js";
import {
  getAllTemplates,
  getSampleBackdropCanvas,
  getTemplateById,
  getTemplateCategories,
  loadFavoriteTemplateIds,
  searchTemplates,
  toggleFavoriteTemplateId,
} from "./template-library.js";
import { drawWatermarkOverlay } from "./watermark-engine.js";

const $ = (id) => document.getElementById(id);

const BATCH_SIZE = 48;
const THUMB_W = 270;
const THUMB_H = 180;
const DETAIL_MAX_W = 540;
const DETAIL_MAX_H = 360;

const ANCHOR_LABELS = {
  top_left: "左上角",
  top_center: "顶部居中",
  top_right: "右上角",
  middle_left: "左侧居中",
  center: "正中心",
  middle_right: "右侧居中",
  bottom_left: "左下角",
  bottom_center: "底部居中",
  bottom_right: "右下角",
};

export class TemplateLibraryController {
  constructor({ workApp, toast, trackEvent } = {}) {
    this.workApp = workApp;
    this._toast = toast || (() => {});
    this._trackEvent = trackEvent || (() => {});

    this.categories = getTemplateCategories();
    this.allTemplates = getAllTemplates();
    this.favoriteIds = loadFavoriteTemplateIds();

    this.isOpen = false;
    this.query = "";
    this.category = "all";
    this.layout = "all"; // "all" | "tiled" | "single" | "favorites"
    this.backdropMode = "auto"; // "auto" | "current" | "photo" | "document" | "dark" | "art"
    this.customText = "";

    this.filtered = this.allTemplates;
    this.renderedCount = 0;
    this.selectedId = this.allTemplates[0]?.id || "";

    this._searchTimer = null;
    this._renderQueue = [];
    this._rafScheduled = false;
    this._renderGeneration = 0;
    this._cardObserver = null;
    this._sentinelObserver = null;
    this._userBackdropCache = new WeakMap();

    this._bindEvents();
  }

  _bindEvents() {
    const openBtns = [$("btnOpenTemplateLib"), $("btnQuickOpenTemplateLib")].filter(Boolean);
    openBtns.forEach((btn) => btn.addEventListener("click", () => this.open()));

    $("btnTplClose")?.addEventListener("click", () => this.close());
    $("templateLibModal")?.addEventListener("click", (e) => {
      if (e.target === $("templateLibModal")) this.close();
    });

    document.addEventListener("keydown", (e) => {
      if (this.isOpen && e.key === "Escape") {
        e.stopPropagation();
        this.close();
      }
    });

    $("txtTplSearch")?.addEventListener("input", () => {
      this.query = $("txtTplSearch").value || "";
      $("btnTplSearchClear")?.classList.toggle("hidden", !this.query.trim());
      if (this._searchTimer) clearTimeout(this._searchTimer);
      this._searchTimer = setTimeout(() => this._applyFilters(), 65);
    });

    $("btnTplSearchClear")?.addEventListener("click", () => {
      const inp = $("txtTplSearch");
      if (inp) {
        inp.value = "";
        inp.focus();
      }
      this.query = "";
      $("btnTplSearchClear")?.classList.add("hidden");
      this._applyFilters();
    });

    document.querySelectorAll("#tplLayoutFilters [data-tpl-layout]").forEach((btn) => {
      btn.addEventListener("click", () => {
        this.layout = btn.dataset.tplLayout || "all";
        document.querySelectorAll("#tplLayoutFilters [data-tpl-layout]").forEach((b) => {
          b.classList.toggle("active", b === btn);
        });
        this._applyFilters();
      });
    });

    $("selTplBackdrop")?.addEventListener("change", () => {
      this.backdropMode = $("selTplBackdrop").value || "auto";
      this._invalidateAllRenderedCanvases();
    });

    $("txtTplPreviewText")?.addEventListener("input", () => {
      this.customText = $("txtTplPreviewText").value || "";
      this._invalidateAllRenderedCanvases();
    });

    $("btnTplFavToggle")?.addEventListener("click", () => {
      if (!this.selectedId) return;
      const { favoriteIds, added } = toggleFavoriteTemplateId(this.selectedId);
      this.favoriteIds = favoriteIds;
      this._renderCategorySidebar();
      this._refreshInspector();
      if (this.category === "__favorites__" || this.layout === "favorites") {
        this._applyFilters();
      } else {
        const starBtn = document.querySelector(`.tpl-card[data-tpl-id="${CSS.escape(this.selectedId)}"] .tpl-card-fav`);
        if (starBtn) {
          starBtn.classList.toggle("is-fav", added);
          starBtn.textContent = added ? "★" : "☆";
        }
      }
      this._toast(added ? "已添加到模板收藏" : "已取消收藏");
    });

    $("btnTplApply")?.addEventListener("click", () => {
      if (this.selectedId) this.applyTemplateById(this.selectedId);
    });

    // Setup lazy viewport IntersectionObserver for card canvases
    const scrollRoot = $("tplGridScroll");
    if (typeof IntersectionObserver !== "undefined" && scrollRoot) {
      this._cardObserver = new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            if (!entry.isIntersecting) continue;
            const canvas = entry.target;
            const key = this._currentRenderKey();
            if (canvas.dataset.renderedKey === key) continue;
            this._enqueueCanvasRender(canvas);
          }
        },
        { root: scrollRoot, rootMargin: "280px 0px" },
      );

      this._sentinelObserver = new IntersectionObserver(
        (entries) => {
          if (entries.some((e) => e.isIntersecting) && this.renderedCount < this.filtered.length) {
            this._appendNextBatch();
          }
        },
        { root: scrollRoot, rootMargin: "320px 0px" },
      );
    }
  }

  _syncBackdropSelectAvailability() {
    const sel = $("selTplBackdrop");
    if (!sel) return;
    const hasCurrent = this._getCurrentUserMediaItem() !== null;
    const optCurrent = sel.querySelector('option[value="current"]');
    if (optCurrent) optCurrent.disabled = !hasCurrent;
    if (!hasCurrent && sel.value === "current") {
      sel.value = "auto";
      this.backdropMode = "auto";
    }
  }

  _getCurrentUserMediaItem() {
    if (!this.workApp || !this.workApp.itemOrder?.length) return null;
    const id = this.workApp.selectedId && this.workApp.items.has(this.workApp.selectedId)
      ? this.workApp.selectedId
      : this.workApp.itemOrder[0];
    const item = this.workApp.items.get(id);
    if (!item || !item.previewCanvas) return null;
    return item;
  }

  _getCoverCanvasForUserItem(item, width, height) {
    const cacheKey = `${width}x${height}`;
    let map = this._userBackdropCache.get(item.previewCanvas);
    if (!map) {
      map = new Map();
      this._userBackdropCache.set(item.previewCanvas, map);
    }
    if (map.has(cacheKey)) return map.get(cacheKey);

    const c = document.createElement("canvas");
    c.width = width;
    c.height = height;
    const ctx = c.getContext("2d");
    const src = item.previewCanvas;
    const scale = Math.max(width / Math.max(1, src.width), height / Math.max(1, src.height));
    const dw = src.width * scale;
    const dh = src.height * scale;
    const dx = (width - dw) / 2;
    const dy = (height - dh) / 2;
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = "high";
    ctx.drawImage(src, dx, dy, dw, dh);
    map.set(cacheKey, c);
    return c;
  }

  _resolveBackdropAndRef(tpl, targetW, targetH) {
    const userItem = this._getCurrentUserMediaItem();
    const useCurrent = this.backdropMode === "current" && userItem !== null;
    if (useCurrent) {
      const bgCanvas = this._getCoverCanvasForUserItem(userItem, targetW, targetH);
      return {
        backdrop: bgCanvas,
        refW: userItem.origW || 900,
        refH: userItem.origH || 600,
      };
    }

    const kind =
      this.backdropMode === "auto" || this.backdropMode === "current"
        ? tpl.previewBackdrop || "photo"
        : this.backdropMode;
    return {
      backdrop: getSampleBackdropCanvas(kind, targetW, targetH),
      refW: 900,
      refH: 600,
    };
  }

  _effectiveConfig(tpl) {
    const cfg = cloneConfig(tpl.config);
    const custom = (this.customText || "").trim();
    if (custom) cfg.text = custom;
    return cfg;
  }

  _currentRenderKey() {
    const userItem = this._getCurrentUserMediaItem();
    const activeId = this.backdropMode === "current" && userItem ? userItem.id : "none";
    return `${this.backdropMode}|${activeId}|${this.customText}|${this._renderGeneration}`;
  }

  open() {
    const modal = $("templateLibModal");
    if (!modal) return;

    this._syncBackdropSelectAvailability();
    const hasCurrent = this._getCurrentUserMediaItem() !== null;
    if (hasCurrent && $("selTplBackdrop")) {
      $("selTplBackdrop").value = "current";
      this.backdropMode = "current";
    } else if ($("selTplBackdrop") && $("selTplBackdrop").value === "current") {
      $("selTplBackdrop").value = "auto";
      this.backdropMode = "auto";
    }

    modal.classList.remove("hidden");
    this.isOpen = true;
    this._renderCategorySidebar();
    this._applyFilters();
    this._invalidateAllRenderedCanvases();
    $("txtTplSearch")?.focus();
    this._trackEvent("template_library_opened", { total: this.allTemplates.length });
  }

  close() {
    const modal = $("templateLibModal");
    if (!modal) return;
    modal.classList.add("hidden");
    this.isOpen = false;
  }

  refreshTranslations() {
    if (!this.isOpen) return;
    this._renderCategorySidebar();
    this._updateCountLabel();
    this._refreshInspector();
  }

  _catLocalizedName(cat) {
    const loc = getLocale();
    if (loc === "zh-CN") return cat.name;
    return (cat.i18n && cat.i18n[loc]) || cat.name;
  }

  _renderCategorySidebar() {
    const host = $("tplCatList");
    if (!host) return;
    host.innerHTML = "";

    // Count matches per category under active search query & layout filter (so users see hits per category)
    const matchingWithoutCat = searchTemplates({
      query: this.query,
      category: "all",
      layout: this.layout === "favorites" ? "all" : this.layout,
      favoriteIds: this.favoriteIds,
      onlyFavorites: this.layout === "favorites",
    });
    const perCat = new Map();
    for (const item of matchingWithoutCat) {
      perCat.set(item.category, (perCat.get(item.category) || 0) + 1);
    }

    const mkBtn = (id, icon, label, count) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "tpl-cat-btn" + (this.category === id ? " active" : "");
      btn.dataset.catId = id;
      const left = document.createElement("span");
      left.className = "tpl-cat-label";
      left.textContent = `${icon} ${label}`;
      const badge = document.createElement("span");
      badge.className = "tpl-cat-count";
      badge.textContent = String(count);
      btn.append(left, badge);
      btn.addEventListener("click", () => {
        this.category = id;
        this._applyFilters();
      });
      return btn;
    };

    host.appendChild(mkBtn("all", "📚", t("全部模板"), matchingWithoutCat.length));
    const favMatches = searchTemplates({
      query: this.query,
      category: "all",
      layout: this.layout,
      favoriteIds: this.favoriteIds,
      onlyFavorites: true,
    }).length;
    host.appendChild(mkBtn("__favorites__", "⭐", t("我的收藏"), favMatches));

    for (const cat of this.categories) {
      host.appendChild(mkBtn(cat.id, cat.icon, this._catLocalizedName(cat), perCat.get(cat.id) || 0));
    }
  }

  _updateCountLabel() {
    const lbl = $("lblTplCount");
    if (!lbl) return;
    lbl.textContent = `${this.filtered.length} / ${this.allTemplates.length}`;
  }

  _applyFilters() {
    this.filtered = searchTemplates({
      query: this.query,
      category: this.category,
      layout: this.layout,
      favoriteIds: this.favoriteIds,
      onlyFavorites: this.category === "__favorites__" || this.layout === "favorites",
    });

    this._renderCategorySidebar();
    this._updateCountLabel();

    if (this.filtered.length > 0 && !this.filtered.some((tItem) => tItem.id === this.selectedId)) {
      this.selectedId = this.filtered[0].id;
    }

    this._rebuildGridFromScratch();
    this._refreshInspector();
  }

  _rebuildGridFromScratch() {
    const grid = $("tplGrid");
    const empty = $("tplEmptyHint");
    const sentinel = $("tplLoadMoreSentinel");
    if (!grid) return;

    if (this._cardObserver) this._cardObserver.disconnect();
    if (this._sentinelObserver) this._sentinelObserver.disconnect();
    this._renderQueue.length = 0;
    this._renderGeneration++;
    grid.innerHTML = "";
    this.renderedCount = 0;

    if (this.filtered.length === 0) {
      empty?.classList.remove("hidden");
      sentinel?.classList.add("hidden");
      return;
    }

    empty?.classList.add("hidden");
    this._appendNextBatch();
    if (sentinel && this._sentinelObserver) {
      sentinel.classList.toggle("hidden", this.renderedCount >= this.filtered.length);
      this._sentinelObserver.observe(sentinel);
    }
  }

  _appendNextBatch() {
    const grid = $("tplGrid");
    const sentinel = $("tplLoadMoreSentinel");
    if (!grid) return;

    const end = Math.min(this.filtered.length, this.renderedCount + BATCH_SIZE);
    const frag = document.createDocumentFragment();
    const newCanvases = [];

    for (let i = this.renderedCount; i < end; i++) {
      const tpl = this.filtered[i];
      const card = this._createCardEl(tpl);
      frag.appendChild(card);
      const canvas = card.querySelector("canvas");
      if (canvas) newCanvases.push(canvas);
    }

    grid.appendChild(frag);
    this.renderedCount = end;

    if (sentinel) {
      sentinel.classList.toggle("hidden", this.renderedCount >= this.filtered.length);
    }

    // Eagerly queue first visible cards & observe all cards for scroll-driven rendering
    const eagerCount = Math.min(newCanvases.length, 15);
    for (let i = 0; i < newCanvases.length; i++) {
      const c = newCanvases[i];
      if (this._cardObserver) this._cardObserver.observe(c);
      if (i < eagerCount) this._enqueueCanvasRender(c);
    }
  }

  _createCardEl(tpl) {
    const card = document.createElement("div");
    card.className = "tpl-card" + (tpl.id === this.selectedId ? " selected" : "");
    card.dataset.tplId = tpl.id;
    card.tabIndex = 0;

    const stage = document.createElement("div");
    stage.className = "tpl-card-stage";

    const canvas = document.createElement("canvas");
    canvas.width = THUMB_W;
    canvas.height = THUMB_H;
    canvas.className = "tpl-card-canvas";
    canvas.dataset.tplId = tpl.id;
    stage.appendChild(canvas);

    const layoutPill = document.createElement("span");
    layoutPill.className = "tpl-card-pill";
    layoutPill.textContent =
      tpl.config.layout_mode === "tiled"
        ? t("全图平铺")
        : t(ANCHOR_LABELS[tpl.config.anchor] || "单点");
    stage.appendChild(layoutPill);

    const favBtn = document.createElement("button");
    favBtn.type = "button";
    const isFav = this.favoriteIds.has(tpl.id);
    favBtn.className = "tpl-card-fav" + (isFav ? " is-fav" : "");
    favBtn.textContent = isFav ? "★" : "☆";
    favBtn.title = t("收藏模板");
    favBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      const res = toggleFavoriteTemplateId(tpl.id);
      this.favoriteIds = res.favoriteIds;
      favBtn.classList.toggle("is-fav", res.added);
      favBtn.textContent = res.added ? "★" : "☆";
      this._renderCategorySidebar();
      if (tpl.id === this.selectedId) this._refreshInspector();
      if (this.category === "__favorites__" || this.layout === "favorites") {
        this._applyFilters();
      }
    });
    stage.appendChild(favBtn);

    const applyBtn = document.createElement("button");
    applyBtn.type = "button";
    applyBtn.className = "tpl-card-quick-apply";
    applyBtn.textContent = t("套用");
    applyBtn.addEventListener("click", (e) => {
      e.stopPropagation();
      this.applyTemplateById(tpl.id);
    });
    stage.appendChild(applyBtn);

    const footer = document.createElement("div");
    footer.className = "tpl-card-footer";
    const title = document.createElement("div");
    title.className = "tpl-card-title";
    title.textContent = tpl.name;
    title.title = tpl.name;
    footer.appendChild(title);

    card.append(stage, footer);

    card.addEventListener("click", () => this.selectTemplate(tpl.id));
    card.addEventListener("dblclick", () => this.applyTemplateById(tpl.id));
    card.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        this.selectTemplate(tpl.id);
      }
    });
    return card;
  }

  _enqueueCanvasRender(canvas) {
    if (!canvas) return;
    if (!this._renderQueue.includes(canvas)) {
      this._renderQueue.push(canvas);
    }
    this._scheduleRenderFlush();
  }

  _scheduleRenderFlush() {
    if (this._rafScheduled) return;
    this._rafScheduled = true;
    requestAnimationFrame(() => {
      this._rafScheduled = false;
      const key = this._currentRenderKey();
      const budget = 6;
      let done = 0;
      while (this._renderQueue.length > 0 && done < budget) {
        const canvas = this._renderQueue.shift();
        if (!canvas || !canvas.isConnected) continue;
        if (canvas.dataset.renderedKey === key) continue;
        this._renderCardCanvas(canvas, key);
        done++;
      }
      if (this._renderQueue.length > 0) {
        this._scheduleRenderFlush();
      }
    });
  }

  _renderCardCanvas(canvas, key) {
    const tpl = getTemplateById(canvas.dataset.tplId);
    if (!tpl) return;
    const { backdrop, refW, refH } = this._resolveBackdropAndRef(tpl, canvas.width, canvas.height);
    const ctx = canvas.getContext("2d");
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.drawImage(backdrop, 0, 0, canvas.width, canvas.height);
    const cfg = this._effectiveConfig(tpl);
    drawWatermarkOverlay(ctx, canvas.width, canvas.height, cfg, refW, refH, {});
    canvas.dataset.renderedKey = key;
  }

  _invalidateAllRenderedCanvases() {
    this._renderGeneration++;
    this._renderQueue.length = 0;
    const grid = $("tplGrid");
    if (grid) {
      const canvases = Array.from(grid.querySelectorAll("canvas.tpl-card-canvas"));
      for (const c of canvases) {
        delete c.dataset.renderedKey;
        const rect = c.getBoundingClientRect();
        if (rect.width > 0 && rect.bottom >= -240 && rect.top <= window.innerHeight + 240) {
          this._renderQueue.push(c);
        }
      }
      this._scheduleRenderFlush();
    }
    this._refreshInspector();
  }

  selectTemplate(tplId) {
    if (this.selectedId) {
      const prev = document.querySelector(`.tpl-card[data-tpl-id="${CSS.escape(this.selectedId)}"]`);
      prev?.classList.remove("selected");
    }
    this.selectedId = tplId;
    const cur = document.querySelector(`.tpl-card[data-tpl-id="${CSS.escape(tplId)}"]`);
    cur?.classList.add("selected");
    this._refreshInspector();
  }

  _refreshInspector() {
    const tpl = getTemplateById(this.selectedId) || this.filtered[0] || this.allTemplates[0];
    if (!tpl) return;
    this.selectedId = tpl.id;

    const canvas = $("tplDetailCanvas");
    if (canvas) {
      const userItem = this._getCurrentUserMediaItem();
      let cw = DETAIL_MAX_W;
      let ch = DETAIL_MAX_H;
      if (this.backdropMode === "current" && userItem) {
        const aspect = userItem.origH / Math.max(1, userItem.origW);
        if (aspect > DETAIL_MAX_H / DETAIL_MAX_W) {
          ch = DETAIL_MAX_H;
          cw = Math.max(180, Math.round(ch / aspect));
        } else {
          cw = DETAIL_MAX_W;
          ch = Math.max(180, Math.round(cw * aspect));
        }
      }
      canvas.width = cw;
      canvas.height = ch;

      const { backdrop, refW, refH } = this._resolveBackdropAndRef(tpl, cw, ch);
      const ctx = canvas.getContext("2d");
      ctx.clearRect(0, 0, cw, ch);
      ctx.drawImage(backdrop, 0, 0, cw, ch);
      const cfg = this._effectiveConfig(tpl);
      drawWatermarkOverlay(ctx, cw, ch, cfg, refW, refH, {});
    }

    if ($("tplDetailTitle")) $("tplDetailTitle").textContent = tpl.name;
    const cat = this.categories.find((c) => c.id === tpl.category);
    if ($("tplDetailCategory")) {
      $("tplDetailCategory").textContent = cat ? `${cat.icon} ${this._catLocalizedName(cat)}` : tpl.categoryName;
    }

    const paramsHost = $("tplDetailParams");
    if (paramsHost) {
      paramsHost.innerHTML = "";
      const c = this._effectiveConfig(tpl);
      const chips = [
        c.layout_mode === "tiled" ? t("全图平铺") : t(ANCHOR_LABELS[c.anchor] || "单点"),
        c.font_name,
        `${c.font_size}px`,
        `${c.opacity}%`,
        `${c.rotation}°`,
        c.text_color,
      ];
      for (const txt of chips) {
        const sp = document.createElement("span");
        sp.className = "tpl-param-chip";
        sp.textContent = txt;
        paramsHost.appendChild(sp);
      }
    }

    const tagsHost = $("tplDetailTags");
    if (tagsHost) {
      tagsHost.innerHTML = "";
      for (const tag of tpl.tags.slice(0, 8)) {
        const sp = document.createElement("span");
        sp.className = "tpl-tag-chip";
        sp.textContent = `#${tag}`;
        tagsHost.appendChild(sp);
      }
    }

    const favBtn = $("btnTplFavToggle");
    if (favBtn) {
      const isFav = this.favoriteIds.has(tpl.id);
      favBtn.textContent = isFav ? `★ ${t("已收藏")}` : `☆ ${t("收藏")}`;
      favBtn.classList.toggle("active", isFav);
    }
  }

  applyTemplateById(tplId) {
    const tpl = getTemplateById(tplId);
    if (!tpl || !this.workApp) return;

    const cfg = this._effectiveConfig(tpl);
    this.workApp._applyConfigToUI(cfg);
    this.workApp._onControlChanged();
    if ($("presetSelect")) $("presetSelect").value = "";
    this.close();
    this._toast(`已套用模板「${tpl.name}」`);
    this._trackEvent("template_applied", { template_id: tpl.id, category: tpl.category });
  }
}
