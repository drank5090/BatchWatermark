"""PySide6 Desktop dialog for browsing the 1,312-template library with live single-image
async rendering, category filtering, multi-keyword instant search, and favorites."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from PIL import Image
from PySide6.QtCore import QObject, QRunnable, QSize, Qt, QThreadPool, QTimer, Signal
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from ..engine import apply_watermark
from ..i18n import get_locale
from ..models import LayoutMode, WatermarkConfig
from ..presets import default_preset_storage_path
from ..template_library import (
    WatermarkTemplate,
    build_sample_backdrop_pil,
    get_all_templates,
    get_template_by_id,
    get_template_categories,
    search_templates,
)
from ..workers import pil_rgba_to_qimage

PAGE_BATCH = 36
THUMB_SIZE = (256, 170)
DETAIL_MAX_W = 340
DETAIL_MAX_H = 228


def default_favorites_storage_path() -> Path:
    return default_preset_storage_path().parent / "template_favorites.json"


def _fit_cover_pil(src: Image.Image, target_size: tuple[int, int]) -> Image.Image:
    """Scale-and-crop an RGBA/RGB image cleanly to fill `target_size`."""
    tw, th = target_size
    rgba = src if src.mode == "RGBA" else src.convert("RGBA")
    sw, sh = rgba.size
    if sw <= 0 or sh <= 0:
        return build_sample_backdrop_pil("photo", target_size)
    scale = max(tw / sw, th / sh)
    nw = max(tw, int(round(sw * scale)))
    nh = max(th, int(round(sh * scale)))
    resized = rgba.resize((nw, nh), Image.Resampling.BILINEAR)
    left = max(0, (nw - tw) // 2)
    top = max(0, (nh - th) // 2)
    return resized.crop((left, top, left + tw, top + th))


class _ThumbSignals(QObject):
    ready = Signal(int, str, str, QImage)


class _TplThumbTask(QRunnable):
    """Background worker rendering a single-image template preview into a detached QImage."""

    def __init__(
        self,
        generation: int,
        tpl_id: str,
        cache_key: str,
        backdrop: Image.Image,
        config: WatermarkConfig,
        ref_size: tuple[int, int],
        signals: _ThumbSignals,
    ) -> None:
        super().__init__()
        self._generation = generation
        self._tpl_id = tpl_id
        self._cache_key = cache_key
        self._backdrop = backdrop
        self._config = config
        self._ref_size = ref_size
        self._signals = signals

    def run(self) -> None:
        try:
            rendered = apply_watermark(self._backdrop, self._config, reference_size=self._ref_size)
            qimg = pil_rgba_to_qimage(rendered).copy()
            self._signals.ready.emit(self._generation, self._tpl_id, self._cache_key, qimg)
        except Exception:  # noqa: BLE001
            pass


class TemplatePreviewCard(QFrame):
    """Selectable thumbnail card displaying live single-image watermark output."""

    clicked = Signal(str)
    apply_clicked = Signal(str)

    def __init__(self, tpl: WatermarkTemplate, is_fav: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.tpl_id = tpl.id
        self.setObjectName("TemplateCard")
        self.setProperty("selected", False)
        self.setFixedSize(272, 224)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        lay = QVBoxLayout(self)
        lay.setContentsMargins(7, 7, 7, 7)
        lay.setSpacing(6)

        self._thumb = QLabel("渲染中...")
        self._thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb.setFixedSize(*THUMB_SIZE)
        self._thumb.setStyleSheet("background-color: #0D1016; border-radius: 6px; color: #9CA3AF;")
        lay.addWidget(self._thumb)

        bottom = QHBoxLayout()
        bottom.setSpacing(6)
        self._title = QLabel(tpl.name)
        self._title.setToolTip(tpl.name)
        self._title.setStyleSheet("font-size: 12px; font-weight: 600; color: #E5E7EB;")
        bottom.addWidget(self._title, 1)

        badge = "⭐" if is_fav else ("平铺" if tpl.config.layout_mode == LayoutMode.TILED else "单点")
        self._badge = QLabel(badge)
        self._badge.setStyleSheet(
            "font-size: 10px; padding: 1px 6px; border-radius: 5px; "
            "background-color: #202634; color: #93C5FD; border: 1px solid #30384B;"
        )
        bottom.addWidget(self._badge)

        self._btn_apply = QPushButton("套用")
        self._btn_apply.setObjectName("GhostButton")
        self._btn_apply.setFixedHeight(22)
        self._btn_apply.setStyleSheet("padding: 1px 7px; font-size: 11px;")
        self._btn_apply.clicked.connect(lambda: self.apply_clicked.emit(self.tpl_id))
        bottom.addWidget(self._btn_apply)

        lay.addLayout(bottom)

    def set_pixmap(self, pm: QPixmap) -> None:
        self._thumb.setText("")
        self._thumb.setPixmap(pm)

    def set_selected(self, selected: bool) -> None:
        self.setProperty("selected", selected)
        self.style().unpolish(self)
        self.style().polish(self)

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.tpl_id)
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self.apply_clicked.emit(self.tpl_id)
        super().mouseDoubleClickEvent(event)


class TemplateLibraryDialog(QDialog):
    """Desktop modal browser for the 1,312 categorized templates with live rendering & search."""

    def __init__(
        self,
        current_preview_image: Image.Image | None = None,
        *,
        favorites_path: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._current_image = current_preview_image
        self._favorites_path = Path(favorites_path) if favorites_path else default_favorites_storage_path()
        self._favorite_ids: set[str] = self._load_favorites()

        self._categories = get_template_categories()
        self._all_templates = get_all_templates()
        self._filtered: list[WatermarkTemplate] = list(self._all_templates)
        self._visible_limit = PAGE_BATCH

        self._selected_category = "all"
        self._selected_id: str = self._all_templates[0].id if self._all_templates else ""
        self.selected_template: WatermarkTemplate | None = None
        self.selected_config: WatermarkConfig | None = None

        self._generation = 0
        self._cards: dict[str, TemplatePreviewCard] = {}
        self._thumb_cache: dict[tuple[str, str], QPixmap] = {}
        self._user_cover_cache: dict[tuple[int, int], Image.Image] = {}

        self._pool = QThreadPool(self)
        self._pool.setMaxThreadCount(4)
        self._thumb_signals = _ThumbSignals(self)
        self._thumb_signals.ready.connect(self._on_thumb_ready)

        self._search_timer = QTimer(self)
        self._search_timer.setSingleShot(True)
        self._search_timer.setInterval(120)
        self._search_timer.timeout.connect(self._apply_filters)

        self.setWindowTitle("📚 精选分类水印模板库（1,312 款 · 实时单图渲染与搜索）")
        self.resize(1240, 800)
        self.setMinimumSize(980, 660)

        self._build_ui()
        self._populate_categories()
        self._apply_filters()

    def _load_favorites(self) -> set[str]:
        try:
            if self._favorites_path.is_file():
                data = json.loads(self._favorites_path.read_text(encoding="utf-8"))
                if isinstance(data, list):
                    return {str(x) for x in data}
        except Exception:  # noqa: BLE001
            pass
        return set()

    def _save_favorites(self) -> None:
        try:
            self._favorites_path.parent.mkdir(parents=True, exist_ok=True)
            self._favorites_path.write_text(
                json.dumps(sorted(self._favorite_ids), ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception:  # noqa: BLE001
            pass

    def _build_ui(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 12, 12, 12)
        root.setSpacing(10)

        # ---- Top Search & Live Preview Controls Bar ----
        top_row = QHBoxLayout()
        top_row.setSpacing(8)

        self._search_edit = QLineEdit()
        self._search_edit.setPlaceholderText("🔍 搜索模板关键词（多词空格，如：红 合同 / PDF / 摄影 右下 / 赛博 / 印章）")
        self._search_edit.setClearButtonEnabled(True)
        self._search_edit.textChanged.connect(lambda _t: self._search_timer.start())
        top_row.addWidget(self._search_edit, 2)

        self._layout_combo = QComboBox()
        self._layout_combo.addItem("全部排布", "all")
        self._layout_combo.addItem("全图平铺", "tiled")
        self._layout_combo.addItem("单点角标", "single")
        self._layout_combo.addItem("⭐ 我的收藏", "favorites")
        self._layout_combo.currentIndexChanged.connect(self._apply_filters)
        top_row.addWidget(self._layout_combo)

        self._backdrop_combo = QComboBox()
        if self._current_image is not None:
            self._backdrop_combo.addItem("🖼️ 当前工作区图片", "current")
        self._backdrop_combo.addItem("🎯 自动适配场景底图", "auto")
        self._backdrop_combo.addItem("🌄 风景摄影样图", "photo")
        self._backdrop_combo.addItem("📄 浅色白纸文档", "document")
        self._backdrop_combo.addItem("🌃 深色暗调画布", "dark")
        self._backdrop_combo.addItem("🎨 原创插画底图", "art")
        self._backdrop_combo.currentIndexChanged.connect(self._on_preview_style_changed)
        top_row.addWidget(self._backdrop_combo)

        self._custom_text_edit = QLineEdit()
        self._custom_text_edit.setPlaceholderText("自定义预览文字（留空用默认文案）")
        self._custom_text_edit.setMaximumWidth(220)
        self._custom_text_edit.textChanged.connect(lambda _t: self._on_preview_style_changed())
        top_row.addWidget(self._custom_text_edit)

        self._count_lbl = QLabel(f"{len(self._all_templates)} / {len(self._all_templates)}")
        self._count_lbl.setObjectName("CountBadge")
        top_row.addWidget(self._count_lbl)

        root.addLayout(top_row)

        # ---- Main 3-Pane Body ----
        body = QHBoxLayout()
        body.setSpacing(10)

        # Left category sidebar
        self._cat_list = QListWidget()
        self._cat_list.setObjectName("TplCatList")
        self._cat_list.setFixedWidth(226)
        self._cat_list.currentItemChanged.connect(self._on_category_item_changed)
        body.addWidget(self._cat_list)

        # Center paginated preview grid
        center_col = QVBoxLayout()
        center_col.setSpacing(6)

        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        self._grid_host = QWidget()
        self._grid_layout = QGridLayout(self._grid_host)
        self._grid_layout.setContentsMargins(4, 4, 4, 4)
        self._grid_layout.setSpacing(10)
        self._grid_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self._scroll.setWidget(self._grid_host)
        center_col.addWidget(self._scroll, 1)

        self._btn_load_more = QPushButton("加载更多模板...")
        self._btn_load_more.setObjectName("GhostButton")
        self._btn_load_more.clicked.connect(self._load_more)
        center_col.addWidget(self._btn_load_more)

        body.addLayout(center_col, 1)

        # Right live single-image inspector
        inspector = QFrame()
        inspector.setObjectName("SectionCard")
        inspector.setFixedWidth(368)
        ins = QVBoxLayout(inspector)
        ins.setContentsMargins(12, 12, 12, 12)
        ins.setSpacing(10)

        head_row = QHBoxLayout()
        self._detail_cat_lbl = QLabel("分类")
        self._detail_cat_lbl.setStyleSheet(
            "font-size: 12px; font-weight: 600; color: #93C5FD; "
            "background-color: #1E3A5F; padding: 3px 9px; border-radius: 9px;"
        )
        head_row.addWidget(self._detail_cat_lbl)
        head_row.addStretch(1)
        self._btn_fav = QPushButton("☆ 收藏")
        self._btn_fav.setObjectName("GhostButton")
        self._btn_fav.clicked.connect(self.toggle_selected_favorite)
        head_row.addWidget(self._btn_fav)
        ins.addLayout(head_row)

        self._detail_img = QLabel()
        self._detail_img.setFixedSize(DETAIL_MAX_W, DETAIL_MAX_H)
        self._detail_img.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._detail_img.setStyleSheet("background-color: #0D1016; border: 1px solid #2B3240; border-radius: 8px;")
        ins.addWidget(self._detail_img)

        self._detail_title = QLabel("")
        self._detail_title.setWordWrap(True)
        self._detail_title.setStyleSheet("font-size: 14px; font-weight: 700; color: #FFFFFF;")
        ins.addWidget(self._detail_title)

        self._detail_params = QLabel("")
        self._detail_params.setWordWrap(True)
        self._detail_params.setStyleSheet("font-size: 12px; color: #CBD5E1; line-height: 1.45;")
        ins.addWidget(self._detail_params)

        self._detail_tags = QLabel("")
        self._detail_tags.setWordWrap(True)
        self._detail_tags.setStyleSheet("font-size: 11px; color: #9CA3AF;")
        ins.addWidget(self._detail_tags)

        ins.addStretch(1)

        self._btn_apply = QPushButton("✨ 套用到当前工作区")
        self._btn_apply.setObjectName("PrimaryButton")
        self._btn_apply.setFixedHeight(40)
        self._btn_apply.clicked.connect(self.apply_selected)
        ins.addWidget(self._btn_apply)

        btn_cancel = QPushButton("关闭")
        btn_cancel.setObjectName("GhostButton")
        btn_cancel.clicked.connect(self.reject)
        ins.addWidget(btn_cancel)

        body.addWidget(inspector)
        root.addLayout(body, 1)

    def _populate_categories(self) -> None:
        self._cat_list.blockSignals(True)
        cur_cat = self._selected_category
        self._cat_list.clear()

        query = self._search_edit.text() if hasattr(self, "_search_edit") else ""
        layout = str(self._layout_combo.currentData() or "all") if hasattr(self, "_layout_combo") else "all"
        matching = search_templates(
            query=query,
            category="all",
            layout="all" if layout == "favorites" else layout,
            favorites=self._favorite_ids,
            only_favorites=(layout == "favorites"),
        )
        per_cat: dict[str, int] = {}
        for item in matching:
            per_cat[item.category] = per_cat.get(item.category, 0) + 1

        all_item = QListWidgetItem(f"📚 全部模板 ({len(matching)})")
        all_item.setData(Qt.ItemDataRole.UserRole, "all")
        self._cat_list.addItem(all_item)

        fav_cnt = len(
            search_templates(query=query, category="all", layout=layout, favorites=self._favorite_ids, only_favorites=True)
        )
        fav_item = QListWidgetItem(f"⭐ 我的收藏 ({fav_cnt})")
        fav_item.setData(Qt.ItemDataRole.UserRole, "__favorites__")
        self._cat_list.addItem(fav_item)

        loc = get_locale()
        selected_row = 0
        for cat in self._categories:
            cid = cat["id"]
            cname = cat["name"] if loc == "zh-CN" else cat.get("i18n", {}).get(loc, cat["name"])
            it = QListWidgetItem(f"{cat['icon']} {cname} ({per_cat.get(cid, 0)})")
            it.setData(Qt.ItemDataRole.UserRole, cid)
            self._cat_list.addItem(it)

        for row in range(self._cat_list.count()):
            if self._cat_list.item(row).data(Qt.ItemDataRole.UserRole) == cur_cat:
                selected_row = row
                break
        self._cat_list.setCurrentRow(selected_row)
        self._cat_list.blockSignals(False)

    def _on_category_item_changed(self, current: QListWidgetItem | None, _prev: QListWidgetItem | None) -> None:
        if current is None:
            return
        self._selected_category = str(current.data(Qt.ItemDataRole.UserRole) or "all")
        self._apply_filters()

    def set_search_query(self, query: str) -> None:
        """Programmatic helper for instant search updates (used by tests & callers)."""
        self._search_edit.setText(query)
        self._search_timer.stop()
        self._apply_filters()

    def select_category(self, category_id: str) -> None:
        """Programmatic helper to switch category cleanly."""
        self._selected_category = category_id
        self._populate_categories()
        self._apply_filters()

    def _effective_config(self, tpl: WatermarkTemplate) -> WatermarkConfig:
        cfg = tpl.config.clone()
        custom = self._custom_text_edit.text().strip()
        if custom:
            cfg.text = custom
        return cfg

    def _resolve_backdrop(self, tpl: WatermarkTemplate, size: tuple[int, int]) -> tuple[Image.Image, tuple[int, int]]:
        mode = str(self._backdrop_combo.currentData() or "auto")
        if mode == "current" and self._current_image is not None:
            if size not in self._user_cover_cache:
                self._user_cover_cache[size] = _fit_cover_pil(self._current_image, size)
            ow, oh = self._current_image.size
            return self._user_cover_cache[size], (max(1, ow), max(1, oh))
        kind = tpl.preview_backdrop if mode in ("auto", "current") else mode
        return build_sample_backdrop_pil(kind, size=size), (900, 600)

    def _render_cache_key(self, tpl: WatermarkTemplate) -> str:
        mode = str(self._backdrop_combo.currentData() or "auto")
        custom = self._custom_text_edit.text().strip()
        return f"{mode}|{tpl.preview_backdrop}|{custom}"

    def _on_preview_style_changed(self) -> None:
        self._rebuild_visible_grid()
        self._refresh_inspector()

    def _apply_filters(self) -> None:
        query = self._search_edit.text()
        layout = str(self._layout_combo.currentData() or "all")
        self._populate_categories()

        self._filtered = search_templates(
            query=query,
            category=self._selected_category,
            layout=layout,
            favorites=self._favorite_ids,
            only_favorites=(self._selected_category == "__favorites__" or layout == "favorites"),
        )
        self._visible_limit = PAGE_BATCH
        self._count_lbl.setText(f"{len(self._filtered)} / {len(self._all_templates)}")

        if self._filtered and not any(t.id == self._selected_id for t in self._filtered):
            self._selected_id = self._filtered[0].id

        self._rebuild_visible_grid()
        self._refresh_inspector()

    def _load_more(self) -> None:
        self._visible_limit += PAGE_BATCH
        self._rebuild_visible_grid()

    def _clear_grid(self) -> None:
        self._generation += 1
        self._pool.clear()
        self._cards.clear()
        while self._grid_layout.count():
            item = self._grid_layout.takeAt(0)
            w = item.widget()
            if w is not None:
                w.deleteLater()

    def _rebuild_visible_grid(self) -> None:
        self._clear_grid()
        shown = self._filtered[: self._visible_limit]
        cols = 3
        gen = self._generation

        if not shown:
            empty_lbl = QLabel("未找到匹配该关键词的水印模板，请尝试更换或缩短关键词。")
            empty_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_lbl.setStyleSheet("color: #9CA3AF; padding: 36px; font-size: 14px;")
            self._grid_layout.addWidget(empty_lbl, 0, 0, 1, cols)
            self._btn_load_more.setVisible(False)
            return

        for idx, tpl in enumerate(shown):
            card = TemplatePreviewCard(tpl, is_fav=(tpl.id in self._favorite_ids), parent=self._grid_host)
            card.set_selected(tpl.id == self._selected_id)
            card.clicked.connect(self.select_template)
            card.apply_clicked.connect(self.apply_template_by_id)
            self._grid_layout.addWidget(card, idx // cols, idx % cols)
            self._cards[tpl.id] = card

            ckey = self._render_cache_key(tpl)
            cached = self._thumb_cache.get((tpl.id, ckey))
            if cached is not None:
                card.set_pixmap(cached)
            else:
                bg, ref_sz = self._resolve_backdrop(tpl, THUMB_SIZE)
                task = _TplThumbTask(
                    gen,
                    tpl.id,
                    ckey,
                    bg,
                    self._effective_config(tpl),
                    ref_sz,
                    self._thumb_signals,
                )
                self._pool.start(task)

        remaining = len(self._filtered) - len(shown)
        if remaining > 0:
            self._btn_load_more.setVisible(True)
            self._btn_load_more.setText(f"加载更多模板（还有 {remaining} 款）")
        else:
            self._btn_load_more.setVisible(False)

    def _on_thumb_ready(self, gen: int, tpl_id: str, cache_key: str, qimg: QImage) -> None:
        if qimg.isNull():
            return
        pm = QPixmap.fromImage(qimg)
        if len(self._thumb_cache) > 420:
            self._thumb_cache.clear()
        self._thumb_cache[(tpl_id, cache_key)] = pm
        if gen != self._generation:
            return
        card = self._cards.get(tpl_id)
        if card is not None:
            card.set_pixmap(pm)

    def select_template(self, tpl_id: str) -> None:
        if self._selected_id in self._cards:
            self._cards[self._selected_id].set_selected(False)
        self._selected_id = tpl_id
        if tpl_id in self._cards:
            self._cards[tpl_id].set_selected(True)
        self._refresh_inspector()

    def toggle_selected_favorite(self) -> None:
        if not self._selected_id:
            return
        if self._selected_id in self._favorite_ids:
            self._favorite_ids.discard(self._selected_id)
        else:
            self._favorite_ids.add(self._selected_id)
        self._save_favorites()
        self._populate_categories()
        self._refresh_inspector()
        if self._selected_category == "__favorites__" or self._layout_combo.currentData() == "favorites":
            self._apply_filters()

    def _refresh_inspector(self) -> None:
        tpl = get_template_by_id(self._selected_id) or (self._filtered[0] if self._filtered else None)
        if tpl is None:
            self._detail_img.clear()
            self._detail_title.setText("")
            self._detail_params.setText("")
            self._detail_tags.setText("")
            self._btn_apply.setEnabled(False)
            return

        self._selected_id = tpl.id
        self._btn_apply.setEnabled(True)
        cfg = self._effective_config(tpl)
        bg, ref_sz = self._resolve_backdrop(tpl, (DETAIL_MAX_W, DETAIL_MAX_H))
        rendered = apply_watermark(bg, cfg, reference_size=ref_sz)
        pm = QPixmap.fromImage(pil_rgba_to_qimage(rendered))
        self._detail_img.setPixmap(
            pm.scaled(QSize(DETAIL_MAX_W, DETAIL_MAX_H), Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation)
        )

        self._detail_cat_lbl.setText(tpl.category_name)
        self._detail_title.setText(tpl.name)
        layout_txt = "全图平铺" if cfg.layout_mode == LayoutMode.TILED else f"单点 ({cfg.anchor.value})"
        self._detail_params.setText(
            f"排布：{layout_txt}  |  字体：{cfg.font_name}  |  字号：{cfg.font_size}px\n"
            f"不透明度：{cfg.opacity}%  |  角度：{cfg.rotation}°  |  颜色：{cfg.text_color}"
        )
        self._detail_tags.setText("标签：" + " · ".join(f"#{tag}" for tag in tpl.tags[:8]))

        is_fav = tpl.id in self._favorite_ids
        self._btn_fav.setText("★ 已收藏" if is_fav else "☆ 收藏")

    def apply_selected(self) -> None:
        if self._selected_id:
            self.apply_template_by_id(self._selected_id)

    def apply_template_by_id(self, tpl_id: str) -> None:
        tpl = get_template_by_id(tpl_id)
        if tpl is None:
            return
        self.selected_template = tpl
        self.selected_config = self._effective_config(tpl)
        self.accept()

    def closeEvent(self, event) -> None:  # noqa: ANN001
        self._generation += 1
        self._pool.clear()
        self._pool.waitForDone(1500)
        super().closeEvent(event)

    def done(self, result: int) -> None:
        self._generation += 1
        self._pool.clear()
        self._pool.waitForDone(1500)
        super().done(result)
