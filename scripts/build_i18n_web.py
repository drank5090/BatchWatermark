"""Generate Web i18n data bundle, static localized SEO pages (/en/, /ja/, /zh-hant/),
multi-language hreflang sitemap.xml, and multilingual GEO llms.txt.

Strictly uses BCP-47 standard codes: zh-CN, en, ja, zh-Hant.
"""

from __future__ import annotations

from datetime import date
import html
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from batch_watermark import __version__
from batch_watermark.i18n import translate_text
from batch_watermark.i18n_data import REGEX_TRANSLATIONS, SUPPORTED_LOCALES, TRANSLATIONS
from batch_watermark.template_library import TEMPLATE_RECIPES

WEB_DIR = ROOT / "web"
PRIMARY_ORIGIN = "https://watermark.zak-cloud.top"
MIRROR_ORIGIN = "https://drank5090.github.io/BatchWatermark"
REPO_URL = "https://github.com/drank5090/BatchWatermark"

LOCALE_URLS = {
    "zh-CN": f"{PRIMARY_ORIGIN}/",
    "en": f"{PRIMARY_ORIGIN}/en/",
    "ja": f"{PRIMARY_ORIGIN}/ja/",
    "zh-Hant": f"{PRIMARY_ORIGIN}/zh-hant/",
}

OG_LOCALES = {
    "zh-CN": "zh_CN",
    "en": "en_US",
    "ja": "ja_JP",
    "zh-Hant": "zh_Hant",
}

