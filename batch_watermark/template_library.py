"""Single-source curated 1,312-template library with 12 categories, instant multi-token search,
and procedural sample backdrop generation for real-time single-image previews.

The JSON-serializable `TEMPLATE_RECIPES` dictionary in this module is also exported directly to
`web/js/template-recipes.js` by `scripts/build_i18n_web.py` so Desktop and Web share 100%
identical template IDs, categories, search keywords, and WatermarkConfig parameters.
"""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from typing import Any

from PIL import Image, ImageDraw

from .models import AnchorPosition, LayoutMode, WatermarkConfig, WatermarkType

# ==============================================================================
# 12 CURATED CATEGORIES (zh-CN + en / ja / zh-Hant metadata)
# ==============================================================================

TEMPLATE_CATEGORIES: list[dict[str, Any]] = [
    {
        "id": "security",
        "icon": "🛡️",
        "name": "防盗平铺与版权保护",
        "default_backdrop": "photo",
        "description": "斜向交错平铺、防裁剪网纹、版权归属声明",
        "i18n": {
            "en": "Anti-Theft Tiling & Copyright",
            "ja": "盗用防止タイル・著作権",
            "zh-Hant": "防盜平鋪與版權保護",
        },
    },
    {
        "id": "id_contract",
        "icon": "📄",
        "name": "证件、合同与合规留档",
        "default_backdrop": "document",
        "description": "身份证/执照/资质专用意图声明、合同保密与审阅留档",
        "i18n": {
            "en": "ID Cards, Contracts & Compliance",
            "ja": "本人確認・契約書・コンプライアンス",
            "zh-Hant": "證件、合約與合規留檔",
        },
    },
    {
        "id": "office_pdf",
        "icon": "📑",
        "name": "PDF 与办公文档专用",
        "default_backdrop": "document",
        "description": "内部绝密/草案/受控文件、Word/PPT/Excel 跨页标示",
        "i18n": {
            "en": "PDF & Office Documents",
            "ja": "PDF・Office 文書専用",
            "zh-Hant": "PDF 與辦公文件專用",
        },
    },
    {
        "id": "photography",
        "icon": "📷",
        "name": "摄影作品与画廊署名",
        "default_backdrop": "photo",
        "description": "胶片角标、RAW 样图、婚礼/人像/风光摄影版权落款",
        "i18n": {
            "en": "Photography & Gallery Signatures",
            "ja": "写真・ギャラリー署名",
            "zh-Hant": "攝影作品與畫廊署名",
        },
    },
    {
        "id": "original_art",
        "icon": "🎨",
        "name": "原创插画、约稿与设圈",
        "default_backdrop": "art",
        "description": "禁二改/禁AI训练/约稿过程稿/OC设图防盗保护",
        "i18n": {
            "en": "Illustration, Commissions & Original Art",
            "ja": "イラスト・有償依頼・オリジナル",
            "zh-Hant": "原創插畫、約稿與設圈",
        },
    },
    {
        "id": "social_media",
        "icon": "📱",
        "name": "自媒体、专栏与视频角标",
        "default_backdrop": "photo",
        "description": "账号 @ 署名、转载声明、视频角标与专栏配图标识",
        "i18n": {
            "en": "Creators, Articles & Video Badges",
            "ja": "SNS・動画・記事コーナー表記",
            "zh-Hant": "自媒體、專欄與影片角標",
        },
    },
    {
        "id": "stamp_seal",
        "icon": "🔖",
        "name": "印章、审定与盖章风",
        "default_backdrop": "document",
        "description": "已核准/作废/样件/朱红印章与传统落款质感",
        "i18n": {
            "en": "Stamps, Seals & Approval Marks",
            "ja": "スタンプ・承認印・印鑑風",
            "zh-Hant": "印章、審定與蓋章風",
        },
    },
    {
        "id": "calligraphy",
        "icon": "🖋️",
        "name": "国风诗词、书法与文艺",
        "default_backdrop": "art",
        "description": "雅致宋体/楷体/仿宋诗意短句、节气题跋与书画落款",
        "i18n": {
            "en": "Poetic, Calligraphy & Literary",
            "ja": "和風・詩文・書道テイスト",
            "zh-Hant": "國風詩詞、書法與文藝",
        },
    },
    {
        "id": "minimal",
        "icon": "🤍",
        "name": "极简无干扰与隐形微印",
        "default_backdrop": "photo",
        "description": "低透明度微水印、超细字号边角标示与高雅留白",
        "i18n": {
            "en": "Minimalist & Subtle Micro Marks",
            "ja": "ミニマル・極薄透かし",
            "zh-Hant": "極簡無干擾與隱形微印",
        },
    },
    {
        "id": "neon_cyber",
        "icon": "⚡",
        "name": "霓虹赛博与潮流视觉",
        "default_backdrop": "dark",
        "description": "高饱和电光青/品红/荧光黄/等宽代码科技风",
        "i18n": {
            "en": "Neon Cyber & Tech Visuals",
            "ja": "ネオンサイバー・テック風",
            "zh-Hant": "霓虹賽博與潮流視覺",
        },
    },
    {
        "id": "design_eng",
        "icon": "📐",
        "name": "设计提案、UI 与工程图纸",
        "default_backdrop": "document",
        "description": "方案初稿/定稿/V1.0/蓝图/建筑与 UI 交付标注",
        "i18n": {
            "en": "Design Drafts, UI & Blueprints",
            "ja": "デザイン案・UI・図面",
            "zh-Hant": "設計提案、UI 與工程圖紙",
        },
    },
    {
        "id": "lifestyle",
        "icon": "🌿",
        "name": "旅行、胶片与生活手账",
        "default_backdrop": "photo",
        "description": "旅拍日记、复古胶片时间印、咖啡日常与手账印记",
        "i18n": {
            "en": "Travel, Film & Daily Journal",
            "ja": "旅・フィルム・日常ログ",
            "zh-Hant": "旅行、膠片與生活手帳",
        },
    },
]


# ==============================================================================
# CURATED THEMES & VISUAL STYLES PER CATEGORY (164 themes * 8 styles = 1,312)
# ==============================================================================

