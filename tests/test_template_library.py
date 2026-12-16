"""Unit and Desktop GUI tests for the 1,312-template library, search, and live preview rendering."""

from __future__ import annotations

import os
from pathlib import Path
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PIL import Image, ImageChops
import pytest
from PySide6.QtCore import QCoreApplication
from PySide6.QtWidgets import QApplication

from batch_watermark.creative_library import CreativeLibraryStore
from batch_watermark.engine import apply_watermark
from batch_watermark.presets import PresetStore
from batch_watermark.template_library import (
    build_sample_backdrop_pil,
    get_all_templates,
    get_template_by_id,
    get_template_categories,
    search_templates,
)
from batch_watermark.ui.main_window import MainWindow
from batch_watermark.ui.template_library_dialog import TemplateLibraryDialog
from batch_watermark.ui.theme import STUDIO_DARK_QSS


@pytest.fixture(scope="module")
def qapp() -> QApplication:
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    app.setStyle("Fusion")
    app.setStyleSheet(STUDIO_DARK_QSS)
    return app


def test_template_catalog_scale_uniqueness_and_compliance() -> None:
    cats = get_template_categories()
    all_tpl = get_all_templates()

    assert len(cats) == 12
    assert len(all_tpl) == 1312
    assert sum(c["count"] for c in cats) == len(all_tpl)

    ids = [t.id for t in all_tpl]
    assert len(set(ids)) == len(all_tpl), "Template IDs must be globally unique"

    # Strict zero e-commerce & zero forbidden terms across every single template
    forbidden = (
        "电商",
        "淘宝",
        "京东",
        "拼多多",
        "抖店",
        "e-commerce",
        chr(0x53F0) + chr(0x6E7E),
        chr(0x53F0) + chr(0x7063),
        chr(0x81FA) + chr(0x7063),
        "zh-" + "t" + "w",
    )
    for tpl in all_tpl:
        joined = f"{tpl.name} {tpl.config.text} {tpl.category_name} {' '.join(tpl.tags)}".lower()
        for bad in forbidden:
            assert bad not in joined, f"Forbidden term {bad!r} found in {tpl.id}"


def test_template_search_performance_and_filtering() -> None:
    t0 = time.perf_counter()
    hits_red_contract = search_templates("红 合同")
    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    assert elapsed_ms < 50.0, f"Search took too long: {elapsed_ms:.1f} ms"
    assert len(hits_red_contract) >= 4
    assert all("红" in t.search_text and "合同" in t.search_text for t in hits_red_contract)

    assert len(search_templates("pdf")) >= 16
    assert len(search_templates("摄影 右下")) >= 8
    assert len(search_templates("赛博")) >= 12
    assert len(search_templates("印章")) >= 24

    cat_only = search_templates(category="stamp_seal", layout="single")
    assert len(cat_only) >= 48
    assert all(t.category == "stamp_seal" for t in cat_only)


def test_each_category_renders_distinct_visible_watermark() -> None:
    cats = get_template_categories()
    for cat in cats:
        sample_tpl = next(t for t in get_all_templates() if t.category == cat["id"])
        bg = build_sample_backdrop_pil(sample_tpl.preview_backdrop, size=(360, 240))
        out = apply_watermark(bg, sample_tpl.config, reference_size=(900, 600))
        diff = ImageChops.difference(bg.convert("RGB"), out.convert("RGB"))
        raw = diff.tobytes()
        changed = sum(1 for i in range(0, len(raw), 3) if raw[i] > 6 or raw[i + 1] > 6 or raw[i + 2] > 6)
        assert changed > 40, f"Category {cat['id']} template {sample_tpl.id} produced blank overlay"


def test_desktop_template_dialog_search_favorite_and_apply_to_mainwindow(
    qapp: QApplication,
    tmp_path: Path,
) -> None:
    del qapp
    settings_file = tmp_path / "settings.json"
    fav_file = tmp_path / "favorites.json"

    win = MainWindow(
        preset_store=PresetStore(storage_path=tmp_path / "presets.json"),
        creative_library_store=CreativeLibraryStore(storage_path=tmp_path / "creative.json"),
        settings_path=settings_file,
    )
    try:
        user_img = Image.new("RGBA", (320, 200), (24, 52, 92, 255))
        dlg = TemplateLibraryDialog(current_preview_image=user_img, favorites_path=fav_file, parent=win)
        try:
            assert len(dlg._filtered) == 1312
            dlg.set_search_query("红 合同")
            QCoreApplication.processEvents()
            assert 4 <= len(dlg._filtered) < 200

            chosen = dlg._filtered[0]
            dlg.select_template(chosen.id)
            dlg.toggle_selected_favorite()
            assert chosen.id in dlg._favorite_ids
            assert fav_file.is_file()

            dlg._custom_text_edit.setText("© 测试合同专用")
            dlg.apply_selected()
            assert dlg.selected_config is not None
            assert dlg.selected_config.text == "© 测试合同专用"

            win.control_panel.apply_config_to_ui(dlg.selected_config, emit=True)
            QCoreApplication.processEvents()
            assert win.control_panel.get_watermark_config().text == "© 测试合同专用"
            assert win.control_panel.get_watermark_config().text_color == chosen.config.text_color
        finally:
            dlg.close()
    finally:
        win.close()