# Full handcrafted SEO metadata + localized crawlable #guide content per locale
SEO_PACKS: dict[str, dict] = {
    "zh-CN": {
        "title": "BatchWatermark v3.0 在线批量加水印工具 · 阿里云国内专线 · 图片/PDF/Word/PPT/Excel/SVG/GIF/HEIC/视频（零上传）",
        "description": "BatchWatermark v3.0（watermark.zak-cloud.top，阿里云国内专线直连高速稳定）是免费开源、100% 浏览器本地运行的双模式全格式批量加水印工具：支持 JPG/PNG/GIF 动图/WebP/SVG 矢量/HEIC/AVIF 等全主流图片、PDF 多页保留可选中文字、Word/PPT/Excel 原生文档、TXT/Markdown/HTML 及视频；内置新手引导、场景预设、兼容自动检测横幅与创作避脸排版。",
        "keywords": "批量加水印,在线加水印,PDF加水印,Word加水印,PPT加水印,Excel加水印,SVG加水印,GIF加水印,HEIC加水印,图片加水印,视频加水印,艺术水印,画师防盗水印,阿里云国内专线,免费加水印工具,本地加水印,不上传文件加水印,BatchWatermark",
        "og_title": "BatchWatermark v3.0 · 阿里云国内专线 · 图片/PDF/Office 文档/视频全格式批量加水印（零上传）",
        "og_desc": "阿里云国内专线直连、100% 本地零上传：支持全主流图片（JPG/PNG/GIF 动图/WebP/SVG/HEIC/AVIF）、PDF、Word/PPT/Excel、TXT/MD/HTML 与视频，工作/创作双模式一体。",
        "og_alt": "BatchWatermark v3.0 全格式图片/PDF/文档/视频批量加水印与创作模式界面",
        "app_name": "BatchWatermark v3.0 在线全格式批量加水印工具",
        "alt_names": ["BatchWatermark Web", "PDF/文档/图片在线加水印工具", "艺术水印创作工具"],
        "price_currency": "CNY",
        "breadcrumb_home": "BatchWatermark 首页",
        "howto_name": "如何使用 BatchWatermark v3.0 在线批量给图片、PDF、文档和视频加水印",
        "howto_desc": "阿里云国内专线直连、无需安装软件、不上传文件，4 步在浏览器本地完成图片（JPG/PNG/GIF/WebP/SVG/HEIC）、PDF、Word/PPT/Excel、TXT/HTML 及视频加水印。",
        "howto_tool": "现代浏览器（Chrome / Edge / Safari / Firefox，内置自动兼容检测）",
        "howto_steps": [
            ("选择模式或直接套用快捷场景模板", "首次访问自带 4 步交互式新手引导与示例图试玩；在「工作模式」可一键套用「全图防盗平铺 / 证件合同防盗 / 摄影版权角标 / 正中心样图 / 底部版权栏」，或切换到「创作模式」进行避脸艺术排版。"),
            ("导入图片、PDF、Office 文档或视频", "支持 JPG/PNG/GIF 动图/WebP/SVG/HEIC/AVIF 图片、PDF、Word(.docx)/PPT(.pptx)/Excel(.xlsx)、TXT/MD/HTML 与 MP4/WebM/MOV 视频批量导入；创作模式也可直接拖入 SVG/HEIC/PNG 贴纸构建水印库。"),
            ("实时预览、PDF/文档翻页与精细调整", "工作模式同步刷新全部预览图，点击放大即可逐页翻看 PDF 与文档多页水印效果；创作模式可一键「智能排版 / 换一版」，并自由拖拽、缩放、旋转单个水印。"),
            ("一键本地高清导出（原生保留与零上传）", "PDF 保留可选中文字与链接，SVG 保留矢量图形，GIF 保留动图多帧，DOCX/PPTX/XLSX 保持原生可编辑；支持单文件直下、UTF-8 ZIP 打包或 Chrome/Edge 直写本地文件夹，全程零上传。"),
        ],
        "features_ld": [
            "主站 watermark.zak-cloud.top 部署于阿里云国内专线，国内三网直连稳定高速加载，同步提供 GitHub Pages 全球备用镜像",
            "v3.0 全格式本地加水印：全主流图片（JPG/PNG/GIF 动图/WebP/SVG 矢量/HEIC/AVIF）、PDF 多页矢量合并、Word/PPT/Excel 原生 OOXML、TXT/MD/HTML 与 MP4/WebM/MOV 视频",
            "100% 浏览器本地内存运算，图片、PDF、办公文档与视频零上传服务器，护航原创私稿、摄影样图与合同证件",
            "内置首次 4 步交互式新手引导、一键载入示例图试玩与常用快捷场景预设模板",
            "页面顶部内置浏览器兼容自动检测横幅与自助排障面板，受限环境即时提醒并提供 Windows 离线 EXE 兜底",
            "双模式独立标签切换：工作模式（全格式批处理与横竖隔离）与创作模式（图文水印库、48×48 显著度避脸智能排版、自由拖拽）",
            "自定义预设与创作水印库本机持久化，支持 UTF-8 JSON 导入导出并与 Windows 桌面 EXE 100% 互通",
        ],
        "faqs": [
            ("国内访问 watermark.zak-cloud.top 稳定吗？会不会加载慢或打不开？", "非常稳定。官方主站 watermark.zak-cloud.top 部署于阿里云国内专线，所有 PDF/GIF/HEIC 解析核心均已全静态自托管本地化，无境外 CDN 阻塞；海外或备用线路同时提供 GitHub Pages 镜像。"),
            ("PDF 和 Word/PPT/Excel 文档加水印后文字还能选中或编辑吗？", "可以。PDF 采用 pdf-lib 多页无损叠层合并并保留原生文字层、书签与链接；Word(.docx)、PPT(.pptx)、Excel(.xlsx) 直接在浏览器本地拆包注入原生 OOXML 页眉/图片水印，保持文件可编辑、公式与排版完整。"),
            ("SVG、GIF 动图和苹果 HEIC 照片怎么处理？", "GIF 动图会保留全部动画帧与帧延迟时间；SVG 在「保持原格式」时直接保留原始矢量节点并叠加水印图层；iPhone 拍摄的 HEIC/HEIF 自动兼容解码并支持高质量导出。"),
            ("Safari、手机端或微信打开出现兼容问题怎么办？", "页面顶部内置浏览器兼容自动检测横幅：一旦检测到微信/App 内置浏览器拦截下载或部分浏览器缺少视频录制/DecompressionStream 能力，顶部会立即弹出提醒横幅并可点开「兼容详情与排障」逐项自检或下载 Windows 独立 EXE。"),
            ("新手不会调水印参数，有首次引导和快捷预设模板吗？", "有。首次访问自动弹出 4 步交互式新手引导并支持一键载入示例图试玩；内置「全图防盗平铺、证件/合同防盗、摄影版权角标、正中心样图、底部版权栏、原创圈避脸」一键场景预设模板，且支持保存个人预设与导出 JSON 跨端复用。"),
            ("BatchWatermark 在线加水印免费吗？文件会上传服务器吗？", "完全免费并基于 MIT 协议开源，无需登录、无数量限制，所有图片、PDF、文档与视频均 100% 在本地浏览器内存中处理，绝不上传任何服务器。"),
        ],
    },
    "en": {
        "title": "BatchWatermark v3.0 — Free Online Batch Watermark Tool for Images, PDF, Office Docs, SVG, GIF, HEIC & Video",
        "description": "Free, open-source, 100% client-side batch watermark tool supporting all mainstream images (JPG, PNG, animated GIF, WebP, vector SVG, HEIC, AVIF), multi-page text-preserving PDFs, native Word/PPT/Excel (.docx/.pptx/.xlsx), TXT/Markdown/HTML, and videos — zero server uploads.",
        "keywords": "batch watermark online,PDF watermark no upload,DOCX PPTX XLSX watermark,SVG GIF HEIC watermark,watermark photos online,watermark video online,client-side watermark,art watermark generator,BatchWatermark",
        "og_title": "BatchWatermark v3.0 — Free Local Watermarking for Images, PDF, Office Docs & Video",
        "og_desc": "100% browser-local processing with zero uploads: JPG/PNG/GIF/WebP/SVG/HEIC images, selectable-text PDFs, native DOCX/PPTX/XLSX, TXT/MD/HTML, and videos across Work Mode & Creative Mode.",
        "og_alt": "BatchWatermark v3.0 multi-format batch watermark tool for images, PDF, Office documents and video",
        "app_name": "BatchWatermark v3.0 Online Multi-Format Watermark Studio",
        "alt_names": ["BatchWatermark Web", "Online PDF & Image Watermark Tool", "Creative Art Watermark Studio"],
        "price_currency": "USD",
        "breadcrumb_home": "BatchWatermark Home",
        "howto_name": "How to Batch Watermark Images, PDFs, Office Docs & Videos Locally with BatchWatermark",
        "howto_desc": "No installation and zero server uploads — watermark JPG/PNG/GIF/WebP/SVG/HEIC, PDF, DOCX/PPTX/XLSX, TXT/MD/HTML, and videos in 4 steps.",
        "howto_tool": "Modern Web Browser (Chrome, Edge, Safari, Firefox)",
        "howto_steps": [
            ("Choose Work Mode or Creative Mode", "Use the top tabs to switch between Work Mode (fast batch watermarking for images, PDF, Office docs & video, tiling, 3x3 anchors, orientation split) and Creative Mode (sticker + text library, smart subject-avoiding auto layout, free drag)."),
            ("Import Images, PDF, Office Docs, or Videos", "Drop JPG/PNG/animated GIF/WebP/SVG/HEIC/AVIF images, PDFs, DOCX/PPTX/XLSX files, TXT/MD/HTML documents, or MP4/WebM/MOV videos. Creative Mode also accepts SVG/HEIC/PNG stickers directly into your Watermark Library."),
            ("Live Preview, Multi-Page PDF Flip & Fine-Tune", "Refresh every card in real time; open the high-res Lightbox to flip through multi-page PDFs and Office sheets page by page, or tweak individual layers in Creative Mode."),
            ("Export Locally While Preserving Native Fidelity", "PDF keeps selectable text and links, SVG preserves vectors, GIF preserves multi-frame animation, and DOCX/PPTX/XLSX stay editable — 100% locally in browser memory."),
        ],
        "features_ld": [
            "Primary domain watermark.zak-cloud.top hosted on Alibaba Cloud China Mainland dedicated line for stable low-latency access, paired with a global GitHub Pages mirror",
            "v3.0 Universal Format Support: all mainstream images (JPG, PNG, animated GIF, WebP, vector SVG, HEIC, AVIF), multi-page text-preserving PDFs, native Word/PPT/Excel (.docx/.pptx/.xlsx), TXT/Markdown/HTML & MP4/WebM/MOV video",
            "100% browser-local execution with self-hosted WASM/JS engines — zero files uploaded to any server",
            "Built-in 4-step interactive onboarding tour, demo sample photo loader, and one-click scenario preset templates",
            "Automatic browser compatibility detection banner & diagnostics with standalone Windows EXE fallback",
            "Independent Dual Modes via top tabs: Work Mode (universal batch & orientation split) and Creative Mode (sticker/text library, 48×48 saliency face-safe layout, free drag)",
            "Local persistent presets & watermark library packs with 100% JSON compatibility with Windows Desktop EXE",
        ],
        "faqs": [
            ("Can PDF text still be selected and Office files edited after watermarking?", "Yes. PDFs are stamped via vector/overlay page merging so selectable text, bookmarks, and links remain intact. Word (.docx), PowerPoint (.pptx), and Excel (.xlsx) are modified natively in XML so text, slides, and spreadsheets remain fully editable."),
            ("How are animated GIFs, vector SVGs, and HEIC photos handled?", "Animated GIFs preserve multi-frame timing, SVGs retain crisp vector geometry with an overlaid watermark layer when Keep Original is chosen, and Apple HEIC/HEIF photos decode natively or via the bundled local heic2any decoder."),
            ("Is watermark.zak-cloud.top fast and stable to access?", "Yes. The primary domain watermark.zak-cloud.top runs on an Alibaba Cloud China Mainland dedicated line with all vendor engines self-hosted locally (zero external CDN dependencies), paired with a global GitHub Pages mirror."),
            ("What happens if my browser has limited compatibility?", "BatchWatermark automatically detects browser capabilities (Canvas 2D, DecompressionStream, MediaRecorder, ZIP export, IndexedDB), alerts via a top banner when restricted, and links to self-troubleshooting plus the offline Windows EXE."),
            ("Are my confidential PDFs, contracts, or artwork uploaded anywhere?", "Never. Every decoder, PDF merger, OOXML packer, MediaRecorder encoder, and ZIP builder runs exclusively in local browser RAM."),
            ("What is the difference between Work Mode and Creative Mode?", "Work Mode bulk-watermarks images, PDFs, Office documents, and videos with tiled or 3x3 anchored layouts and orientation subfolders. Creative Mode lets artists and photographers combine sticker & text libraries with subject-avoiding varied-size layouts and free canvas dragging."),
        ],
        "guide": {
            "eyebrow": "⚡ Aliyun CN Dedicated Line · Free · v3.0 Multi-Format · 100% Local & Private",
            "hero_title": "BatchWatermark v3.0: Free Local Batch Watermark Studio for Images, PDF, Office Docs & Video",
            "hero_lead": "<strong>BatchWatermark v3.0</strong> (primary domain <a href=\"https://watermark.zak-cloud.top/en/\">watermark.zak-cloud.top</a> runs on an <strong>Alibaba Cloud China Mainland dedicated line</strong>, paired with a global GitHub Pages mirror) executes 100% inside your browser with <strong>zero server uploads</strong>. Now supports <strong>all mainstream images (JPG, PNG, animated GIF, WebP, SVG, HEIC, AVIF)</strong>, <strong>text-preserving multi-page PDF</strong>, <strong>native Word/PPT/Excel</strong>, <strong>TXT/Markdown/HTML</strong>, and <strong>MP4/WebM/MOV video</strong>.",
            "hero_cta": "↑ Start Watermarking Now",
            "tldr_title": "Key Specs at a Glance (TL;DR)",
            "facts": [
                ("All-Format Engine (v3.0)", "Images (<code>JPG/PNG/GIF/WebP/SVG/HEIC/AVIF</code>) · <code>PDF</code> (text preserved) · <code>DOCX/PPTX/XLSX</code> · <code>TXT/MD/HTML</code> · Video"),
                ("Network & Stability", "Primary <code>watermark.zak-cloud.top</code> on <strong>Alibaba Cloud CN Dedicated Line</strong> + self-hosted offline vendor engines"),
                ("Privacy & Security", "<strong>0 server uploads</strong> · 100% local HTML5 Canvas 2D + pdf-lib/pdf.js + OOXML + MediaRecorder"),
                ("Onboarding & Presets", "<strong>4-step interactive tour</strong>, demo sample loader &amp; one-click scenario watermark templates"),
                ("Compatibility Guard", "<strong>Automatic browser compatibility banner</strong> &amp; diagnostics + offline Windows EXE fallback"),
                ("Cost & License", "<strong>100% Free</strong> · No file limits · No sign-up · MIT Open Source · JSON compatible with EXE"),
            ],
            "feat_title": "Core Features",
            "features": [
                ("All Mainstream Image Formats (GIF, SVG, HEIC, WebP, AVIF)", "Handles JPG, PNG, WebP, BMP, TIFF, ICO, AVIF, preserves multi-frame animated GIFs, retains vector SVG layers on Keep Original, and decodes Apple HEIC/HEIF 100% locally."),
                ("PDF, Word, PowerPoint, Excel & Text/HTML Documents", "Multi-page PDF Lightbox flipper & selectable-text export; native XML watermarking inside <code>.docx/.pptx/.xlsx</code>; paginated A4 PDF export from <code>.txt/.md/.csv</code>; print-ready <code>.html</code> overlays."),
                ("✨ Creative Mode (Art Library + Smart Auto-Layout + Free Drag)", "Upload JPG, PNG, SVG, HEIC, GIF stickers and multi-line text into your Watermark Library. Auto-generate varied-size artistic compositions that protect faces/subjects, then drag, resize, rotate, or lock layers."),
                ("Bulk Video Watermarking & Multi-Preview", "Import folders via picker or drag-and-drop. Real-time multi-card preview, EXIF orientation auto-fix, and audio-preserving video export."),
                ("Anti-Theft Tiling & 3×3 Anchor Grid", "Brick-staggered diagonal tiling resists cropping; single-anchor mode provides a 3×3 grid with percentage margins and fine X/Y offsets."),
                ("Orientation Split & Portable JSON Packs", "Separate landscape and portrait sets automatically, export into organized subfolders, and share JSON presets/libraries seamlessly with the Desktop EXE."),
            ],
            "cmp_title": "Web Edition vs. Desktop EXE vs. Cloud Watermark Sites",
            "cmp_headers": ["Dimension", "BatchWatermark Web v3.0", "BatchWatermark Desktop EXE", "Typical Cloud Sites"],
            "cmp_rows": [
                ("Supported Formats", "<strong>Images (JPG/SVG/GIF/HEIC) + PDF + Office + Video</strong>", "<strong>All Formats + Bundled FFmpeg / pypdfium2 / pillow-heif</strong>", "Usually photos-only or separate paid tools"),
                ("Privacy & Uploads", "<strong>0 uploads</strong> · local browser RAM", "<strong>0 uploads</strong> · fully offline", "Requires uploading to remote servers"),
                ("PDF / Office Fidelity", "<strong>Selectable text + native editable OOXML</strong>", "<strong>Selectable text + native editable OOXML</strong>", "Flattens PDFs to images or restricts pages"),
                ("Batch Limits & Cost", "<strong>Free & unlimited</strong>, no login", "<strong>Free & unlimited</strong>, MIT license", "Watermarks, daily caps, or paywalls"),
            ],
            "howto_title": "4 Simple Steps to Watermark Locally",
            "use_title": "Popular Use Cases",
            "uses": [
                ("Confidential PDF Contracts & Office Documents", "Add diagonal 'Confidential / Internal Review Only' watermarks across multi-page PDFs, Word specs, PowerPoint decks, and Excel sheets without uploading sensitive business files."),
                ("Illustrators, Vectors & Photography Proofing", "Use Creative Mode for face-safe varied-size art watermarks, or batch-stamp RAW-converted HEIC photos, animated GIF previews, and vector SVG icons in Work Mode."),
                ("ID Scans & Multi-Format Creative Delivery", "Watermark ID scans, Markdown notes converted to stamped A4 PDFs, and MP4/WebM clips together in one unified local queue."),
            ],
            "faq_title": "Frequently Asked Questions (FAQ)",
            "footer_note": "MIT Open Source · 100% Local Processing · Multi-Language Support (简体中文 / English / 日本語 / 繁體中文)",
        },
    },
    "ja": {
        "title": "BatchWatermark v3.0 — 無料オンライン画像・PDF・Office文書・SVG・GIF・HEIC・動画 一括透かし＆アート作成ツール",
        "description": "インストール不要・サーバー送信ゼロの完全ローカル v3.0 全形式一括透かしツール。主要画像（JPG/PNG/アニメGIF/WebP/SVG/HEIC/AVIF）、テキスト保持PDF、Word/PPT/Excel（.docx/.pptx/.xlsx）、TXT/Markdown/HTML、動画に対応し、ワークモードとクリエイティブモードを切り替えて使えます。",
        "keywords": "透かし 一括,PDF 透かし 無料,Word Excel PPT 透かし,SVG GIF HEIC 透かし,ウォーターマーク 無料,画像 透かし オンライン,動画 透かし,イラスト 盗用防止 透かし,ローカル 透かし ツール,BatchWatermark",
        "og_title": "BatchWatermark v3.0 — 完全ローカル画像・PDF・Office文書・動画一括透かしスタジオ",
        "og_desc": "ブラウザ内完結・アップロード一切なし。JPG/PNG/GIF/SVG/HEIC画像、テキスト保持PDF、Word/PPT/Excel、TXT/HTML、動画を一括透かし処理。",
        "og_alt": "BatchWatermark v3.0 全形式対応オンライン一括透かしおよびクリエイティブモード画面",
        "app_name": "BatchWatermark v3.0 オンライン一括透かし＆クリエイティブスタジオ",
        "alt_names": ["BatchWatermark Web", "無料PDF・Office・画像一括透かしツール", "イラスト盗用防止アート透かし"],
        "price_currency": "JPY",
        "breadcrumb_home": "BatchWatermark ホーム",
        "howto_name": "BatchWatermark v3.0 で画像・PDF・Office文書・動画にローカル一括透かしを入れる手順",
        "howto_desc": "インストール不要・サーバー送信ゼロ。わずか4ステップで全主要画像、PDF、Word/PPT/Excel、TXT/HTML、動画に透かしを適用できます。",
        "howto_tool": "モダンブラウザ（Chrome / Edge / Safari / Firefox）",
        "howto_steps": [
            ("ワークモードまたはクリエイティブモードを選択", "上部タブで「ワークモード」（画像・PDF・Office・動画の一括タイル／9点配置・縦横分離）と「クリエイティブモード」（透過スタンプ＆文字ライブラリ・人物回避自動配置・自由ドラッグ）を切り替えます。"),
            ("画像・PDF・Office文書・動画または透かし素材を読み込む", "JPG/PNG/アニメGIF/WebP/SVG/HEIC、PDF、DOCX/PPTX/XLSX、TXT/MD/HTML、MP4/WebM/MOV を複数選択またはドロップ。クリエイティブモードでは SVG や HEIC スタンプもライブラリに追加可能です。"),
            ("リアルタイムプレビュー・PDF/文書ページ切替と微調整", "すべてのカードを同時更新し、拡大ライトボックスで複数ページの PDF やスライドをページ送り確認できます。クリエイティブモードでは個別ドラッグ・拡縮・回転も可能です。"),
            ("元の品質・編集性を保ったままローカル書き出し", "PDF は文字選択可能、SVG はベクター維持、GIF はアニメーション維持、DOCX/PPTX/XLSX は編集可能なままブラウザメモリ内で書き出します。"),
        ],
        "features_ld": [
            "公式サイト watermark.zak-cloud.top は Alibaba Cloud 中国国内専用回線で安定・高速配信（GitHub Pages グローバルミラーも併用）",
            "v3.0 全形式対応：JPG/PNG/アニメGIF/WebP/ベクターSVG/HEIC/AVIF 画像、テキスト選択可能PDF、Word/PPT/Excel 原生 OOXML、TXT/MD/HTML、MP4/WebM/MOV 動画",
            "100% ブラウザ内ローカル処理・外部ライブラリも自社ホスティングしサーバー送信ゼロ",
            "初回4ステップ操作ガイド・サンプル体験・ワンクリックシーン別テンプレートを搭載",
            "ブラウザ互換性の自動診断バナーと対処ガイドを内蔵し、Windows 独立 EXE への導線を提供",
            "独立した2モード：ワークモード（全形式一括処理）とクリエイティブモード（人物回避アート透かし＆自由ドラッグ）",
            "ローカル保存プリセット＆透かし素材パック（Windows デスクトップ版 EXE と JSON 完全互換）",
        ],
        "faqs": [
            ("PDF や Word / PowerPoint / Excel に透かしを入れた後も文字選択や編集はできますか？", "はい。PDF はテキスト層・リンク・回転を保持したまま全ページへ透かしを重ね、Word(.docx)・PowerPoint(.pptx)・Excel(.xlsx) は XML 構造へ直接透かしを埋め込むため、書式や数式を保ったまま編集できます。"),
            ("GIF アニメーション・SVG ベクター・HEIC 画像はどう処理されますか？", "GIF は全フレームと再生遅延を保ってアニメーション出力、SVG は「元の形式を維持」時にベクター要素を保ったまま透かしレイヤーを重ね、HEIC/HEIF も内蔵デコーダーで高画質変換・透かし適用します。"),
            ("watermark.zak-cloud.top の接続速度や安定性は？", "公式サイト watermark.zak-cloud.top は Alibaba Cloud 中国国内専用回線でホストされ、すべての PDF・GIF・HEIC 用スクリプトも同一ドメインから配信されるため高速かつ安定しています。海外向けには GitHub Pages ミラーも利用できます。"),
            ("Safari やスマホ・アプリ内ブラウザで非対応機能がある場合は？", "画面上部の自動互換性チェックバナーが Canvas 2D・DecompressionStream・MediaRecorder・ZIP 保存を自動診断し、制限時には対処法と Windows EXE 版の案内を表示します。"),
            ("契約書 PDF や社内文書・未公開イラストがサーバーに送信されませんか？", "一切送信されません。すべてのデコード、PDF 合成、OOXML 梱包、動画録画、ZIP 生成はブラウザ内のローカルメモリだけで完結します。"),
            ("ワークモードとクリエイティブモードの違いは何ですか？", "ワークモードは大量の画像・PDF・Office 文書・動画に斜めタイルや9点アンカー透かしを一括適用する用途向けです。クリエイティブモードはイラスト・写真向けに人物を避けて大小様々なスタンプ＆文字を美しく配置し自由ドラッグで仕上げられます。"),
        ],
        "guide": {
            "eyebrow": "⚡ Aliyun 中国専用回線 · 無料 · v3.0 全形式対応 · 完全ローカル処理",
            "hero_title": "BatchWatermark v3.0：画像・PDF・Office文書・動画 一括透かし＆アートスタジオ",
            "hero_lead": "<strong>BatchWatermark v3.0</strong>（公式サイト <a href=\"https://watermark.zak-cloud.top/ja/\">watermark.zak-cloud.top</a> は <strong>Alibaba Cloud 中国国内専用回線</strong>で安定高速配信、GitHub Pages ミラーも併用）はブラウザ内完結・<strong>サーバー送信ゼロ</strong>の無料一括透かしツールです。<strong>全主要画像（JPG/PNG/アニメGIF/WebP/SVG/HEIC）</strong>・<strong>PDF</strong>・<strong>Word/PPT/Excel</strong>・<strong>TXT/Markdown/HTML</strong>・<strong>動画</strong>すべてに1つで対応します。",
            "hero_cta": "↑ ツールに戻って透かしを作成",
            "tldr_title": "主な仕様（TL;DR）",
            "facts": [
                ("v3.0 全形式対応", "画像 (<code>JPG/PNG/GIF/WebP/SVG/HEIC/AVIF</code>) · <code>PDF</code> (文字選択維持) · <code>DOCX/PPTX/XLSX</code> · <code>TXT/MD/HTML</code> · 動画"),
                ("配信回線と安定性", "公式 <code>watermark.zak-cloud.top</code> は <strong>Alibaba Cloud 中国国内専用回線</strong> ＋ 自己ホスト高速配信"),
                ("プライバシー保護", "<strong>アップロード 0 回</strong> · 100% ブラウザ内 Canvas + pdf-lib / pdf.js + OOXML 処理"),
                ("初回ガイド＆テンプレート", "<strong>4ステップガイド</strong>・サンプル体験・防盗/契約書類/写真向けワンクリックテンプレート"),
                ("互換性チェック＆対処法", "<strong>非対応時の自動バナー通知</strong>＆内蔵診断パネル・オフライン Windows EXE 対応"),
                ("料金・ライセンス", "<strong>完全無料</strong> · 枚数制限なし · ログイン不要 · MIT オープンソース · EXE と JSON 互換"),
            ],
            "feat_title": "主要機能",
            "features": [
                ("全主要画像形式対応（アニメ GIF・ベクター SVG・HEIC）", "JPG / PNG / WebP / BMP / TIFF / ICO / AVIF に加え、GIF 動画像の全フレーム保持、SVG のベクター保持、Apple HEIC/HEIF のローカル変換に標準対応します。"),
                ("PDF・Word・PPT・Excel・テキスト/HTML 対応", "PDF は複数ページプレビュー＆テキスト層保持出力、<code>.docx/.pptx/.xlsx</code> は OOXML 埋め込みで編集性維持、<code>.txt/.md/.csv</code> は A4 PDF 化、<code>.html</code> は印刷対応固定オーバーレイ出力。"),
                ("✨ クリエイティブモード（素材ライブラリ + 顔回避配置 + 自由ドラッグ）", "JPG・PNG・SVG・HEIC スタンプと複数行テキストを登録し、人物や主役を回避して大小メリハリあるアート透かしを自動配置。個別ドラッグや一括適用も自在です。"),
                ("盗用防止タイル＆9点アンカー配置", "レンガ状に互い違い配置する斜め全面タイルで切り抜きを防止。単点配置では 3×3 アンカーと余白・オフセット微調整に対応。"),
                ("複数同時プレビュー（ライトボックスページ送り対応）", "パラメータ変更が全カードに即時反映。拡大ライトボックスでは PDF やスライドのページ切り替えプレビューも可能です。"),
                ("縦横分離＆JSON プリセット共有", "横長・縦長を分けて設定・書き出し可能。プリセットと透かし素材庫は JSON でデスクトップ EXE 版と双方向互換です。"),
            ],
            "cmp_title": "Web 版 vs デスクトップ EXE 版 vs 一般的なクラウド型サイト",
            "cmp_headers": ["比較項目", "BatchWatermark Web v3.0", "BatchWatermark デスクトップ EXE", "一般的なオンライン透かしサイト"],
            "cmp_rows": [
                ("対応フォーマット", "<strong>主要画像(SVG/GIF/HEIC)＋PDF＋Office＋動画</strong>", "<strong>全形式＋FFmpeg / pypdfium2 / pillow-heif 内蔵</strong>", "画像のみ、または形式ごとに別ツール"),
                ("データ送信・安全性", "<strong>送信ゼロ</strong> · ローカルメモリ完結", "<strong>送信ゼロ</strong> · 完全オフライン", "外部サーバーへのアップロード必須"),
                ("PDF・Office 品質", "<strong>文字選択可＋OOXML 原生編集維持</strong>", "<strong>文字選択可＋OOXML 原生編集維持</strong>", "全ページ画像化やレイアウト崩れ"),
                ("利用制限・料金", "<strong>完全無料・無制限</strong>・登録不要", "<strong>完全無料・無制限</strong>・MIT公開", "枚数上限・強制ロゴ・課金あり"),
            ],
            "howto_title": "4ステップで完了する使い方",
            "use_title": "おすすめの活用シーン",
            "uses": [
                ("契約書 PDF・企画書 PPTX・見積書 Excel の保護", "機密文書や社外提出資料をサーバーへ一切送らず、ページごとに「社外秘」「複製禁止」透かしをテキストや編集性を保ったまま一括付与します。"),
                ("イラスト・同人・コミッション作品の盗用防止", "クリエイティブモードで雪の結晶・スタンプ・落款を人物の顔を避けて美しく配置し、AI学習や無断転載から守ります。"),
                ("写真納品・HEIC/SVG/GIF・ショート動画の一括準備", "ワークモードで HEIC 写真、アニメ GIF、ベクター SVG、MP4 動画を同じキューでまとめて処理・納品できます。"),
            ],
            "faq_title": "よくある質問（FAQ）",
            "footer_note": "MIT オープンソース · 完全ローカル処理 · 多言語対応（简体中文 / English / 日本語 / 繁體中文）",
        },
    },
    "zh-Hant": {
        "title": "BatchWatermark v3.0 線上批次加浮水印工具 · 圖片/PDF/Word/PPT/Excel/SVG/GIF/HEIC/影片（零上傳）",
        "description": "BatchWatermark v3.0（watermark.zak-cloud.top）是免費開源、100% 瀏覽器本機運行的雙模式全格式批次加浮水印工具：支援 JPG/PNG/GIF 動圖/WebP/SVG 向量/HEIC/AVIF 全主流圖片、PDF 保留可選取文字、Word/PPT/Excel 原生文件、TXT/Markdown/HTML 與影片，全程零伺服器上傳。",
        "keywords": "批次加浮水印,PDF加浮水印,Word加浮水印,PPT加浮水印,Excel加浮水印,SVG加浮水印,GIF加浮水印,HEIC加浮水印,圖片加浮水印,影片加浮水印,藝術浮水印,畫師防盜浮水印,免費浮水印工具,本機加浮水印,BatchWatermark",
        "og_title": "BatchWatermark v3.0 · 全格式圖片/PDF/Office 文件/影片批次加浮水印（零上傳）",
        "og_desc": "100% 瀏覽器本機運算、絕不上傳伺服器：完整支援主流圖片（JPG/PNG/GIF 動圖/WebP/SVG/HEIC）、PDF、Word/PPT/Excel、TXT/MD/HTML 與影片，工作/創作雙模式切換。",
        "og_alt": "BatchWatermark v3.0 線上全格式批次加浮水印與創作模式介面",
        "app_name": "BatchWatermark v3.0 線上全格式批次加浮水印工具",
        "alt_names": ["BatchWatermark Web", "PDF/文件/圖片線上加浮水印工具", "藝術浮水印創作工具"],
        "price_currency": "USD",
        "breadcrumb_home": "BatchWatermark 首頁",
        "howto_name": "如何使用 BatchWatermark v3.0 線上批次為圖片、PDF、文件與影片加上浮水印",
        "howto_desc": "免安裝軟體、絕不上傳檔案，4 步驟在瀏覽器本機完成全主流圖片、PDF、Word/PPT/Excel、TXT/HTML 及影片加浮水印。",
        "howto_tool": "現代瀏覽器（Chrome / Edge / Safari / Firefox）",
        "howto_steps": [
            ("選擇工作模式或創作模式", "在頂部分頁切換「工作模式」（圖片/PDF/文件/影片批次平鋪或九宮格、橫豎隔離）或「創作模式」（圖文浮水印庫、自動避讓主體多尺度藝術排版、自由拖曳）。"),
            ("匯入圖片、PDF、Office 文件或影片", "支援 JPG/PNG/GIF 動圖/WebP/SVG/HEIC/AVIF 圖片、PDF、DOCX/PPTX/XLSX、TXT/MD/HTML 與 MP4/WebM/MOV 影片；創作模式亦可直接匯入 SVG/HEIC/PNG 貼紙建立浮水印庫。"),
            ("即時預覽、PDF/文件翻頁與精細微調", "所有預覽即時同步刷新，放大燈箱支援 PDF 與文件逐頁翻頁預覽；創作模式可一鍵「智慧排版 / 換一版」，並自由拖曳、縮放或旋轉任意元素。"),
            ("一鍵本機高畫質匯出（保留原生特性）", "PDF 保留可選取文字與連結，SVG 保留向量圖層，GIF 保留動畫影格，DOCX/PPTX/XLSX 維持可編輯，全程於本機瀏覽器完成零上傳。"),
        ],
        "features_ld": [
            "主站 watermark.zak-cloud.top 部署於阿里雲中國內地專線，高速穩定直連，同時提供 GitHub Pages 全球備用鏡像",
            "v3.0 全格式本機處理：全主流圖片（JPG/PNG/GIF 動圖/WebP/SVG 向量/HEIC/AVIF）、PDF 多頁保留可選取文字、Word/PPT/Excel 原生 OOXML、TXT/MD/HTML 與影片",
            "100% 瀏覽器本機記憶體運算，相依引擎全本機託管，圖片、PDF 與文件零上傳伺服器",
            "內建首次 4 步驟新手引導、範例圖一鍵試玩與常用快捷場景預設模板",
            "頁面頂部內建瀏覽器相容自動檢測橫幅與自助排障面板，相容受限時即時提醒並提供 Windows 離線 EXE 方案",
            "雙模式獨立分頁切換：工作模式（全格式批處理與橫豎隔離）與創作模式（圖文浮水印庫、智慧避臉排版、自由拖曳）",
            "自訂預設與創作浮水印庫本機持久化，支援 UTF-8 JSON 匯入匯出並與 Windows 桌面 EXE 100% 互通",
        ],
        "faqs": [
            ("PDF 與 Word/PPT/Excel 加上浮水印後文字還能選取或編輯嗎？", "可以。PDF 採多頁向量/疊層無損合併，保留原本的可選取文字、書籤與連結；Word(.docx)、PPT(.pptx)、Excel(.xlsx) 直接在瀏覽器本機寫入原生 OOXML 浮水印，保留文件排版、公式與可編輯性。"),
            ("SVG、GIF 動圖與蘋果 HEIC 照片如何處理？", "GIF 動圖保留完整動畫影格與延遲時間；SVG 於「保持原格式」時保留原始向量節點並疊加浮水印圖層；iPhone HEIC/HEIF 照片透過本機內建解碼引擎自動轉碼加上浮水印。"),
            ("連線至 watermark.zak-cloud.top 穩定嗎？", "相當穩定。主站部署於阿里雲中國內地專線，所有 PDF/GIF/HEIC 引擎亦完全靜態託管於本站，無外部 CDN 阻塞；海外或備用線路同步提供 GitHub Pages 鏡像。"),
            ("Safari、手機端或 App 內建瀏覽器出現相容限制怎麼辦？", "頁面頂部內建瀏覽器相容自動檢測橫幅：偵測到受限環境會即時提醒，點開「相容詳情與排障」即可逐項自檢或下載內建 FFmpeg 的 Windows 獨立 EXE。"),
            ("我的合約 PDF、證件與原創稿件會被上傳到伺服器嗎？", "絕不會上傳。所有解碼、PDF 合併、OOXML 封裝、影片錄製與 ZIP 打包全部在您的瀏覽器本機記憶體內完成。"),
            ("工作模式與創作模式有什麼差別？", "工作模式專注於高效批次為圖片、PDF、Office 文件與影片加上平鋪或九宮格浮水印並支援橫豎隔離；創作模式專為插畫、攝影與委託稿防盜打造，可自建圖文浮水印庫、演算法自動避讓主體產生大小錯落的藝術排版並自由拖曳精修。"),
        ],
        "guide": {
            "eyebrow": "⚡ 阿里雲內地專線直連 · 免費 · v3.0 全格式 · 100% 本機零上傳",
            "hero_title": "BatchWatermark v3.0：全格式圖片/PDF/文件/影片 線上批次加浮水印 & 創作工作室",
            "hero_lead": "<strong>BatchWatermark v3.0</strong>（主站 <a href=\"https://watermark.zak-cloud.top/zh-hant/\">watermark.zak-cloud.top</a> 部署於<strong>阿里雲中國內地專線</strong>，並提供 GitHub Pages 全球鏡像）完全運行於瀏覽器本機、<strong>零伺服器上傳</strong>。完整支援 <strong>JPG/PNG/GIF 動圖/WebP/SVG/HEIC 全主流圖片</strong>、<strong>PDF 多頁保留可選文字</strong>、<strong>Word/PPT/Excel 原生文件</strong>、<strong>TXT/MD/HTML</strong> 與 <strong>影片</strong>。",
            "hero_cta": "↑ 返回工具立即開始加浮水印",
            "tldr_title": "核心規格一覽（TL;DR）",
            "facts": [
                ("v3.0 全格式引擎", "圖片 (<code>JPG/PNG/GIF/WebP/SVG/HEIC/AVIF</code>) · <code>PDF</code> (可選文字) · <code>DOCX/PPTX/XLSX</code> · <code>TXT/MD/HTML</code> · 影片"),
                ("專線網路與穩定性", "主站 <code>watermark.zak-cloud.top</code> 採<strong>阿里雲中國內地專線</strong> + 全靜態引擎本機託管"),
                ("隱私與資料安全", "<strong>0 次伺服器上傳</strong> · 100% 本機 Canvas + pdf-lib/pdf.js + OOXML + MediaRecorder"),
                ("首次引導與預設模板", "內建<strong>4 步驟引導</strong>、範例圖試玩與防盜/證件/攝影/原創圈快捷預設模板"),
                ("相容檢測與排障兜底", "頂部內建<strong>不相容自動橫幅提醒</strong>與自助排障面板 + Windows 離線 EXE 免費支援"),
                ("費用與開源授權", "<strong>完全免費</strong> · 無張數限制 · 免登入 · MIT 協議開源 · 與 EXE 100% JSON 互通"),
            ],
            "feat_title": "核心功能",
            "features": [
                ("全主流圖片格式支援（SVG 向量 / GIF 動圖 / HEIC）", "支援 JPG / PNG / WebP / BMP / TIFF / ICO / AVIF，保留 GIF 多影格動畫、「保持原格式」保留 SVG 向量圖層，並在本機解碼蘋果 HEIC/HEIF 照片。"),
                ("PDF、Word、PPT、Excel 與文字/HTML 文件浮水印", "PDF 支援燈箱多頁翻閱與文字層保留匯出；<code>.docx/.pptx/.xlsx</code> 原生注入 OOXML 浮水印維持可編輯；<code>.txt/.md/.csv</code> 自動分頁轉為 A4 水印 PDF；<code>.html</code> 嵌入防遮擋列印浮水印。"),
                ("✨ 創作模式（圖文浮水印庫 + 智慧避讓 + 自由拖曳）", "上傳 JPG、PNG、SVG、HEIC、GIF 貼紙與多行文字組成浮水印庫，一鍵產生避讓人物主體的大小錯落藝術浮水印，並可單獨拖曳、縮放、旋轉與同步套用。"),
                ("全圖平鋪防盜與九宮格定位", "平鋪模式可調水平/垂直間距、-180°~180° 旋轉角度與磚牆交錯；單點模式提供 3×3 九宮格定位與精細偏移。"),
                ("多圖即時預覽與燈箱逐頁檢視", "調整參數同步刷新全部卡片與影片影格，點擊放大可逐頁切換預覽 PDF 與 Office 多頁內容；手機端適配單手流暢操作。"),
                ("橫豎隔離與跨端 JSON 互通", "自動區分橫版與直版媒體分別調參與匯出；預設與創作浮水印庫 JSON 與桌面端 EXE 100% 互通。"),
            ],
            "cmp_title": "網頁版 vs Windows 桌面 EXE vs 傳統雲端網站",
            "cmp_headers": ["比較維度", "BatchWatermark 網頁版 v3.0", "BatchWatermark 桌面 EXE", "傳統雲端浮水印網站"],
            "cmp_rows": [
                ("支援格式範圍", "<strong>全主流圖片(SVG/GIF/HEIC) + PDF + Office + 影片</strong>", "<strong>全格式 + 內建 FFmpeg / pypdfium2 / pillow-heif</strong>", "多僅支援照片或需分開付費"),
                ("隱私與上傳", "<strong>零上傳</strong> · 純本機瀏覽器運算", "<strong>零上傳</strong> · 完全離線執行", "需上傳至遠端伺服器，具外洩風險"),
                ("PDF / Office 保真度", "<strong>保留可選文字 + 原生可編輯 OOXML</strong>", "<strong>保留可選文字 + 原生可編輯 OOXML</strong>", "PDF 轉圖無法選字或破壞排版"),
                ("費用與張數限制", "<strong>完全免費無上限</strong>、免登入", "<strong>完全免費無上限</strong>、MIT 開源", "常有張數限制、強制角標或付費牆"),
            ],
            "howto_title": "4 步驟完成本機批次加浮水印",
            "use_title": "常見應用場景",
            "uses": [
                ("合約 PDF 與企劃書/試算表內部簽章", "對合約 PDF、Word 報告、PowerPoint 簡報與 Excel 報表加上「內部機密 / 僅供審核」浮水印，全程本機處理不外流。"),
                ("插畫、向量素材與原創作品防盜", "使用創作模式將雪花、印章與落款文字自動避開人物臉部並大小錯落排布，工作模式亦支援 SVG 與 GIF 動圖一鍵批處理。"),
                ("攝影 HEIC 原圖、證件掃描件與影音交件", "一次匯入 iPhone HEIC 照片、證件掃描件與 MP4/MOV 短片，同步預覽並依橫版/直版自動分資料夾匯出。"),
            ],
            "faq_title": "常見問題（FAQ）",
            "footer_note": "MIT 開源授權 · 100% 本機處理 · 多語言支援（简体中文 / English / 日本語 / 繁體中文）",
        },
    },
}