_CATEGORY_SPECS: dict[str, dict[str, Any]] = {
    "security": {
        "themes": [
            {"id": "copy_prohibit", "title": "禁止盗图搬运", "text": "© 原创版权所有 · 禁止盗图搬运", "tags": ["版权", "防盗", "原创", "anti-theft"]},
            {"id": "no_repost", "title": "未经授权严禁转载", "text": "未经授权 · 严禁转载 / 商用", "tags": ["授权", "严禁", "商用", "repost"]},
            {"id": "copyright_reserve", "title": "All Rights Reserved", "text": "© 2026 All Rights Reserved", "tags": ["英文", "国际", "版权", "copyright"]},
            {"id": "internal_only", "title": "仅供内部审阅", "text": "© 仅供内部使用 · 请勿外传", "tags": ["内部", "审阅", "保密"]},
            {"id": "sample_proof", "title": "高清样图防盗版", "text": "SAMPLE PROOF · 样图防盗", "tags": ["样图", "选片", "proof"]},
            {"id": "brand_protect", "title": "品牌视觉资产保护", "text": "BRAND ASSET · 盗用必究", "tags": ["品牌", "资产", "盗用必究"]},
            {"id": "archive_guard", "title": "影像资料存档专用", "text": "仅供资料存档 · 禁止二次传播", "tags": ["存档", "传播"]},
            {"id": "watermark_demo", "title": "DEMO 演示预览", "text": "DEMO PREVIEW · 非最终授权文件", "tags": ["演示", "demo", "预览"]},
            {"id": "no_screenshot", "title": "请勿截屏翻拍", "text": "受保护素材 · 请勿截屏外传", "tags": ["截屏", "保护"]},
            {"id": "source_trace", "title": "可溯源编号防护", "text": "TRACE ID #2026 · 侵权追责", "tags": ["溯源", "编号", "追责"]},
            {"id": "client_review", "title": "客户选片专供", "text": "客户预览样片 · 交付后去水印", "tags": ["客户", "选片", "样片"]},
            {"id": "copyright_dual", "title": "中英双语版权声明", "text": "© 版权受保护\nCopyright Protected", "tags": ["双语", "多行", "版权"]},
            {"id": "media_lock", "title": "数字内容专享保护", "text": "DIGITAL PROTECTED · 禁止擅自修改", "tags": ["数字", "保护"]},
            {"id": "agency_media", "title": "视觉工作室专供样片", "text": "STUDIO PREVIEW · 未经许可禁止下载", "tags": ["工作室", "样片"]},
            {"id": "exclusive_view", "title": "仅限指定对象查阅", "text": "授权专享 · 严禁转发第三方", "tags": ["专享", "授权"]},
            {"id": "full_shield", "title": "全图双行密集防护", "text": "© PROTECTED COPY\n禁止复制 / 剪裁 / 盗用", "tags": ["密集", "双行", "防裁剪"]},
        ],
        "styles": [
            {"id": "diag_white", "name": "斜向白字柔影砖墙平铺", "tags": ["平铺", "斜向", "白", "砖墙"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 40, "text_color": "#FFFFFF", "opacity": 44, "rotation": -25, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "tile_spacing_x": 120, "tile_spacing_y": 100, "tile_stagger": True}},
            {"id": "dense_grid", "name": "高密 -45° 防裁剪网纹", "tags": ["平铺", "高密", "斜向", "45度"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑 粗体", "font_size": 32, "text_color": "#FFFFFF", "opacity": 38, "rotation": -45, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#000000", "shadow_enabled": False, "tile_spacing_x": 75, "tile_spacing_y": 70, "tile_stagger": True}},
            {"id": "red_alert", "name": "醒目朱红斜向警示", "tags": ["平铺", "红", "警示", "斜向"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑 粗体", "font_size": 36, "text_color": "#EF4444", "opacity": 46, "rotation": -28, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 110, "tile_spacing_y": 95, "tile_stagger": True}},
            {"id": "gold_shield", "name": "香槟金斜向高级防护", "tags": ["平铺", "金", "黄", "斜向"], "cfg": {"layout_mode": "tiled", "font_name": "宋体", "font_size": 38, "text_color": "#FDE68A", "opacity": 52, "rotation": -20, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#1E293B", "shadow_enabled": True, "shadow_offset": 3, "tile_spacing_x": 135, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "center_huge", "name": "正中心大号透视样图", "tags": ["单点", "居中", "中心", "大字"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "微软雅黑 粗体", "font_size": 72, "text_color": "#FFFFFF", "opacity": 62, "rotation": -22, "stroke_enabled": True, "stroke_width": 3, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 4}},
            {"id": "center_wide", "name": "横贯居中粗黑描边", "tags": ["单点", "居中", "横向"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "黑体", "font_size": 58, "text_color": "#F8FAFC", "opacity": 68, "rotation": 0, "stroke_enabled": True, "stroke_width": 3, "stroke_color": "#000000", "shadow_enabled": True, "shadow_offset": 4}},
            {"id": "corner_br", "name": "右下角高清角标", "tags": ["单点", "右下", "角标"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "微软雅黑", "font_size": 32, "text_color": "#FFFFFF", "opacity": 80, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "sparse_blue", "name": "冰蓝稀疏清爽平铺", "tags": ["平铺", "蓝", "清爽", "稀疏"], "cfg": {"layout_mode": "tiled", "font_name": "PingFang SC", "font_size": 38, "text_color": "#BAE6FD", "opacity": 48, "rotation": 25, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "tile_spacing_x": 165, "tile_spacing_y": 140, "tile_stagger": True}},
        ],
    },
    "id_contract": {
        "themes": [
            {"id": "id_general", "title": "证件审核专用意图", "text": "仅供本次业务审核使用 · 复印无效", "tags": ["证件", "审核", "复印无效"]},
            {"id": "id_bank", "title": "银行开户办理专用", "text": "仅限银行开户业务使用 · 他用无效", "tags": ["银行", "开户", "证件"]},
            {"id": "id_rent", "title": "租房签约核验专用", "text": "仅供房屋租赁备案核验 · 再次复印无效", "tags": ["租房", "签约", "证件"]},
            {"id": "id_hr", "title": "入职人事档案专用", "text": "仅限公司入职备案 · 严禁留存外传", "tags": ["入职", "人事", "档案"]},
            {"id": "id_loan", "title": "信贷/分期资质验证", "text": "仅限本人授信审核 · 请勿移作他用", "tags": ["信贷", "资质", "审核"]},
            {"id": "biz_license", "title": "营业执照认证专用", "text": "仅供平台实名认证审核 · 他用无效", "tags": ["营业执照", "实名", "认证"]},
            {"id": "contract_seal", "title": "合同专用 · 复印无效", "text": "合同原件留档 · 复印件他用无效", "tags": ["合同", "留档", "复印无效"]},
            {"id": "nda_contract", "title": "保密协议 · 禁止外传", "text": "商业保密协议 · 禁止复制及外传", "tags": ["合同", "保密", "协议"]},
            {"id": "bid_doc", "title": "招投标资质专用", "text": "仅供本项目投标核验使用 · 限期有效", "tags": ["投标", "招标", "资质"]},
            {"id": "tax_invoice", "title": "财税发票归档专用", "text": "财务归档凭证 · 严禁重复报销", "tags": ["财务", "发票", "凭证"]},
            {"id": "medical_record", "title": "医保理赔材料专用", "text": "仅限本人理赔核实使用 · 隐私保护", "tags": ["理赔", "医疗", "隐私"]},
            {"id": "visa_apply", "title": "签证/公证申报专用", "text": "FOR VISA / NOTARY USE ONLY", "tags": ["签证", "公证", "英文"]},
            {"id": "property_deed", "title": "房产登记过户核验", "text": "仅限不动产登记核验 · 他用无效", "tags": ["房产", "不动产", "过户"]},
            {"id": "school_enroll", "title": "学籍/报名资格复核", "text": "仅供招生资格审核 · 不得另作他途", "tags": ["报名", "审核", "学籍"]},
            {"id": "legal_evidence", "title": "司法取证材料副本", "text": "证据副本 · 未经书面许可严禁扩散", "tags": ["司法", "取证", "副本"]},
            {"id": "driver_id", "title": "驾驶证/车辆登记专用", "text": "仅供车管登记查验 · 他用概不生效", "tags": ["驾驶证", "车辆", "查验"]},
        ],
        "styles": [
            {"id": "red_dense", "name": "朱红高密斜向防复印", "tags": ["红", "防复印", "平铺", "高密"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑 粗体", "font_size": 32, "text_color": "#DC2626", "opacity": 44, "rotation": -30, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 88, "tile_spacing_y": 82, "tile_stagger": True}},
            {"id": "crimson_dual", "name": "深红合同专防黑描边", "tags": ["红", "合同", "证件", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "黑体", "font_size": 36, "text_color": "#EF4444", "opacity": 50, "rotation": -25, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 1, "shadow_color": "#FFFFFF", "tile_spacing_x": 115, "tile_spacing_y": 98, "tile_stagger": True}},
            {"id": "slate_formal", "name": "深灰合规档案平铺", "tags": ["灰", "档案", "合规", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "宋体", "font_size": 34, "text_color": "#334155", "opacity": 42, "rotation": -25, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 112, "tile_spacing_y": 95, "tile_stagger": True}},
            {"id": "navy_audit", "name": "藏青严密核验斜纹", "tags": ["蓝", "藏青", "核验", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 34, "text_color": "#1E3A8A", "opacity": 46, "rotation": -32, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 105, "tile_spacing_y": 90, "tile_stagger": True}},
            {"id": "red_center", "name": "正中红字醒目专章", "tags": ["红", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "黑体", "font_size": 52, "text_color": "#DC2626", "opacity": 58, "rotation": -20, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "blue_center", "name": "正中蓝字合约注记", "tags": ["蓝", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "微软雅黑 粗体", "font_size": 48, "text_color": "#2563EB", "opacity": 52, "rotation": -18, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "top_hdr_gray", "name": "顶部居中正式页眉注记", "tags": ["单点", "顶部", "页眉", "灰"], "cfg": {"layout_mode": "single", "anchor": "top_center", "font_name": "仿宋", "font_size": 28, "text_color": "#475569", "opacity": 78, "rotation": 0, "stroke_enabled": False, "shadow_enabled": False, "margin_y_percent": 3.0}},
            {"id": "btm_ftr_red", "name": "底部红色合规声明栏", "tags": ["红", "单点", "底部"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "微软雅黑 粗体", "font_size": 30, "text_color": "#DC2626", "opacity": 82, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_y_percent": 3.0}},
        ],
    },
    "office_pdf": {
        "themes": [
            {"id": "confidential", "title": "CONFIDENTIAL 机密", "text": "CONFIDENTIAL · 内部机密", "tags": ["pdf", "机密", "confidential"]},
            {"id": "draft_v1", "title": "DRAFT 草案初稿", "text": "DRAFT · 草案仅供征求意见", "tags": ["pdf", "草稿", "draft"]},
            {"id": "do_not_dist", "title": "严禁对外分发", "text": "DO NOT DISTRIBUTE · 严禁扩散", "tags": ["pdf", "分发", "office"]},
            {"id": "controlled_copy", "title": "受控文件副本", "text": "CONTROLLED COPY · 受控文件", "tags": ["pdf", "受控", "word"]},
            {"id": "board_deck", "title": "管理层汇报专供", "text": "MANAGEMENT BRIEF · 请勿传阅", "tags": ["ppt", "汇报", "管理层"]},
            {"id": "finance_sheet", "title": "财务报表内部版", "text": "FINANCE INTERNAL · 数据仅限内部", "tags": ["excel", "财务", "数据"]},
            {"id": "for_review", "title": "FOR REVIEW 评审版", "text": "FOR REVIEW · 评审修订中", "tags": ["评审", "review", "pdf"]},
            {"id": "sample_doc", "title": "文档样本预览", "text": "SAMPLE DOCUMENT · 样本文件", "tags": ["样本", "文档"]},
            {"id": "top_secret", "title": "绝密等级文件", "text": "TOP SECRET · 绝密资料", "tags": ["绝密", "保密"]},
            {"id": "superseded", "title": "已作废历史版本", "text": "SUPERSEDED · 旧版本已废止", "tags": ["作废", "版本"]},
            {"id": "read_only_arch", "title": "只读归档保留", "text": "ARCHIVED · 只读归档副本", "tags": ["归档", "副本"]},
            {"id": "audit_copy", "title": "审计核查专供本", "text": "AUDIT COPY · 审计专用留存", "tags": ["审计", "核查"]},
            {"id": "training_mat", "title": "内部培训讲义", "text": "INTERNAL TRAINING · 内部教材", "tags": ["培训", "讲义", "ppt"]},
            {"id": "contract_draft", "title": "协议拟稿待签署", "text": "DRAFT AGREEMENT · 拟稿待核定", "tags": ["协议", "拟稿", "word"]},
            {"id": "legal_review_doc", "title": "法务合规审阅稿", "text": "LEGAL REVIEW · 法务合规复核版", "tags": ["法务", "合规", "pdf", "word"]},
            {"id": "whitepaper_pub", "title": "白皮书官方发行版", "text": "OFFICIAL WHITEPAPER · 请保留出处", "tags": ["白皮书", "pdf", "官方"]},
        ],
        "styles": [
            {"id": "pdf_gray_45", "name": "PDF 浅灰 -45° 大字横跨", "tags": ["pdf", "灰", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "黑体", "font_size": 74, "text_color": "#64748B", "opacity": 32, "rotation": -42, "stroke_enabled": False, "shadow_enabled": False}},
            {"id": "pdf_tile_light", "name": "轻薄浅灰跨页砖墙", "tags": ["pdf", "平铺", "浅灰"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 36, "text_color": "#94A3B8", "opacity": 34, "rotation": -28, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 140, "tile_spacing_y": 120, "tile_stagger": True}},
            {"id": "pdf_red_diag", "name": "办公文档朱红警示印", "tags": ["红", "单点", "居中", "office"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "微软雅黑 粗体", "font_size": 64, "text_color": "#EF4444", "opacity": 42, "rotation": -35, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "doc_header_br", "name": "页眉右上精简标示", "tags": ["单点", "右上", "页眉"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "Arial", "font_size": 24, "text_color": "#475569", "opacity": 72, "rotation": 0, "stroke_enabled": False, "shadow_enabled": False, "margin_x_percent": 4.0, "margin_y_percent": 2.8}},
            {"id": "doc_footer_bl", "name": "页脚左下规范版权", "tags": ["单点", "左下", "页脚"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "微软雅黑", "font_size": 24, "text_color": "#475569", "opacity": 74, "rotation": 0, "stroke_enabled": False, "shadow_enabled": False, "margin_x_percent": 4.0, "margin_y_percent": 2.8}},
            {"id": "blue_office_tile", "name": "商务蓝平铺办公网纹", "tags": ["蓝", "平铺", "商务"], "cfg": {"layout_mode": "tiled", "font_name": "Segoe UI", "font_size": 34, "text_color": "#2563EB", "opacity": 32, "rotation": -25, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 130, "tile_spacing_y": 110, "tile_stagger": True}},
            {"id": "ppt_corner", "name": "幻灯片右下角落款", "tags": ["ppt", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "微软雅黑", "font_size": 26, "text_color": "#334155", "opacity": 76, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 3.5, "margin_y_percent": 3.0}},
            {"id": "xl_grid_fade", "name": "表格不挡字超淡平铺", "tags": ["excel", "平铺", "超淡"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 32, "text_color": "#64748B", "opacity": 24, "rotation": -22, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 150, "tile_spacing_y": 125, "tile_stagger": True}},
        ],
    },
    "photography": {
        "themes": [
            {"id": "photo_year", "title": "© 2026 Photography", "text": "© 2026 Photography", "tags": ["摄影", "年份", "英文"]},
            {"id": "raw_shoot", "title": "SHOT BY PHOTOGRAPHER", "text": "PHOTOGRAPHED BY @STUDIO", "tags": ["摄影", "shoot", "英文"]},
            {"id": "film_35mm", "title": "35mm 胶片实拍", "text": "KODAK 35MM · FILM ARCHIVE", "tags": ["胶片", "35mm", "摄影"]},
            {"id": "portrait_s", "title": "人像摄影工作室", "text": "PORTRAIT STUDIO · © 版权保留", "tags": ["人像", "摄影", "工作室"]},
            {"id": "landscape_lens", "title": "风光行摄记录", "text": "LANDSCAPE EDITION · 光影纪行", "tags": ["风光", "摄影", "旅行"]},
            {"id": "wedding_day", "title": "婚礼纪实跟拍", "text": "THE WEDDING DAY · 珍藏影像", "tags": ["婚礼", "纪实", "浪漫"]},
            {"id": "leica_tone", "title": "光影视觉画廊", "text": "LIGHT & SHADOW GALLERY", "tags": ["画廊", "光影"]},
            {"id": "raw_preview", "title": "毛片未精修样图", "text": "RAW SAMPLE · 原片选片版", "tags": ["选片", "毛片", "raw"]},
            {"id": "street_snap", "title": "街头扫街纪实", "text": "STREET JOURNAL // 2026", "tags": ["街拍", "纪实"]},
            {"id": "darkroom_print", "title": "暗房限量版画印章", "text": "LIMITED EDITION PRINT", "tags": ["版画", "暗房", "限量"]},
            {"id": "exhibition_piece", "title": "摄影展展陈样张", "text": "EXHIBITION WORK · 禁止翻拍", "tags": ["展览", "展陈"]},
            {"id": "arch_photo", "title": "建筑空间摄影", "text": "ARCHITECTURAL PHOTOGRAPHY", "tags": ["建筑", "空间", "摄影"]},
            {"id": "studio_look", "title": "棚拍定妆样片", "text": "STUDIO LOOKBOOK · © 2026", "tags": ["棚拍", "定妆"]},
            {"id": "visual_poet", "title": "双行摄影铭牌", "text": "VISUAL ARCHIVE\nAll Rights Reserved © 2026", "tags": ["铭牌", "双行", "摄影"]},
            {"id": "night_city", "title": "城市夜景航拍", "text": "AERIAL CITYSCAPE · 航拍版权", "tags": ["航拍", "夜景", "城市"]},
            {"id": "macro_nature", "title": "生态微距摄影", "text": "MACRO & NATURE · 生态记录", "tags": ["生态", "微距"]},
        ],
        "styles": [
            {"id": "classic_br", "name": "右下角经典电影级白字", "tags": ["单点", "右下", "白", "阴影"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "Georgia", "font_size": 32, "text_color": "#FFFFFF", "opacity": 84, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "gold_serif_bc", "name": "底部居中香槟金衬线", "tags": ["单点", "底部", "金", "居中"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "Georgia", "font_size": 30, "text_color": "#FDE68A", "opacity": 88, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_y_percent": 3.2}},
            {"id": "film_amber_br", "name": "胶片暖琥珀日期印记", "tags": ["单点", "右下", "橙", "胶片"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "Monospace", "font_size": 28, "text_color": "#F59E0B", "opacity": 86, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.0, "margin_y_percent": 3.5}},
            {"id": "corner_bl", "name": "左下角极简白字署名", "tags": ["单点", "左下", "白"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "PingFang SC", "font_size": 26, "text_color": "#F8FAFC", "opacity": 82, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.8, "margin_y_percent": 3.5}},
            {"id": "top_left_mono", "name": "左上角画廊索引标签", "tags": ["单点", "左上", "等宽"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "Monospace", "font_size": 24, "text_color": "#E2E8F0", "opacity": 76, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "center_proof", "name": "选片居中柔透样片印", "tags": ["单点", "居中", "样片"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "Georgia", "font_size": 56, "text_color": "#FFFFFF", "opacity": 44, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 3}},
            {"id": "vertical_side", "name": "右侧边缘 90° 竖排署名", "tags": ["单点", "右中", "竖排", "旋转"], "cfg": {"layout_mode": "single", "anchor": "middle_right", "font_name": "Georgia", "font_size": 26, "text_color": "#FFFFFF", "opacity": 78, "rotation": 90, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 2.5}},
            {"id": "soft_tile_proof", "name": "交付样片轻量防盗平铺", "tags": ["平铺", "轻薄", "白"], "cfg": {"layout_mode": "tiled", "font_name": "Segoe UI", "font_size": 30, "text_color": "#FFFFFF", "opacity": 32, "rotation": -20, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 1, "tile_spacing_x": 160, "tile_spacing_y": 140, "tile_stagger": True}},
        ],
    },
    "original_art": {
        "themes": [
            {"id": "oc_no_edit", "title": "禁二改 / 禁商用 / 禁AI", "text": "禁止二改 · 禁止喂AI · 仅限约稿展示", "tags": ["原创", "设圈", "禁二改", "ai"]},
            {"id": "oc_commission", "title": "约稿成图展示专用", "text": "COMMISSION WORK · 私稿请勿自印", "tags": ["约稿", "私稿", "设圈"]},
            {"id": "oc_adopt", "title": "OC 设定归属权印记", "text": "OC OWNED BY CREATOR · 禁偷设", "tags": ["oc", "偷设", "原创"]},
            {"id": "wip_sketch", "title": "WIP 过程草稿预览", "text": "WIP DRAFT · 草图进度未完稿", "tags": ["草图", "过程稿", "wip"]},
            {"id": "fanart_only", "title": "同人创作 · 禁盈利转售", "text": "FANART · 禁止无断转卖/盗印", "tags": ["同人", "盗印"]},
            {"id": "artist_sign", "title": "画师个人艺术签名", "text": "Art by Artist · 禁抹水印", "tags": ["画师", "签名"]},
            {"id": "do_not_repost_art", "title": "Do Not Repost / 禁无断转载", "text": "DO NOT REPOST WITHOUT PERMISSION", "tags": ["无断", "转载", "英文"]},
            {"id": "chibi_cute", "title": "Q版 / 头像稿保护", "text": "私稿头像 · 非约稿人严禁使用", "tags": ["头像", "q版", "私稿"]},
            {"id": "live2d_model", "title": "Live2D 立绘拆分预览", "text": "LIVE2D PREVIEW · 模型资产保护", "tags": ["live2d", "立绘"]},
            {"id": "wallpaper_lock", "title": "壁纸/插图低损防护", "text": "© 原创插画 · 仅供欣赏禁搬运", "tags": ["插画", "壁纸"]},
            {"id": "doujin_cover", "title": "志/刊封面样稿防盗", "text": "COVER SAMPLE · 未公开印刷样图", "tags": ["封面", "刊物"]},
            {"id": "brush_sample", "title": "笔刷 / 配色参考表", "text": "PALETTE & SHEET · 禁盗卖素材", "tags": ["色卡", "设定表"]},
            {"id": "dual_poetic_oc", "title": "双语浪漫原创防盗签", "text": "初雪犹见 · 原创私稿\nNO AI TRAINING / NO EDIT", "tags": ["双语", "浪漫", "ai"]},
            {"id": "pixel_sprite", "title": "像素立绘 / 模组素材", "text": "SPRITE ASSET · 禁止二传二改", "tags": ["像素", "素材"]},
        ],
        "styles": [
            {"id": "frosted_white", "name": "冰雪柔光通透平铺", "tags": ["平铺", "柔光", "白", "冰雪"], "cfg": {"layout_mode": "tiled", "font_name": "宋体", "font_size": 34, "text_color": "#F8FAFC", "opacity": 44, "rotation": -18, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#1E293B", "shadow_enabled": True, "shadow_offset": 2, "shadow_color": "#BAE6FD", "tile_spacing_x": 125, "tile_spacing_y": 110, "tile_stagger": True}},
            {"id": "sakura_pink", "name": "樱花粉柔美艺术平铺", "tags": ["粉", "樱花", "平铺", "柔美"], "cfg": {"layout_mode": "tiled", "font_name": "楷体", "font_size": 36, "text_color": "#F472B6", "opacity": 48, "rotation": -20, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": True, "shadow_offset": 2, "shadow_color": "#1E293B", "tile_spacing_x": 130, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "lavender_art", "name": "梦幻香芋紫精细防AI纹", "tags": ["紫", "平铺", "防ai"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 30, "text_color": "#C4B5FD", "opacity": 46, "rotation": -32, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": False, "tile_spacing_x": 95, "tile_spacing_y": 90, "tile_stagger": True}},
            {"id": "sky_glow", "name": "天青星光边缘避让风", "tags": ["蓝", "单点", "顶部", "避让"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "宋体", "font_size": 32, "text_color": "#38BDF8", "opacity": 82, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "bottom_title", "name": "底部画集主标题居中", "tags": ["单点", "底部", "居中", "标题"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "宋体", "font_size": 38, "text_color": "#FFFFFF", "opacity": 86, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#1E293B", "shadow_enabled": True, "shadow_offset": 3, "margin_y_percent": 4.0}},
            {"id": "dark_ink_tile", "name": "深墨防亮底细密网纹", "tags": ["黑", "深色", "亮底", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 32, "text_color": "#1E293B", "opacity": 36, "rotation": 22, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 115, "tile_spacing_y": 100, "tile_stagger": True}},
            {"id": "crimson_warn", "name": "盗印警告醒目红底斜印", "tags": ["红", "警告", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "微软雅黑 粗体", "font_size": 46, "text_color": "#EF4444", "opacity": 54, "rotation": -15, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "corner_br_sign", "name": "右下角画师亲签落款", "tags": ["单点", "右下", "签名"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "楷体", "font_size": 34, "text_color": "#0F172A", "opacity": 84, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": True, "shadow_offset": 1, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
        ],
    },
    "social_media": {
        "themes": [
            {"id": "bili_up", "title": "B站专栏 / UP主专供", "text": "@创作号 · 禁止二剪盗发", "tags": ["b站", "up主", "视频", "自媒体"]},
            {"id": "xhs_note", "title": "图文笔记防搬运", "text": "@笔记号 · 谢绝无断洗稿", "tags": ["笔记", "图文", "自媒体"]},
            {"id": "youtube_hd", "title": "YouTube 频道水印", "text": "CHANNEL @CREATOR · HD", "tags": ["youtube", "频道", "视频"]},
            {"id": "wechat_oa", "title": "公众号长图专享", "text": "公众号原创专栏 · 欢迎合规转载", "tags": ["公众号", "长图", "专栏"]},
            {"id": "podcast_cover", "title": "播客封面视觉标示", "text": "PODCAST ORIGINAL · 声影志", "tags": ["播客", "封面"]},
            {"id": "tutorial_step", "title": "步骤截图教案水印", "text": "教程示例截图 · @教学专栏", "tags": ["教程", "截图", "教案"]},
            {"id": "short_video", "title": "竖屏短视频角标", "text": "@SHORT_CLIP · 原创实拍", "tags": ["短视频", "竖屏", "角标"]},
            {"id": "wallpaper_share", "title": "壁纸号精选分享", "text": "关注主页领无水印原图", "tags": ["壁纸", "关注"]},
            {"id": "tech_review", "title": "科技评测实测图", "text": "TECH LAB 实测样张 · 禁止盗用", "tags": ["科技", "评测", "实测"]},
            {"id": "food_vlog", "title": "探店食记原创实拍", "text": "DAILY FOOD LOG · @吃货志", "tags": ["探店", "美食", "实拍"]},
            {"id": "fitness_guide", "title": "运动干货图解水印", "text": "@FIT_STUDIO · 原创训练图解", "tags": ["运动", "图解", "干货"]},
            {"id": "unboxing_real", "title": "实拍开箱细节记录", "text": "REAL CAPTURE · 100% 实拍图", "tags": ["实拍", "开箱", "细节"]},
            {"id": "newsletter_art", "title": "周刊 /通讯配图", "text": "WEEKLY ISSUE #42 · @AUTHOR", "tags": ["周刊", "配图"]},
            {"id": "live_replay", "title": "直播回放切片水印", "text": "LIVE HIGHLIGHT · 官方授权切片", "tags": ["直播", "切片", "视频"]},
        ],
        "styles": [
            {"id": "tr_badge", "name": "右上角视频台标风", "tags": ["单点", "右上", "视频", "角标"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "微软雅黑 粗体", "font_size": 30, "text_color": "#FFFFFF", "opacity": 78, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "tl_badge", "name": "左上角蓝白高亮角标", "tags": ["单点", "左上", "蓝"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "微软雅黑 粗体", "font_size": 30, "text_color": "#60A5FA", "opacity": 86, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "br_sub", "name": "右下角醒目自媒体签名", "tags": ["单点", "右下", "签名"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "微软雅黑", "font_size": 32, "text_color": "#FDE047", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#111827", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.8, "margin_y_percent": 3.8}},
            {"id": "bc_bar", "name": "底部居中频道防盗条", "tags": ["单点", "底部", "居中"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "PingFang SC", "font_size": 28, "text_color": "#FFFFFF", "opacity": 84, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#000000", "shadow_enabled": False, "margin_y_percent": 3.2}},
            {"id": "center_avoid_sub", "name": "偏下居中避字幕位置", "tags": ["单点", "居中", "偏移"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "微软雅黑", "font_size": 26, "text_color": "#FFFFFF", "opacity": 65, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#000000", "shadow_enabled": True, "shadow_offset": 2, "margin_y_percent": 12.0}},
            {"id": "social_tile", "name": "账号全图斜向防洗稿平铺", "tags": ["平铺", "防洗稿", "斜向"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑", "font_size": 34, "text_color": "#FFFFFF", "opacity": 38, "rotation": -22, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": False, "tile_spacing_x": 145, "tile_spacing_y": 125, "tile_stagger": True}},
            {"id": "coral_vibrant", "name": "活力珊瑚橙角标", "tags": ["橙", "红", "单点", "右上"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "微软雅黑 粗体", "font_size": 32, "text_color": "#FB7185", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "mint_badge", "name": "薄荷青清新标识", "tags": ["绿", "青", "单点", "左下"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "微软雅黑 粗体", "font_size": 30, "text_color": "#34D399", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": False, "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
        ],
    },
    "stamp_seal": {
        "themes": [
            {"id": "seal_approved", "title": "【已核准】审定章", "text": "【 已核准 · APPROVED 】", "tags": ["印章", "核准", "审定"]},
            {"id": "seal_verified", "title": "【已查验】真伪验证", "text": "【 已查验 · VERIFIED 】", "tags": ["印章", "查验", "验证"]},
            {"id": "seal_original", "title": "【原件】正本印章", "text": "【 原件正本 · ORIGINAL 】", "tags": ["印章", "原件", "正本"]},
            {"id": "seal_copy", "title": "【副本】复印留存章", "text": "【 副本留存 · DUPLICATE 】", "tags": ["印章", "副本"]},
            {"id": "seal_void", "title": "【已作废】注销章", "text": "【 已作废 · VOID 】", "tags": ["印章", "作废", "红"]},
            {"id": "seal_expired", "title": "【已过期】失效提示章", "text": "【 已过期 · EXPIRED 】", "tags": ["印章", "过期"]},
            {"id": "seal_urgent", "title": "【加急】优先件印章", "text": "【 加急件 · URGENT 】", "tags": ["印章", "加急"]},
            {"id": "seal_paid", "title": "【已结清】财务完讫章", "text": "【 已核销结清 · PAID 】", "tags": ["印章", "结清", "财务"]},
            {"id": "seal_pass", "title": "【合格】质检通过章", "text": "【 检验合格 · PASSED 】", "tags": ["印章", "合格", "绿"]},
            {"id": "seal_secret", "title": "【秘】内部专印", "text": "【 内部绝密 · SECRET 】", "tags": ["印章", "机密"]},
            {"id": "seal_studio", "title": "【初雪制】私人落款印", "text": "【 匠心手作 · 原创印记 】", "tags": ["印章", "私人", "落款"]},
            {"id": "seal_sample", "title": "【样件】试看版印章", "text": "【 样本预览 · SPECIMEN 】", "tags": ["印章", "样件"]},
        ],
        "styles": [
            {"id": "cinnabar_tr", "name": "朱红印泥右上斜盖", "tags": ["红", "朱红", "印章", "单点", "右上"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "黑体", "font_size": 42, "text_color": "#DC2626", "opacity": 78, "rotation": -14, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.5, "margin_y_percent": 5.0}},
            {"id": "cinnabar_center", "name": "正中朱红霸气盖章", "tags": ["红", "朱红", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "黑体", "font_size": 60, "text_color": "#DC2626", "opacity": 64, "rotation": -18, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "jade_green_br", "name": "翡翠绿审定印章", "tags": ["绿", "印章", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "黑体", "font_size": 38, "text_color": "#059669", "opacity": 80, "rotation": 12, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.5, "margin_y_percent": 4.5}},
            {"id": "cobalt_blue_stamp", "name": "公章钴蓝正式戳记", "tags": ["蓝", "公章", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "宋体", "font_size": 52, "text_color": "#1D4ED8", "opacity": 62, "rotation": -12, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "tile_seal_red", "name": "满版朱红印章平铺", "tags": ["红", "平铺", "印章"], "cfg": {"layout_mode": "tiled", "font_name": "黑体", "font_size": 34, "text_color": "#DC2626", "opacity": 38, "rotation": -22, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 130, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "ink_black_br", "name": "墨黑篆刻右下印章", "tags": ["黑", "篆刻", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "宋体", "font_size": 36, "text_color": "#111827", "opacity": 78, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.0, "margin_y_percent": 4.0}},
            {"id": "gold_foil_tr", "name": "烫金典藏印记", "tags": ["金", "烫金", "单点", "右上"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "宋体", "font_size": 36, "text_color": "#D97706", "opacity": 84, "rotation": -8, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#1E293B", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.5, "margin_y_percent": 4.5}},
            {"id": "tl_small_red", "name": "左上角红戳微记", "tags": ["红", "单点", "左上"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "黑体", "font_size": 30, "text_color": "#DC2626", "opacity": 82, "rotation": 10, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.0, "margin_y_percent": 4.0}},
        ],
    },
    "calligraphy": {
        "themes": [
            {"id": "poet_snow", "title": "初雪犹见诗意落款", "text": "初雪犹见 · 岁月清欢", "tags": ["国风", "诗词", "初雪"]},
            {"id": "poet_moon", "title": "清风明月题跋", "text": "山高月小 · 清风徐来", "tags": ["国风", "明月", "题跋"]},
            {"id": "poet_mountain", "title": "千里江山写意", "text": "青绿千里 · 江山如画", "tags": ["国风", "江山", "水墨"]},
            {"id": "poet_tea", "title": "茶禅一味雅集", "text": "半盏清茶 · 浮生偷闲", "tags": ["茶道", "禅意", "文艺"]},
            {"id": "poet_bamboo", "title": "松竹梅岁寒三友", "text": "竹影清风 · 岁寒知音", "tags": ["竹", "文艺", "国风"]},
            {"id": "poet_cloud", "title": "闲看云卷云舒", "text": "行到水穷 · 坐看云起", "tags": ["云", "古风", "文艺"]},
            {"id": "poet_ink", "title": "墨韵丹青手作", "text": "丹青留痕 · 墨香传神", "tags": ["水墨", "丹青", "书画"]},
            {"id": "poet_spring", "title": "二十四节气雅韵", "text": "春和景明 · 万物向荣", "tags": ["节气", "春天", "雅致"]},
            {"id": "poet_lotus", "title": "荷塘月色韵味", "text": "清荷出尘 · 暗香浮动", "tags": ["莲花", "荷花", "古风"]},
            {"id": "poet_seal_ver", "title": "竖版题签体例", "text": "岁\n在\n丙\n午", "tags": ["竖版", "题签", "书法"]},
            {"id": "poet_hanfu", "title": "汉服国风摄影专属", "text": "锦瑟华年 · 国风雅拍", "tags": ["汉服", "古风", "摄影"]},
            {"id": "poet_night", "title": "江南烟雨梦华录", "text": "烟雨江南 · 枕水而眠", "tags": ["江南", "烟雨", "诗意"]},
        ],
        "styles": [
            {"id": "song_white_bc", "name": "底部宋体白字雅致居中的", "tags": ["宋体", "白", "单点", "底部"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "宋体", "font_size": 40, "text_color": "#FFFFFF", "opacity": 86, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#1E293B", "shadow_enabled": True, "shadow_offset": 3, "margin_y_percent": 4.2}},
            {"id": "kai_ink_tl", "name": "左上楷体水墨题跋", "tags": ["楷体", "水墨", "单点", "左上"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "楷体", "font_size": 36, "text_color": "#1E293B", "opacity": 82, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.5, "margin_y_percent": 4.5}},
            {"id": "fangsong_gold", "name": "右侧仿宋流金雅印", "tags": ["仿宋", "金", "单点", "右中"], "cfg": {"layout_mode": "single", "anchor": "middle_right", "font_name": "仿宋", "font_size": 34, "text_color": "#FDE68A", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.0}},
            {"id": "kai_br_red", "name": "右下朱砂楷书落款", "tags": ["红", "楷体", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "楷体", "font_size": 36, "text_color": "#B91C1C", "opacity": 84, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.5, "margin_y_percent": 4.5}},
            {"id": "song_mist_tile", "name": "宋词淡雾斜向平铺", "tags": ["宋体", "平铺", "淡雅"], "cfg": {"layout_mode": "tiled", "font_name": "宋体", "font_size": 32, "text_color": "#E2E8F0", "opacity": 38, "rotation": -18, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": False, "tile_spacing_x": 145, "tile_spacing_y": 125, "tile_stagger": True}},
            {"id": "jade_poem_tr", "name": "青瓷玉色右上题句", "tags": ["青", "绿", "单点", "右上"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "宋体", "font_size": 34, "text_color": "#6EE7B7", "opacity": 86, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.5, "margin_y_percent": 4.5}},
            {"id": "center_zen", "name": "画心大号空灵题字", "tags": ["单点", "居中", "宋体"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "楷体", "font_size": 66, "text_color": "#FFFFFF", "opacity": 54, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#1E293B", "shadow_enabled": True, "shadow_offset": 3}},
            {"id": "dark_bl_verse", "name": "墨竹左下雅签", "tags": ["黑", "仿宋", "单点", "左下"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "仿宋", "font_size": 34, "text_color": "#0F172A", "opacity": 80, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 4.5, "margin_y_percent": 4.5}},
        ],
    },
    "minimal": {
        "themes": [
            {"id": "min_c", "title": "© 极简版权符号", "text": "© 2026 Studio", "tags": ["极简", "版权"]},
            {"id": "min_orig", "title": "ORIGINAL 原创", "text": "ORIGINAL · 2026", "tags": ["极简", "英文", "原创"]},
            {"id": "min_arch", "title": "ARCHIVE 01", "text": "ARCHIVE // 01", "tags": ["极简", "档案"]},
            {"id": "min_priv", "title": "PRIVATE COPY", "text": "PRIVATE COPY", "tags": ["极简", "私密"]},
            {"id": "min_no_rep", "title": "DO NOT COPY", "text": "DO NOT COPY", "tags": ["极简", "禁复制"]},
            {"id": "min_dot_wm", "title": "微小点阵归属标", "text": "· BY CREATOR ·", "tags": ["极简", "微小"]},
            {"id": "min_raw_file", "title": "RAW / EDIT 标记", "text": "UNEDITED · RAW", "tags": ["极简", "raw"]},
            {"id": "min_clean_cn", "title": "纯白清淡四字标", "text": "仅供浏览", "tags": ["极简", "四字"]},
            {"id": "min_year_tag", "title": "极细年份标识", "text": "MMXXVI · VERIFIED", "tags": ["极简", "年份"]},
            {"id": "min_handle", "title": "@handle 极简角标", "text": "@studio.minimal", "tags": ["极简", "角标"]},
            {"id": "min_preview_only", "title": "PREVIEW ONLY", "text": "PREVIEW ONLY", "tags": ["极简", "预览"]},
            {"id": "min_verified", "title": "AUTH #001", "text": "AUTH #001", "tags": ["极简", "编号"]},
        ],
        "styles": [
            {"id": "micro_br", "name": "右下角 20px 超小留白", "tags": ["单点", "右下", "超小", "极简"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "Segoe UI", "font_size": 20, "text_color": "#FFFFFF", "opacity": 65, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 1, "margin_x_percent": 3.0, "margin_y_percent": 2.8}},
            {"id": "ghost_tile", "name": "18% 隐形防盗微底纹", "tags": ["平铺", "隐形", "超淡", "极简"], "cfg": {"layout_mode": "tiled", "font_name": "Arial", "font_size": 24, "text_color": "#FFFFFF", "opacity": 18, "rotation": -25, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 150, "tile_spacing_y": 130, "tile_stagger": True}},
            {"id": "ghost_dark_tile", "name": "浅底专用 16% 暗纹", "tags": ["平铺", "浅底", "隐形", "黑"], "cfg": {"layout_mode": "tiled", "font_name": "PingFang SC", "font_size": 24, "text_color": "#0F172A", "opacity": 16, "rotation": -25, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 150, "tile_spacing_y": 130, "tile_stagger": True}},
            {"id": "bc_airy", "name": "底部居中空气感小字", "tags": ["单点", "底部", "极简"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "PingFang SC", "font_size": 22, "text_color": "#F8FAFC", "opacity": 60, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 1, "margin_y_percent": 2.5}},
            {"id": "tc_clean", "name": "顶部居中无描边微标", "tags": ["单点", "顶部", "极简"], "cfg": {"layout_mode": "single", "anchor": "top_center", "font_name": "Arial", "font_size": 22, "text_color": "#E2E8F0", "opacity": 62, "rotation": 0, "stroke_enabled": False, "shadow_enabled": False, "margin_y_percent": 2.5}},
            {"id": "bl_mono", "name": "左下角极简等宽编号", "tags": ["单点", "左下", "等宽"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "Monospace", "font_size": 20, "text_color": "#FFFFFF", "opacity": 68, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 1, "margin_x_percent": 3.0, "margin_y_percent": 2.8}},
            {"id": "center_soft", "name": "画面中心 22% 呼吸感大字", "tags": ["单点", "居中", "淡雅"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "Arial", "font_size": 52, "text_color": "#FFFFFF", "opacity": 22, "rotation": 0, "stroke_enabled": False, "shadow_enabled": False}},
            {"id": "sparse_silver", "name": "银灰极稀防篡改标", "tags": ["平铺", "银灰", "稀疏"], "cfg": {"layout_mode": "tiled", "font_name": "Segoe UI", "font_size": 26, "text_color": "#CBD5E1", "opacity": 30, "rotation": -15, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 200, "tile_spacing_y": 170, "tile_stagger": True}},
        ],
    },
    "neon_cyber": {
        "themes": [
            {"id": "cyber_2077", "title": "CYBER ARCHIVE // 2077", "text": "CYBER // ARCHIVE 2026", "tags": ["赛博", "霓虹", "科技"]},
            {"id": "neon_sys", "title": "SYSTEM PROTECTED", "text": "[ SYSTEM :: PROTECTED ]", "tags": ["系统", "赛博", "代码"]},
            {"id": "ai_deny", "title": "ANTI-SCRAPER 护盾", "text": "/// NO SCRAPE · NO AI ///", "tags": ["赛博", "反爬", "防ai"]},
            {"id": "night_wave", "title": "SYNTHWAVE 合成器", "text": "NIGHTWAVE EDITION", "tags": ["复古未来", "合成波"]},
            {"id": "matrix_node", "title": "NODE #09 验证节点", "text": "SECURED NODE #09 // OK", "tags": ["节点", "代码", "等宽"]},
            {"id": "glitch_art", "title": "GLITCH 视觉实验", "text": "VISUAL LAB // GLITCH", "tags": ["故障风", "视觉", "实验"]},
            {"id": "esports_team", "title": "电竞战绩 / 俱乐部图", "text": "ESPORTS PRO STUDIO", "tags": ["电竞", "潮流", "海报"]},
            {"id": "render_3d", "title": "3D CG 渲染样片", "text": "CG RENDER // WIP 4K", "tags": ["3d", "cg", "渲染"]},
            {"id": "vapor_dream", "title": "VAPORWAVE 蒸汽波", "text": "ＤＲＥＡＭ · 梦境视觉", "tags": ["蒸汽波", "全角", "潮流"]},
            {"id": "holo_pass", "title": "全息通行密钥", "text": "HOLO PASS · VERIFIED", "tags": ["全息", "未来"]},
            {"id": "code_copyright", "title": "// COPYRIGHT NOTICE", "text": "// COPYRIGHT (c) 2026", "tags": ["代码", "注释"]},
            {"id": "cyber_street", "title": "赛博机能潮流厂牌", "text": "TECHWEAR // STUDIO", "tags": ["机能", "潮流"]},
        ],
        "styles": [
            {"id": "cyan_glow_br", "name": "电光青霓虹右下标", "tags": ["青", "蓝", "霓虹", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "Monospace", "font_size": 30, "text_color": "#22D3EE", "opacity": 90, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 3, "shadow_color": "#06B6D4", "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "magenta_neon_tile", "name": "品红电光赛博平铺", "tags": ["粉", "紫", "霓虹", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "Monospace", "font_size": 32, "text_color": "#EC4899", "opacity": 54, "rotation": -25, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#090D16", "shadow_enabled": True, "shadow_offset": 3, "shadow_color": "#A855F7", "tile_spacing_x": 140, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "acid_lime", "name": "酸性荧光绿街头风格", "tags": ["绿", "荧光", "单点", "左上"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "黑体", "font_size": 36, "text_color": "#A3E635", "opacity": 92, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#090D16", "shadow_enabled": True, "shadow_offset": 3, "shadow_color": "#16A34A", "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "cyber_yellow", "name": "赛博高饱和警戒黄", "tags": ["黄", "赛博", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "微软雅黑 粗体", "font_size": 34, "text_color": "#FACC15", "opacity": 52, "rotation": -30, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#000000", "shadow_enabled": False, "tile_spacing_x": 135, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "violet_center", "name": "电光紫正中科幻巨标", "tags": ["紫", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "Monospace", "font_size": 52, "text_color": "#C084FC", "opacity": 72, "rotation": -14, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 4, "shadow_color": "#7E22CE"}},
            {"id": "cyan_tile", "name": "全屏赛博青斜纹", "tags": ["青", "平铺", "斜向"], "cfg": {"layout_mode": "tiled", "font_name": "Monospace", "font_size": 30, "text_color": "#38BDF8", "opacity": 46, "rotation": -25, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#020617", "shadow_enabled": True, "shadow_offset": 2, "shadow_color": "#0284C7", "tile_spacing_x": 135, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "laser_red_tr", "name": "激光红警戒右上角", "tags": ["红", "单点", "右上"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "Monospace", "font_size": 28, "text_color": "#FB7185", "opacity": 90, "rotation": 0, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#0F172A", "shadow_enabled": True, "shadow_offset": 2, "shadow_color": "#E11D48", "margin_x_percent": 3.5, "margin_y_percent": 3.5}},
            {"id": "mono_bc_hud", "name": "底部 HUD 监控栏风", "tags": ["青", "单点", "底部"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "Monospace", "font_size": 24, "text_color": "#67E8F9", "opacity": 86, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0F172A", "shadow_enabled": False, "margin_y_percent": 3.0}},
        ],
    },
    "design_eng": {
        "themes": [
            {"id": "ui_wireframe", "title": "UI PROTOTYPE V1.0", "text": "UI DESIGN DRAFT · V1.0", "tags": ["ui", "原型", "设计"]},
            {"id": "proposal_wip", "title": "提案初稿请勿实施", "text": "设计提案初稿 · 仅供讨论评审", "tags": ["提案", "初稿", "设计"]},
            {"id": "final_approve", "title": "FINAL APPROVED 定稿", "text": "FINAL APPROVED · 终稿确认", "tags": ["定稿", "终稿", "设计"]},
            {"id": "cad_blueprint", "title": "CAD 施工图参考版", "text": "施工参考图 · 不作为竣工依据", "tags": ["工程", "cad", "图纸", "施工"]},
            {"id": "arch_plan", "title": "建筑规划方案图", "text": "概念规划方案 · 版权归设计院", "tags": ["建筑", "规划", "方案"]},
            {"id": "interior_3d", "title": "室内效果图交付样图", "text": "效果示意图 · 最终以实景为准", "tags": ["室内", "效果图"]},
            {"id": "brand_vi", "title": "品牌 VI 视觉规范", "text": "BRAND GUIDELINES · 内部设计标准", "tags": ["vi", "品牌", "规范"]},
            {"id": "poster_mock", "title": "视觉海报打样稿", "text": "PRINT PROOF · 印前校对稿", "tags": ["海报", "印刷", "打样"]},
            {"id": "industrial_3d", "title": "工业外观结构图", "text": "INDUSTRIAL DESIGN · 保密结构", "tags": ["工业", "结构", "图纸"]},
            {"id": "sys_arch", "title": "系统架构设计图", "text": "ARCHITECTURE DIAGRAM · INTERNAL", "tags": ["架构", "系统", "技术"]},
            {"id": "do_not_build", "title": "仅供演示 · 请勿施工", "text": "NOT FOR CONSTRUCTION · 禁用于施工", "tags": ["施工", "工程", "警告"]},
            {"id": "figma_spec", "title": "设计规范交付版", "text": "DESIGN SPEC // HANDOFF 2026", "tags": ["规范", "交付", "ui"]},
        ],
        "styles": [
            {"id": "blueprint_blue", "name": "工程蓝图专业斜向平铺", "tags": ["蓝", "工程", "图纸", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "Monospace", "font_size": 32, "text_color": "#1D4ED8", "opacity": 38, "rotation": -25, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "tile_spacing_x": 135, "tile_spacing_y": 115, "tile_stagger": True}},
            {"id": "eng_orange_warn", "name": "施工警告安全橙", "tags": ["橙", "工程", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "黑体", "font_size": 52, "text_color": "#EA580C", "opacity": 54, "rotation": -22, "stroke_enabled": True, "stroke_width": 2, "stroke_color": "#FFFFFF", "shadow_enabled": False}},
            {"id": "ui_grid_gray", "name": "UI 线框中灰平铺", "tags": ["灰", "ui", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "Segoe UI", "font_size": 30, "text_color": "#64748B", "opacity": 34, "rotation": -25, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 140, "tile_spacing_y": 120, "tile_stagger": True}},
            {"id": "spec_tr_badge", "name": "右上角版本号小标", "tags": ["单点", "右上", "等宽"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "Monospace", "font_size": 24, "text_color": "#0F172A", "opacity": 80, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 3.5, "margin_y_percent": 3.0}},
            {"id": "approved_teal_br", "name": "右下角建筑师青绿签", "tags": ["青", "绿", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "微软雅黑", "font_size": 28, "text_color": "#0D9488", "opacity": 84, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 3.5, "margin_y_percent": 3.2}},
            {"id": "white_dark_canvas", "name": "深蓝图白线风适配", "tags": ["白", "图纸", "平铺"], "cfg": {"layout_mode": "tiled", "font_name": "Monospace", "font_size": 32, "text_color": "#F8FAFC", "opacity": 40, "rotation": -25, "stroke_enabled": False, "shadow_enabled": False, "tile_spacing_x": 140, "tile_spacing_y": 120, "tile_stagger": True}},
            {"id": "center_spec_big", "name": "正中定稿灰色大印", "tags": ["灰", "单点", "居中"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "Arial", "font_size": 62, "text_color": "#475569", "opacity": 36, "rotation": -30, "stroke_enabled": False, "shadow_enabled": False}},
            {"id": "bl_project_tag", "name": "左下角工程编号栏", "tags": ["单点", "左下", "编号"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "Monospace", "font_size": 24, "text_color": "#334155", "opacity": 82, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#FFFFFF", "shadow_enabled": False, "margin_x_percent": 3.5, "margin_y_percent": 3.0}},
        ],
    },
    "lifestyle": {
        "themes": [
            {"id": "life_travel", "title": "TRAVEL DIARY 旅拍日记", "text": "TRAVEL DIARY · 在路上", "tags": ["旅行", "旅拍", "生活"]},
            {"id": "life_coffee", "title": "COFFEE & MORNING 晨光", "text": "COFFEE & MORNING", "tags": ["咖啡", "日常", "温柔"]},
            {"id": "life_film", "title": "2026 FILM MEMORY", "text": "FILM MEMORY · 定格瞬间", "tags": ["胶片", "记忆", "生活"]},
            {"id": "life_spring", "title": "春日漫游记录", "text": "SPRING WALK · 春日见闻", "tags": ["春日", "漫游", "清新"]},
            {"id": "life_autumn", "title": "秋日落叶手账", "text": "AUTUMN NOTES · 秋色正好", "tags": ["秋天", "手账", "温暖"]},
            {"id": "life_sea", "title": "看海去 · SEA BREEZE", "text": "SEA BREEZE · 听海日记", "tags": ["大海", "夏天", "旅行"]},
            {"id": "life_pet", "title": "毛孩子日常记录", "text": "PAW DIARY · 治愈日常", "tags": ["萌宠", "猫咪", "狗狗", "日常"]},
            {"id": "life_camp", "title": "山野露营记", "text": "CAMPING · 山野清风", "tags": ["露营", "户外", "山野"]},
            {"id": "life_book", "title": "周末阅读时刻", "text": "READING TIME · 慢生活", "tags": ["阅读", "书", "慢生活"]},
            {"id": "life_city", "title": "CITY WALK 城市漫步", "text": "CITY WALK // GOLDEN HOUR", "tags": ["citywalk", "城市", "夕阳"]},
            {"id": "life_home", "title": "居家生活美学", "text": "COZY HOME · 日常碎片", "tags": ["居家", "碎片", "生活"]},
            {"id": "life_sunset", "title": "追一场日落橘子海", "text": "SUNSET CHASER · 日落记录", "tags": ["日落", "橘子海", "浪漫"]},
        ],
        "styles": [
            {"id": "warm_cream_bc", "name": "奶油白底居中衬线印", "tags": ["白", "温柔", "单点", "底部"], "cfg": {"layout_mode": "single", "anchor": "bottom_center", "font_name": "Georgia", "font_size": 32, "text_color": "#FFFBEB", "opacity": 88, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_y_percent": 3.5}},
            {"id": "film_date_orange", "name": "经典复古相机橙色日期", "tags": ["橙", "胶片", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "Monospace", "font_size": 28, "text_color": "#FB923C", "opacity": 90, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.0, "margin_y_percent": 3.8}},
            {"id": "forest_green_bl", "name": "森林系青翠左下题字", "tags": ["绿", "清新", "单点", "左下"], "cfg": {"layout_mode": "single", "anchor": "bottom_left", "font_name": "楷体", "font_size": 32, "text_color": "#A7F3D0", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#064E3B", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.0, "margin_y_percent": 3.8}},
            {"id": "latte_brown_tl", "name": "拿铁暖棕左上日记签", "tags": ["棕", "咖啡", "单点", "左上"], "cfg": {"layout_mode": "single", "anchor": "top_left", "font_name": "宋体", "font_size": 30, "text_color": "#FEF3C7", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#78350F", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.0, "margin_y_percent": 3.8}},
            {"id": "soft_diary_tile", "name": "手账轻薄印章风平铺", "tags": ["平铺", "手账", "轻薄"], "cfg": {"layout_mode": "tiled", "font_name": "PingFang SC", "font_size": 28, "text_color": "#FFFFFF", "opacity": 32, "rotation": -15, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 1, "tile_spacing_x": 165, "tile_spacing_y": 145, "tile_stagger": True}},
            {"id": "rose_sunset_tr", "name": "落日玫瑰粉右上记", "tags": ["粉", "浪漫", "单点", "右上"], "cfg": {"layout_mode": "single", "anchor": "top_right", "font_name": "Georgia", "font_size": 28, "text_color": "#FBCFE8", "opacity": 88, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#831843", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 4.0, "margin_y_percent": 3.8}},
            {"id": "center_film_poster", "name": "居中电影感文艺配文", "tags": ["单点", "居中", "电影感"], "cfg": {"layout_mode": "single", "anchor": "center", "font_name": "宋体", "font_size": 46, "text_color": "#FFFFFF", "opacity": 72, "rotation": 0, "stroke_enabled": False, "shadow_enabled": True, "shadow_offset": 3}},
            {"id": "sea_breeze_br", "name": "海风蓝右下清爽签", "tags": ["蓝", "大海", "单点", "右下"], "cfg": {"layout_mode": "single", "anchor": "bottom_right", "font_name": "PingFang SC", "font_size": 28, "text_color": "#BAE6FD", "opacity": 90, "rotation": 0, "stroke_enabled": True, "stroke_width": 1, "stroke_color": "#0C4A6E", "shadow_enabled": True, "shadow_offset": 2, "margin_x_percent": 3.8, "margin_y_percent": 3.6}},
        ],
    },
}


TEMPLATE_RECIPES: dict[str, Any] = {
    "categories": TEMPLATE_CATEGORIES,
    "specs": _CATEGORY_SPECS,
}


@dataclass(frozen=True, slots=True)
class WatermarkTemplate:
    """Single searchable preset template from the 1,312-template catalog."""

    id: str
    category: str
    category_name: str
    name: str
    tags: tuple[str, ...]
    preview_backdrop: str
    config: WatermarkConfig
    search_text: str


@lru_cache(maxsize=1)
def get_template_categories() -> list[dict[str, Any]]:
    """Return list of categories with precomputed template counts."""
    specs = _CATEGORY_SPECS
    out: list[dict[str, Any]] = []
    for cat in TEMPLATE_CATEGORIES:
        cid = cat["id"]
        spec = specs[cid]
        count = len(spec["themes"]) * len(spec["styles"])
        out.append({**cat, "count": count})
    return out


@lru_cache(maxsize=1)
def get_all_templates() -> list[WatermarkTemplate]:
    """Expand `TEMPLATE_RECIPES` into 1,312 deterministic searchable WatermarkTemplate records."""
    templates: list[WatermarkTemplate] = []
    for cat in TEMPLATE_CATEGORIES:
        cid = cat["id"]
        spec = _CATEGORY_SPECS[cid]
        cat_i18n = cat.get("i18n", {})
        cat_search_bits = [cat["name"], cat["description"], cid] + list(cat_i18n.values())

        for theme in spec["themes"]:
            for style in spec["styles"]:
                tpl_id = f"{cid}__{theme['id']}__{style['id']}"
                name = f"{theme['title']} · {style['name']}"

                merged = dict(style["cfg"])
                merged["watermark_type"] = WatermarkType.TEXT.value
                merged["text"] = theme["text"]
                merged.setdefault("proportional_size", True)
                merged.setdefault("line_spacing", 1.25)
                cfg = WatermarkConfig.from_dict(merged)

                all_tags = tuple(dict.fromkeys([*theme.get("tags", []), *style.get("tags", [])]))
                layout_kw = (
                    "tiled 平铺 满版"
                    if cfg.layout_mode == LayoutMode.TILED
                    else f"single 单点 角标 {cfg.anchor.value}"
                )
                search_blob = " ".join(
                    [
                        tpl_id,
                        name,
                        theme["text"],
                        cat["name"],
                        *cat_search_bits,
                        *all_tags,
                        layout_kw,
                        cfg.font_name,
                        cfg.text_color,
                    ]
                ).lower()

                templates.append(
                    WatermarkTemplate(
                        id=tpl_id,
                        category=cid,
                        category_name=cat["name"],
                        name=name,
                        tags=all_tags,
                        preview_backdrop=cat.get("default_backdrop", "photo"),
                        config=cfg,
                        search_text=search_blob,
                    )
                )
    return templates


@lru_cache(maxsize=1)
def _template_index_by_id() -> dict[str, WatermarkTemplate]:
    return {t.id: t for t in get_all_templates()}


def get_template_by_id(tpl_id: str) -> WatermarkTemplate | None:
    """Return a single template by ID or None."""
    return _template_index_by_id().get(tpl_id)


def search_templates(
    query: str = "",
    category: str = "all",
    layout: str = "all",
    favorites: set[str] | None = None,
    only_favorites: bool = False,
) -> list[WatermarkTemplate]:
    """Filter the 1,312-template catalog cleanly with multi-token AND search."""
    tokens = [tok.strip().lower() for tok in (query or "").split() if tok.strip()]
    favs = favorites or set()
    want_fav = only_favorites or category == "__favorites__" or layout == "favorites"

    results: list[WatermarkTemplate] = []
    for tpl in get_all_templates():
        if want_fav and tpl.id not in favs:
            continue
        if category not in ("all", "__favorites__", "") and tpl.category != category:
            continue
        if layout == "tiled" and tpl.config.layout_mode != LayoutMode.TILED:
            continue
        if layout == "single" and tpl.config.layout_mode != LayoutMode.SINGLE:
            continue
        if tokens and not all(tok in tpl.search_text for tok in tokens):
            continue
        results.append(tpl)
    return results


@lru_cache(maxsize=16)
def build_sample_backdrop_pil(kind: str = "photo", size: tuple[int, int] = (480, 320)) -> Image.Image:
    """Generate clean procedural RGBA sample backdrops for live single-image template rendering."""
    w, h = max(120, int(size[0])), max(80, int(size[1]))
    img = Image.new("RGBA", (w, h), (15, 23, 42, 255))
    draw = ImageDraw.Draw(img)

    if kind == "document":
        # Clean light desk surround + crisp A4 sheet with simulated content bars
        draw.rectangle([0, 0, w, h], fill=(226, 232, 240, 255))
        pad_x = max(14, w // 14)
        pad_y = max(10, h // 14)
        draw.rectangle([pad_x, pad_y, w - pad_x, h - pad_y], fill=(255, 255, 255, 255), outline=(203, 213, 225, 255), width=2)
        draw.rectangle([pad_x + 18, pad_y + 18, int(w * 0.56), pad_y + 34], fill=(30, 41, 59, 255))
        draw.line([pad_x + 18, pad_y + 44, w - pad_x - 18, pad_y + 44], fill=(59, 130, 246, 255), width=2)
        y = pad_y + 58
        idx = 0
        while y < h - pad_y - 26:
            line_w = int((w - pad_x * 2 - 36) * (0.94 if idx % 3 else 0.72))
            draw.rectangle([pad_x + 18, y, pad_x + 18 + line_w, y + 7], fill=(148, 163, 184, 210))
            y += 18
            idx += 1
        return img

    if kind == "dark":
        # Deep obsidian studio canvas with subtle cyber grid and neon orbs
        for y in range(h):
            t = y / max(1, h - 1)
            r = int(8 + 14 * t)
            g = int(12 + 12 * t)
            b = int(24 + 26 * t)
            draw.line([0, y, w, y], fill=(r, g, b, 255))
        step = max(24, w // 14)
        for gx in range(0, w, step):
            draw.line([gx, 0, gx, h], fill=(56, 189, 248, 28), width=1)
        for gy in range(0, h, step):
            draw.line([0, gy, w, gy], fill=(168, 85, 247, 24), width=1)
        draw.ellipse([int(w * 0.14), int(h * 0.18), int(w * 0.48), int(h * 0.68)], fill=(14, 165, 233, 45))
        draw.ellipse([int(w * 0.54), int(h * 0.25), int(w * 0.88), int(h * 0.80)], fill=(236, 72, 153, 40))
        return img

    if kind == "art":
        # Soft pastel studio gradient + framed oval focal zone
        for y in range(h):
            t = y / max(1, h - 1)
            r = int(49 + 28 * t)
            g = int(52 + 34 * t)
            b = int(98 + 38 * (1 - t))
            draw.line([0, y, w, y], fill=(r, g, b, 255))
        cx, cy = w // 2, int(h * 0.46)
        rx, ry = int(w * 0.18), int(h * 0.25)
        draw.ellipse([cx - rx, cy - ry, cx + rx, cy + ry], fill=(254, 243, 199, 60), outline=(253, 230, 138, 175), width=2)
        draw.rectangle([14, 14, w - 14, h - 14], outline=(248, 250, 252, 85), width=2)
        return img

    # Default "photo": twilight sky + warm sun + mountain silhouette
    for y in range(h):
        t = y / max(1, h - 1)
        if t < 0.62:
            k = t / 0.62
            r = int(28 + 185 * (k ** 1.7))
            g = int(58 + 90 * k)
            b = int(118 + 20 * (1 - k))
        else:
            k = (t - 0.62) / 0.38
            r = int(38 - 18 * k)
            g = int(52 - 18 * k)
            b = int(84 - 28 * k)
        draw.line([0, y, w, y], fill=(max(0, min(255, r)), max(0, min(255, g)), max(0, min(255, b)), 255))

    sun_r = max(18, min(w, h) // 7)
    sx, sy = int(w * 0.72), int(h * 0.44)
    draw.ellipse([sx - sun_r, sy - sun_r, sx + sun_r, sy + sun_r], fill=(254, 240, 138, 220))
    ridge1 = [(0, int(h * 0.72)), (int(w * 0.24), int(h * 0.50)), (int(w * 0.48), int(h * 0.66)), (int(w * 0.76), int(h * 0.46)), (w, int(h * 0.68)), (w, h), (0, h)]
    draw.polygon(ridge1, fill=(30, 41, 59, 255))
    ridge2 = [(0, int(h * 0.84)), (int(w * 0.34), int(h * 0.64)), (int(w * 0.64), int(h * 0.78)), (w, int(h * 0.66)), (w, h), (0, h)]
    draw.polygon(ridge2, fill=(15, 23, 42, 255))
    return img