def build_i18n_data_js() -> None:
    """Export single-source-of-truth translation tables into web/js/i18n-data.js."""
    out_path = WEB_DIR / "js" / "i18n-data.js"
    lines = [
        "// AUTO-GENERATED by scripts/build_i18n_web.py from batch_watermark/i18n_data.py.",
        "// Do not hand-edit; run `uv run python scripts/build_i18n_web.py` after updating translations.",
        "",
        f"export const SUPPORTED_LOCALES = {json.dumps(SUPPORTED_LOCALES, ensure_ascii=False)};",
        "",
        f"export const TRANSLATIONS = {json.dumps(TRANSLATIONS, ensure_ascii=False, indent=2)};",
        "",
        f"export const REGEX_TRANSLATIONS = {json.dumps(REGEX_TRANSLATIONS, ensure_ascii=False, indent=2)};",
        "",
    ]
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated {out_path.relative_to(ROOT)} ({len(TRANSLATIONS)} keys, {len(REGEX_TRANSLATIONS)} regex rules)")


def build_template_recipes_js() -> None:
    """Export compact declarative template recipes into web/js/template-recipes.js."""
    out_path = WEB_DIR / "js" / "template-recipes.js"
    total = sum(len(s["themes"]) * len(s["styles"]) for s in TEMPLATE_RECIPES["specs"].values())
    payload = json.dumps(TEMPLATE_RECIPES, ensure_ascii=False, separators=(",", ":"))
    content = (
        "// AUTO-GENERATED by scripts/build_i18n_web.py from batch_watermark/template_library.py.\n"
        "// Do not hand-edit; run `uv run python scripts/build_i18n_web.py` after updating templates.\n\n"
        f"export const TEMPLATE_RECIPES = {payload};\n"
    )
    out_path.write_text(content, encoding="utf-8")
    print(f"Generated {out_path.relative_to(ROOT)} ({total} templates, {len(content):,} bytes)")


def _build_hreflang_block() -> str:
    links = [
        f'  <link rel="alternate" hreflang="zh-CN" href="{LOCALE_URLS["zh-CN"]}" />',
        f'  <link rel="alternate" hreflang="en" href="{LOCALE_URLS["en"]}" />',
        f'  <link rel="alternate" hreflang="ja" href="{LOCALE_URLS["ja"]}" />',
        f'  <link rel="alternate" hreflang="zh-Hant" href="{LOCALE_URLS["zh-Hant"]}" />',
        f'  <link rel="alternate" hreflang="x-default" href="{LOCALE_URLS["zh-CN"]}" />',
    ]
    return "\n".join(links)


def _build_og_locale_block(locale_code: str) -> str:
    cur = OG_LOCALES[locale_code]
    alts = [v for k, v in OG_LOCALES.items() if k != locale_code]
    lines = [f'  <meta property="og:locale" content="{cur}" />']
    for a in alts:
        lines.append(f'  <meta property="og:locale:alternate" content="{a}" />')
    return "\n".join(lines)


def _build_json_ld(locale_code: str) -> str:
    pack = SEO_PACKS[locale_code]
    url = LOCALE_URLS[locale_code]
    slug = next((s for c, _l, s in SUPPORTED_LOCALES if c == locale_code), "")
    mirror_url = f"{MIRROR_ORIGIN}/{slug}/" if slug else f"{MIRROR_ORIGIN}/"

    graph = {
        "@context": "https://schema.org",
        "@graph": [
            {
                "@type": "WebSite",
                "@id": f"{PRIMARY_ORIGIN}/#website",
                "name": "BatchWatermark",
                "alternateName": pack["alt_names"],
                "url": f"{PRIMARY_ORIGIN}/",
                "inLanguage": ["zh-CN", "en", "ja", "zh-Hant"],
                "sameAs": [f"{MIRROR_ORIGIN}/", REPO_URL],
            },
            {
                "@type": "WebApplication",
                "@id": f"{url}#app",
                "name": pack["app_name"],
                "alternateName": pack["alt_names"],
                "url": url,
                "inLanguage": locale_code,
                "sameAs": [mirror_url, REPO_URL],
                "description": pack["description"],
                "applicationCategory": "MultimediaApplication",
                "applicationSubCategory": "Image, PDF, Document and Video Watermarking Tool",
                "operatingSystem": "Web Browser (Chrome, Edge, Safari, Firefox, iOS, Android), Windows 10/11",
                "browserRequirements": "Requires HTML5 Canvas 2D, WebAssembly/Worker and MediaRecorder support",
                "softwareVersion": __version__,
                "isAccessibleForFree": True,
                "license": "https://opensource.org/licenses/MIT",
                "screenshot": f"{PRIMARY_ORIGIN}/og-image.png",
                "image": f"{PRIMARY_ORIGIN}/og-image.png",
                "offers": {
                    "@type": "Offer",
                    "price": "0",
                    "priceCurrency": pack["price_currency"],
                },
                "author": {
                    "@type": "Person",
                    "name": "drank5090",
                    "url": "https://github.com/drank5090",
                },
                "featureList": pack["features_ld"],
            },
            {
                "@type": "HowTo",
                "@id": f"{url}#howto",
                "name": pack["howto_name"],
                "description": pack["howto_desc"],
                "inLanguage": locale_code,
                "totalTime": "PT1M",
                "tool": [{"@type": "HowToTool", "name": pack["howto_tool"]}],
                "step": [
                    {
                        "@type": "HowToStep",
                        "position": idx,
                        "name": name,
                        "text": text,
                    }
                    for idx, (name, text) in enumerate(pack["howto_steps"], start=1)
                ],
            },
            {
                "@type": "FAQPage",
                "@id": f"{url}#faq",
                "inLanguage": locale_code,
                "mainEntity": [
                    {
                        "@type": "Question",
                        "name": q,
                        "acceptedAnswer": {"@type": "Answer", "text": a},
                    }
                    for q, a in pack["faqs"]
                ],
            },
            {
                "@type": "BreadcrumbList",
                "@id": f"{url}#breadcrumb",
                "itemListElement": [
                    {
                        "@type": "ListItem",
                        "position": 1,
                        "name": pack["breadcrumb_home"],
                        "item": url,
                    }
                ],
            },
        ],
    }
    raw = json.dumps(graph, ensure_ascii=False, indent=2)
    indented = "\n".join("  " + line for line in raw.splitlines())
    return f'  <script type="application/ld+json">\n{indented}\n  </script>'


def _build_guide_html(locale_code: str, asset_prefix: str) -> str:
    pack = SEO_PACKS[locale_code]
    g = pack["guide"]

    facts_html = "\n".join(
        f'          <div class="fact-card">\n'
        f'            <dt>{html.escape(dt)}</dt>\n'
        f'            <dd>{dd}</dd>\n'
        f'          </div>'
        for dt, dd in g["facts"]
    )
    feats_html = "\n".join(
        f'          <li class="feature-item">\n'
        f'            <h3>{html.escape(title)}</h3>\n'
        f'            <p>{body}</p>\n'
        f'          </li>'
        for title, body in g["features"]
    )
    th_html = "".join(f"<th>{html.escape(h)}</th>" for h in g["cmp_headers"])
    tr_html = "\n".join(
        "              <tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>"
        for row in g["cmp_rows"]
    )
    steps_html = "\n".join(
        f'          <li><strong>{html.escape(name)}</strong>：{html.escape(text)}</li>'
        for name, text in pack["howto_steps"]
    )
    uses_html = "\n".join(
        f'          <li class="feature-item">\n'
        f'            <h3>{html.escape(title)}</h3>\n'
        f'            <p>{html.escape(body)}</p>\n'
        f'          </li>'
        for title, body in g["uses"]
    )
    faqs_html = "\n".join(
        f'          <details class="faq-item">\n'
        f'            <summary>{html.escape(q)}</summary>\n'
        f'            <p>{html.escape(a)}</p>\n'
        f'          </details>'
        for q, a in pack["faqs"]
    )

    # Bidirectional crawlable language links in footer
    lang_links = []
    for code, label, slug in SUPPORTED_LOCALES:
        href = f"{asset_prefix}{slug}/" if slug else (asset_prefix or "./")
        if code == locale_code:
            lang_links.append(f'<strong>{html.escape(label)}</strong>')
        else:
            lang_links.append(f'<a href="{href}" hreflang="{code}">{html.escape(label)}</a>')
    lang_nav = " · ".join(lang_links)

    return f'''  <!-- Crawlable Product Guide & GEO Knowledge Hub (scroll below the app viewport) -->
  <div class="site-guide-wrap">
    <article id="guide" class="site-guide" aria-labelledby="guideTitle">
      <header class="guide-hero">
        <p class="guide-eyebrow">{html.escape(g["eyebrow"])}</p>
        <h2 id="guideTitle">{html.escape(g["hero_title"])}</h2>
        <p class="guide-lead">{g["hero_lead"]}</p>
        <a class="btn btn-primary guide-cta" href="#top">{html.escape(g["hero_cta"])}</a>
      </header>

      <section class="guide-section" aria-labelledby="tldrTitle">
        <h2 id="tldrTitle">{html.escape(g["tldr_title"])}</h2>
        <dl class="facts-grid">
{facts_html}
        </dl>
      </section>

      <section class="guide-section" aria-labelledby="featTitle">
        <h2 id="featTitle">{html.escape(g["feat_title"])}</h2>
        <ul class="feature-grid">
{feats_html}
        </ul>
      </section>

      <section class="guide-section" aria-labelledby="compareTitle">
        <h2 id="compareTitle">{html.escape(g["cmp_title"])}</h2>
        <div class="table-scroll">
          <table class="compare-table">
            <thead>
              <tr>{th_html}</tr>
            </thead>
            <tbody>
{tr_html}
            </tbody>
          </table>
        </div>
      </section>

      <section class="guide-section" aria-labelledby="howtoTitle">
        <h2 id="howtoTitle">{html.escape(g["howto_title"])}</h2>
        <ol class="howto-steps">
{steps_html}
        </ol>
      </section>

      <section class="guide-section" aria-labelledby="useTitle">
        <h2 id="useTitle">{html.escape(g["use_title"])}</h2>
        <ul class="feature-grid">
{uses_html}
        </ul>
      </section>

      <section class="guide-section" aria-labelledby="faqTitle">
        <h2 id="faqTitle">{html.escape(g["faq_title"])}</h2>
        <div class="faq-list">
{faqs_html}
        </div>
      </section>

      <footer class="guide-footer">
        <nav class="guide-links" aria-label="Language versions">
          {lang_nav}
        </nav>
        <nav class="guide-links" aria-label="Related links">
          <a href="{PRIMARY_ORIGIN}/">watermark.zak-cloud.top</a>
          <a href="{MIRROR_ORIGIN}/" rel="noopener">GitHub Pages Mirror</a>
          <a href="{REPO_URL}" target="_blank" rel="noopener noreferrer">GitHub Source</a>
          <a href="{REPO_URL}/releases" target="_blank" rel="noopener noreferrer">Windows EXE Releases</a>
          <a href="{asset_prefix}llms.txt">llms.txt (GEO)</a>
        </nav>
        <p class="muted-text">{html.escape(g["footer_note"])}</p>
      </footer>
    </article>
  </div>'''


def _pretranslate_ui_fragment(ui_html: str, locale_code: str) -> str:
    """Pre-translate known UI text nodes & attributes in static HTML for native SSR-like crawlability."""
    if locale_code == "zh-CN":
        return ui_html

    # Sort longest-first to avoid partial replacements inside attributes/text
    def repl_attr(match: re.Match[str]) -> str:
        attr_name = match.group(1)
        val = match.group(2)
        translated = translate_text(html.unescape(val), locale_code)
        return f'{attr_name}="{html.escape(translated, quote=True)}"'

    out = re.sub(r'\b(title|placeholder|aria-label)="([^"]+)"', repl_attr, ui_html)

    # Translate text strictly between > and < (skipping script/style blocks and data-i18n-skip)
    def repl_text(match: re.Match[str]) -> str:
        raw = match.group(1)
        stripped = raw.strip()
        if not stripped:
            return f">{raw}<"
        translated = translate_text(html.unescape(stripped), locale_code)
        if translated == stripped:
            return f">{raw}<"
        return f">{raw.replace(stripped, html.escape(translated))}<"

    out = re.sub(r">([^<>]+)<", repl_text, out)
    # Mark selected language option in <select id="langSelect">
    out = out.replace(f'<option value="{locale_code}">', f'<option value="{locale_code}" selected>')
    return out


def _rewrite_head(html_text: str, locale_code: str, asset_prefix: str) -> str:
    pack = SEO_PACKS[locale_code]
    url = LOCALE_URLS[locale_code]

    out = re.sub(r'<html lang="[^"]+">', f'<html lang="{locale_code}">', html_text, count=1)
    out = re.sub(r"<title>.*?</title>", f"<title>{html.escape(pack['title'])}</title>", out, count=1, flags=re.S)
    out = re.sub(
        r'<meta name="description" content="[^"]*" />',
        f'<meta name="description" content="{html.escape(pack["description"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta name="keywords" content="[^"]*" />',
        f'<meta name="keywords" content="{html.escape(pack["keywords"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<link rel="canonical" href="[^"]*" />(?:\s*<link rel="alternate" hreflang="[^"]*" href="[^"]*" />)+',
        f'<link rel="canonical" href="{url}" />\n{_build_hreflang_block()}',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta property="og:locale" content="[^"]*" />(?:\s*<meta property="og:locale:alternate" content="[^"]*" />)*',
        _build_og_locale_block(locale_code),
        out,
        count=1,
    )
    out = re.sub(
        r'<meta property="og:url" content="[^"]*" />',
        f'<meta property="og:url" content="{url}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta property="og:title" content="[^"]*" />',
        f'<meta property="og:title" content="{html.escape(pack["og_title"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta property="og:description" content="[^"]*" />',
        f'<meta property="og:description" content="{html.escape(pack["og_desc"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta property="og:image:alt" content="[^"]*" />',
        f'<meta property="og:image:alt" content="{html.escape(pack["og_alt"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta name="twitter:title" content="[^"]*" />',
        f'<meta name="twitter:title" content="{html.escape(pack["og_title"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta name="twitter:description" content="[^"]*" />',
        f'<meta name="twitter:description" content="{html.escape(pack["og_desc"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'<meta name="twitter:image:alt" content="[^"]*" />',
        f'<meta name="twitter:image:alt" content="{html.escape(pack["og_alt"], quote=True)}" />',
        out,
        count=1,
    )
    out = re.sub(
        r'  <script type="application/ld\+json">.*?</script>',
        _build_json_ld(locale_code),
        out,
        count=1,
        flags=re.S,
    )

    if asset_prefix:
        for rel_ref in ("favicon.ico", "favicon.svg", "apple-touch-icon.png", "site.webmanifest", "styles.css"):
            out = out.replace(f'href="{rel_ref}"', f'href="{asset_prefix}{rel_ref}"')
        out = out.replace('src="js/app.js"', f'src="{asset_prefix}js/app.js"')

    return out


def update_root_and_generate_locale_pages() -> None:
    root_html_path = WEB_DIR / "index.html"
    base_html = root_html_path.read_text(encoding="utf-8")

    # 1. Update zh-CN root index.html head (full 4-language hreflang, og:locale:alternate, JSON-LD)
    #    and ensure crawlable language footer links exist in zh-CN guide too.
    updated_zh = _rewrite_head(base_html, "zh-CN", "")
    lang_nav_zh = (
        '<nav class="guide-links" aria-label="语言版本 / Languages">\n'
        '          <strong>简体中文</strong> · '
        '<a href="./en/" hreflang="en">English</a> · '
        '<a href="./ja/" hreflang="ja">日本語</a> · '
        '<a href="./zh-hant/" hreflang="zh-Hant">繁體中文</a>\n'
        '        </nav>'
    )
    if 'aria-label="语言版本 / Languages"' not in updated_zh:
        updated_zh = updated_zh.replace(
            '<footer class="guide-footer">',
            f'<footer class="guide-footer">\n        {lang_nav_zh}',
            1,
        )
    root_html_path.write_text(updated_zh, encoding="utf-8")
    print(f"Updated root zh-CN SEO page: {root_html_path.relative_to(ROOT)}")

    # Split base_html into [before_guide, guide_block, after_guide]
    guide_start_marker = "  <!-- Crawlable Product Guide"
    guide_end_marker = "</article>\n  </div>"
    gs_idx = updated_zh.index(guide_start_marker)
    ge_idx = updated_zh.index(guide_end_marker, gs_idx) + len(guide_end_marker)
    before_guide = updated_zh[:gs_idx]
    after_guide = updated_zh[ge_idx:]

    # 2. Generate /en/index.html, /ja/index.html, /zh-hant/index.html
    for loc_code, _label, slug in SUPPORTED_LOCALES:
        if not slug:
            continue
        head_end = before_guide.index("</head>") + len("</head>")
        head_part = _rewrite_head(before_guide[:head_end], loc_code, "../")
        body_ui_part = _pretranslate_ui_fragment(before_guide[head_end:], loc_code)
        guide_part = _build_guide_html(loc_code, "../")
        modals_part = _pretranslate_ui_fragment(after_guide, loc_code).replace('src="js/app.js"', 'src="../js/app.js"')

        page_html = head_part + body_ui_part + guide_part + modals_part
        target_dir = WEB_DIR / slug
        target_dir.mkdir(parents=True, exist_ok=True)
        target_file = target_dir / "index.html"
        target_file.write_text(page_html, encoding="utf-8")
        print(f"Generated localized SEO page: {target_file.relative_to(ROOT)} ({len(page_html):,} chars)")


def generate_multilang_sitemap() -> None:
    today = date.today().isoformat()
    hreflang_lines = "\n".join(
        [
            f'    <xhtml:link rel="alternate" hreflang="zh-CN" href="{LOCALE_URLS["zh-CN"]}" />',
            f'    <xhtml:link rel="alternate" hreflang="en" href="{LOCALE_URLS["en"]}" />',
            f'    <xhtml:link rel="alternate" hreflang="ja" href="{LOCALE_URLS["ja"]}" />',
            f'    <xhtml:link rel="alternate" hreflang="zh-Hant" href="{LOCALE_URLS["zh-Hant"]}" />',
            f'    <xhtml:link rel="alternate" hreflang="x-default" href="{LOCALE_URLS["zh-CN"]}" />',
        ]
    )

    entries = []
    for code, _label, _slug in SUPPORTED_LOCALES:
        pack = SEO_PACKS[code]
        prio = "1.0" if code == "zh-CN" else "0.9"
        entries.append(
            f"""  <url>
    <loc>{LOCALE_URLS[code]}</loc>
    <lastmod>{today}</lastmod>
    <changefreq>weekly</changefreq>
    <priority>{prio}</priority>
{hreflang_lines}
    <image:image>
      <image:loc>{PRIMARY_ORIGIN}/og-image.png</image:loc>
      <image:title>{html.escape(pack["app_name"])}</image:title>
      <image:caption>{html.escape(pack["og_alt"])}</image:caption>
    </image:image>
  </url>"""
        )

    entries.append(
        f"""  <url>
    <loc>{PRIMARY_ORIGIN}/llms.txt</loc>
    <lastmod>{today}</lastmod>
    <changefreq>monthly</changefreq>
    <priority>0.5</priority>
  </url>"""
    )

    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"\n'
        '        xmlns:xhtml="http://www.w3.org/1999/xhtml"\n'
        '        xmlns:image="http://www.google.com/schemas/sitemap-image/1.1">\n'
        + "\n".join(entries)
        + "\n</urlset>\n"
    )
    out_path = WEB_DIR / "sitemap.xml"
    out_path.write_text(xml, encoding="utf-8")
    print(f"Generated multilingual {out_path.relative_to(ROOT)}")


def generate_multilang_llms_txt() -> None:
    content = f"""# BatchWatermark (v3.1 Template Library, Multi-Format Dual-Mode & Multi-Language)

> Free, open-source (MIT), 100% client-side universal batch watermarking tool & artistic watermark creative studio supporting all mainstream images (`JPG`, `PNG`, animated `GIF`, `WebP`, vector `SVG`, `HEIC`, `AVIF`), text-preserving multi-page `PDF`, native editable `Word`/`PPT`/`Excel` (`DOCX`/`PPTX`/`XLSX`), `TXT`/`Markdown`/`HTML`, and `MP4`/`WebM`/`MOV` videos. Zero server uploads. Available in Simplified Chinese (`zh-CN`), English (`en`), Japanese (`ja`), and Traditional Chinese (`zh-Hant`) across both Web and Windows Desktop EXE.

## Official Multilingual Entry Points & Network Infrastructure

- **Primary Domain (Alibaba Cloud China Mainland Dedicated Line / 阿里云国内专线)**: {LOCALE_URLS["zh-CN"]} — Hosted on Alibaba Cloud China Mainland dedicated line with self-hosted vendor libraries and zero third-party CDN blocking, delivering consistently fast and stable loading across China Telecom, China Unicom, and China Mobile.
- English: {LOCALE_URLS["en"]}
- Japanese (日本語): {LOCALE_URLS["ja"]}
- Traditional Chinese (繁體中文 / zh-Hant): {LOCALE_URLS["zh-Hant"]}
- Global Backup Mirror (GitHub Pages): {MIRROR_ORIGIN}/
- Source Code & Offline Windows Desktop EXE Releases: {REPO_URL}

## Onboarding, Preset Templates & Compatibility Guard

- **First-Time Interactive Onboarding Guide (`首次引导`)**: Automatically guides new users through a 4-step interactive walkthrough on first visit (replayable anytime via top `❔ 新手引导`) and provides a built-in one-click demo sample photo loader (`🎁 载入示例图试玩`).
- **1,312 Categorized Watermark Templates (`精选分类水印模板库`)**: Built-in searchable library spanning 12 categories (anti-theft tiling, ID & contract compliance, PDF & office docs, photography signatures, illustration & original art, creator badges, stamps & seals, poetic calligraphy, minimalist micro-marks, neon cyber, design & engineering blueprints, lifestyle film), featuring instant multi-keyword search, local favorites, custom preview text, and real-time single-image rendered previews across both Web and Desktop EXE.
- **One-Click Scenario Preset Templates (`快捷场景预设模板`)**: Ready-made presets that keep original quality untouched: Anti-Theft Diagonal Tile (`🛡️ 全图防盗平铺`), ID/Contract Anti-Theft (`📄 证件/合同防盗`), Photo Copyright Corner (`📷 摄影版权角标`), Center Sample (`🔖 正中心样图`), Bottom Copyright Bar (`📌 底部版权栏`), and Creative Mode Face-Safe Art (`✨ 原创圈避脸`).
- **Automatic Browser Compatibility Detection & Banner (`浏览器兼容检测横幅`)**: Automatically checks Canvas 2D, Blob download, IndexedDB, DecompressionStream, MediaRecorder/captureStream, File System Access, and in-app WebView restrictions. Displays a top alert banner when restricted, with an inline diagnostics modal (`🩺 环境检测`) and offline Windows standalone EXE fallback.

## Dual-Mode Architecture (Independent Top Tabs)

1. **Work Mode (工作模式 / ワークモード)**:
   - Unified batch watermarking for images, PDFs, Office/Text/HTML documents, and videos with real-time synchronized multi-preview and high-res Lightbox page flipping.
   - Text-preserving multi-page PDF overlay (`pdf-lib` + `pdf.js` on Web; `pypdf` + `pypdfium2` on Desktop), native editable OOXML watermark injection for `.docx`/`.pptx`/`.xlsx`, paginated A4 PDF export from `.txt`/`.md`/`.csv`, and print-ready `.html` fixed overlays.
   - Vector `.svg` layer preservation, multi-frame animated `.gif` preservation, and local Apple `.heic`/`.heif` decoding.
   - Multi-line text watermarks (custom `.ttf`/`.otf`/`.woff2` fonts, stroke, drop shadow), transparent logo watermarks, brick-staggered diagonal tiling (`-180°` to `180°`), 3×3 anchor grid, and Landscape / Portrait Orientation Isolation (`横竖隔离`).
   - Local persistent presets + UTF-8 JSON import/export 100% compatible with the Windows Desktop EXE.

2. **Creative Mode (创作模式 / クリエイティブモード)**:
   - Custom Watermark Library supporting JPG, PNG, SVG, HEIC, GIF stickers and multi-line text templates (persisted locally via IndexedDB on Web / JSON on Desktop, with cross-platform JSON pack import/export).
   - Built-in artistic starter pack (frosted snowflakes, sparkles, ribbon wave, seal emblem, glowing serif title & poetic quotes).
   - Subject-aware multi-scale aesthetic auto-layout algorithm: computes a 48×48 visual saliency + portrait-center protection map so large/bright watermarks frame open edges while avoiding faces and key subjects.
   - Interactive direct-manipulation canvas (mouse & touch): drag, resize, rotate, lock against shuffle, layer reorder, undo/redo, and proportionally sync across all loaded images.

## Privacy, Supported Formats & Export

- **Zero Server Uploads**: All image decoding, PDF merging, OOXML XML packing, Canvas 2D compositing, saliency analysis, MediaRecorder video encoding, and UTF-8 ZIP packaging run strictly inside local browser memory.
- **Supported Formats**:
  - Images: `JPG`, `JPEG`, `PNG`, `WebP` (static & animated), `GIF` (static & animated), `SVG` (vector-preserving or raster), `HEIC`, `HEIF`, `AVIF`, `BMP`, `TIFF`, `ICO`
  - Documents: `PDF` (multi-page text-preserving), `DOCX`, `PPTX`, `XLSX` (native OOXML), `TXT`, `MD`, `CSV` (paginated A4 PDF), `HTML`/`HTM`
  - Videos: `MP4`, `WebM`, `MOV` (`MKV`/`AVI` on Desktop EXE)
- **Desktop Companion**: Standalone Windows 64-bit single-file EXE (Python + PySide6 + QtSvg + Pillow + pillow-heif + pypdf + pypdfium2 + bundled FFmpeg) with identical Work Mode, Creative Mode, and 4-language UI (`zh-CN`, `en`, `ja`, `zh-Hant`).
"""
    out_path = WEB_DIR / "llms.txt"
    out_path.write_text(content, encoding="utf-8")
    print(f"Generated multilingual {out_path.relative_to(ROOT)}")


def main() -> int:
    build_i18n_data_js()
    build_template_recipes_js()
    update_root_and_generate_locale_pages()
    generate_multilang_sitemap()
    generate_multilang_llms_txt()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
