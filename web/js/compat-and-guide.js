/**
 * Browser compatibility diagnostics banner, first-time interactive onboarding guide,
 * self-troubleshooting center, and built-in one-click demo sample generator.
 */

import { applyDomTranslations, getLocale, t } from "./i18n.js";

const ONBOARDING_STORAGE_KEY = "batch_watermark_onboarding_done_v2";
const BANNER_DISMISS_SESSION_KEY = "batch_watermark_compat_banner_dismissed_v1";

const $ = (id) => document.getElementById(id);

/**
 * Inspect real browser capabilities & environment restrictions.
 * Supports optional `mockEnv` override (or `?testCompat=warn|error|wechat`) for QA.
 */
export function detectBrowserCompatibility(mockEnv = null) {
  const ua = (mockEnv?.userAgent ?? navigator.userAgent ?? "").toString();
  const qpMode = (() => {
    try {
      return new URLSearchParams(window.location.search).get("testCompat") || "";
    } catch {
      return "";
    }
  })();

  const isWeChat = mockEnv?.isWeChat ?? /MicroMessenger/i.test(ua);
  const isQQ = mockEnv?.isQQ ?? /\bQQ\/|MQQBrowser/i.test(ua);
  const isInAppWebView =
    mockEnv?.isInAppWebView ?? (isWeChat || isQQ || /Weibo|DingTalk|Aweme|BytedanceWebview/i.test(ua));
  const isIOS =
    mockEnv?.isIOS ?? (/iPhone|iPad|iPod/i.test(ua) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1));
  const isSafari = mockEnv?.isSafari ?? (/Safari/i.test(ua) && !/Chrome|Chromium|Edg|OPR|Firefox|FxiOS|CriOS/i.test(ua));

  // Core HTML5 Canvas + Blob + FileReader
  let hasCanvas2d = false;
  try {
    const c = document.createElement("canvas");
    hasCanvas2d = Boolean(c && typeof c.getContext === "function" && c.getContext("2d"));
  } catch {
    hasCanvas2d = false;
  }
  if (mockEnv && "hasCanvas2d" in mockEnv) hasCanvas2d = Boolean(mockEnv.hasCanvas2d);

  const hasBlobDownload =
    mockEnv && "hasBlobDownload" in mockEnv
      ? Boolean(mockEnv.hasBlobDownload)
      : typeof Blob === "function" && typeof URL !== "undefined" && typeof URL.createObjectURL === "function";

  const hasIndexedDB =
    mockEnv && "hasIndexedDB" in mockEnv ? Boolean(mockEnv.hasIndexedDB) : typeof indexedDB !== "undefined";

  // Video watermarking capability: MediaRecorder + canvas.captureStream + supported MIME
  const hasMediaRecorder =
    mockEnv && "hasMediaRecorder" in mockEnv ? Boolean(mockEnv.hasMediaRecorder) : typeof window.MediaRecorder === "function";
  let hasCaptureStream = false;
  try {
    const c = document.createElement("canvas");
    hasCaptureStream = typeof c.captureStream === "function" || typeof c.mozCaptureStream === "function";
  } catch {
    hasCaptureStream = false;
  }
  if (mockEnv && "hasCaptureStream" in mockEnv) hasCaptureStream = Boolean(mockEnv.hasCaptureStream);

  let hasSupportedVideoMime = false;
  if (hasMediaRecorder) {
    if (typeof window.MediaRecorder.isTypeSupported === "function") {
      hasSupportedVideoMime = [
        "video/mp4;codecs=avc1.42E01E,mp4a.40.2",
        "video/mp4",
        "video/webm;codecs=vp9,opus",
        "video/webm;codecs=vp8,opus",
        "video/webm",
      ].some((m) => {
        try {
          return window.MediaRecorder.isTypeSupported(m);
        } catch {
          return false;
        }
      });
    } else {
      hasSupportedVideoMime = true;
    }
  }
  if (mockEnv && "hasSupportedVideoMime" in mockEnv) hasSupportedVideoMime = Boolean(mockEnv.hasSupportedVideoMime);

  const supportsVideoExport = hasCanvas2d && hasMediaRecorder && hasCaptureStream && hasSupportedVideoMime && !isInAppWebView;
  const supportsDirectDir =
    mockEnv && "supportsDirectDir" in mockEnv ? Boolean(mockEnv.supportsDirectDir) : typeof window.showDirectoryPicker === "function";

  // Legacy desktop Chrome/Firefox version detection
  const chromeMatch = ua.match(/(?:Chrome|Edg)\/(\d+)/);
  const chromeVer = chromeMatch ? Number(chromeMatch[1]) : null;
  const isLegacyBrowser =
    mockEnv?.isLegacyBrowser ?? (chromeVer !== null && chromeVer > 0 && chromeVer < 80);

  // Forced QA simulation via ?testCompat=...
  let severity = "ok"; // "ok" | "warn" | "error"
  const issues = [];
  let bannerText = "";

  if (qpMode === "error" || !hasCanvas2d || !hasBlobDownload) {
    severity = "error";
    bannerText = "当前浏览器缺少核心画布或本地导出能力，建议更换最新版 Chrome / Edge，或直接下载 Windows 独立 EXE 离线使用。";
    issues.push("核心 Canvas 2D 或 Blob 导出 API 不可用");
  } else if (qpMode === "wechat" || isInAppWebView) {
    severity = "warn";
    bannerText = "检测到微信 / App 内置浏览器：批量 ZIP 下载与视频水印可能被拦截，建议点右上角「在默认浏览器打开」或换 Chrome / Edge。";
    issues.push("内置浏览器会限制 ZIP 下载与视频录制");
  } else if (qpMode === "warn" || isLegacyBrowser || !supportsVideoExport) {
    severity = "warn";
    if (isIOS || isSafari) {
      bannerText = "当前 Safari / 移动端浏览器可流畅处理批量图片与创作模式；如需高清视频批量加水印或直写本地目录，建议使用桌面 Chrome / Edge 或 Windows 离线 EXE。";
    } else if (isLegacyBrowser) {
      bannerText = "检测到浏览器版本偏旧，部分视频水印与大批量打包功能可能受限，建议升级 Chrome / Edge 或下载 Windows 独立 EXE。";
    } else {
      bannerText = "当前浏览器暂不支持视频水印录制（MediaRecorder / captureStream），批量图片水印与 ZIP 导出可正常使用；处理视频请换用 Chrome / Edge 或 Windows EXE。";
    }
    issues.push("视频水印录制或部分高阶 API 在当前浏览器受限");
  }

  const checks = [
    {
      id: "line",
      name: "访问线路（阿里云国内专线）",
      status: "ok",
      detail: "主站 watermark.zak-cloud.top 采用阿里云国内专线直连，同时提供 GitHub Pages 备用镜像",
    },
    {
      id: "canvas",
      name: "批量图片加水印与高清导出 (Canvas 2D)",
      status: hasCanvas2d && hasBlobDownload && qpMode !== "error" ? "ok" : "error",
      detail:
        hasCanvas2d && hasBlobDownload && qpMode !== "error"
          ? "完全支持 · 100% 浏览器本地内存渲染，零上传"
          : "当前浏览器不支持 Canvas 2D 或 Blob 下载，请更换 Chrome / Edge",
    },
    {
      id: "zip",
      name: "多图批量打包导出 (UTF-8 ZIP)",
      status: hasBlobDownload && !isInAppWebView && qpMode !== "wechat" && qpMode !== "error" ? "ok" : "warn",
      detail:
        hasBlobDownload && !isInAppWebView && qpMode !== "wechat" && qpMode !== "error"
          ? "完全支持 · 零外部依赖本地打包"
          : "App 内置浏览器可能拦截 ZIP 下载，请切换到系统浏览器（Chrome / Safari / Edge）",
    },
    {
      id: "creative",
      name: "创作模式水印库本机持久存储 (IndexedDB)",
      status: hasIndexedDB ? "ok" : "warn",
      detail: hasIndexedDB
        ? "完全支持 · 图片贴纸与文字水印自动保存在本机，支持 JSON 跨端导出"
        : "当前处于无痕或受限模式，水印库仅在本次会话有效，建议导出 JSON 备份",
    },
    {
      id: "docs",
      name: "多格式扩展引擎 (PDF / Word / PPT / Excel / SVG / GIF 动图 / HEIC)",
      status:
        hasCanvas2d && typeof DecompressionStream === "function"
          ? "ok"
          : "warn",
      detail:
        hasCanvas2d && typeof DecompressionStream === "function"
          ? "已就绪 · 全本机零上传支持 PDF 原生文本保留、Office OOXML 嵌入与 SVG/HEIC/GIF"
          : "当前浏览器缺少 DecompressionStream（Office .docx/.pptx/.xlsx 需要现代内核），PDF 与图片仍可正常运行",
    },
    {
      id: "video",
      name: "视频水印本地合成 (MediaRecorder + captureStream)",
      status: supportsVideoExport && qpMode !== "warn" && qpMode !== "error" && qpMode !== "wechat" ? "ok" : "warn",
      detail:
        supportsVideoExport && qpMode !== "warn" && qpMode !== "error" && qpMode !== "wechat"
          ? "完全支持 · 支持浏览器本地录制并保留原声"
          : "当前浏览器暂不支持或兼容性受限；批量高清长视频推荐使用 Chrome / Edge 或下载内置 FFmpeg 的 Windows EXE",
    },
    {
      id: "dir",
      name: "直接导出到本地文件夹 (File System Access)",
      status: supportsDirectDir ? "ok" : "info",
      detail: supportsDirectDir
        ? "已支持 · 可直接写入本机目录并按横竖版分文件夹"
        : "仅桌面端 Chrome / Edge 支持；其他浏览器自动使用「打包导出 ZIP」或单图直下",
    },
  ];

  return {
    severity,
    compatible: severity === "ok",
    bannerText,
    issues,
    checks,
    env: { isWeChat, isInAppWebView, isIOS, isSafari, supportsVideoExport, supportsDirectDir },
  };
}

/**
 * Generate a crisp built-in sample image File completely locally
 * so first-time users can immediately test presets and Creative Mode.
 */
export async function createDemoSampleFile(kind = "work") {
  const canvas = document.createElement("canvas");
  canvas.width = 1200;
  canvas.height = 900;
  const ctx = canvas.getContext("2d");

  if (kind === "creative") {
    // Soft aesthetic studio portrait-card sample for Creative Mode
    const grad = ctx.createLinearGradient(0, 0, 1200, 900);
    grad.addColorStop(0, "#101b36");
    grad.addColorStop(0.55, "#1f2e56");
    grad.addColorStop(1, "#322248");
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, 1200, 900);

    const glow = ctx.createRadialGradient(600, 380, 40, 600, 380, 380);
    glow.addColorStop(0, "rgba(186, 230, 253, 0.45)");
    glow.addColorStop(0.5, "rgba(167, 139, 250, 0.22)");
    glow.addColorStop(1, "rgba(0, 0, 0, 0)");
    ctx.fillStyle = glow;
    ctx.fillRect(0, 0, 1200, 900);

    ctx.save();
    ctx.strokeStyle = "rgba(248, 250, 252, 0.85)";
    ctx.lineWidth = 6;
    ctx.beginPath();
    ctx.arc(600, 390, 150, 0, Math.PI * 2);
    ctx.stroke();

    ctx.fillStyle = "rgba(255, 255, 255, 0.14)";
    ctx.fill();

    ctx.fillStyle = "#f8fafc";
    ctx.font = 'bold 52px "Microsoft YaHei UI", "PingFang SC", sans-serif';
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText("主体核心区", 600, 372);
    ctx.font = '600 24px "Microsoft YaHei UI", "PingFang SC", sans-serif';
    ctx.fillStyle = "#bae6fd";
    ctx.fillText("智能排版自动避让中心主体", 600, 430);
    ctx.restore();
  } else {
    // Clean scenic sunset photography card for Work Mode live preview testing
    const sky = ctx.createLinearGradient(0, 0, 0, 900);
    sky.addColorStop(0, "#1e3a5f");
    sky.addColorStop(0.52, "#3b82f6");
    sky.addColorStop(0.8, "#f59e0b");
    sky.addColorStop(1, "#1e293b");
    ctx.fillStyle = sky;
    ctx.fillRect(0, 0, 1200, 900);

    // Sun glow
    const sun = ctx.createRadialGradient(860, 480, 20, 860, 480, 220);
    sun.addColorStop(0, "rgba(254, 249, 195, 0.95)");
    sun.addColorStop(0.45, "rgba(251, 191, 36, 0.4)");
    sun.addColorStop(1, "rgba(251, 191, 36, 0)");
    ctx.fillStyle = sun;
    ctx.fillRect(0, 0, 1200, 900);

    // Layered mountains
    ctx.fillStyle = "#1e293b";
    ctx.beginPath();
    ctx.moveTo(0, 680);
    ctx.lineTo(260, 460);
    ctx.lineTo(540, 630);
    ctx.lineTo(840, 420);
    ctx.lineTo(1200, 650);
    ctx.lineTo(1200, 900);
    ctx.lineTo(0, 900);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "#0f172a";
    ctx.beginPath();
    ctx.moveTo(0, 740);
    ctx.lineTo(380, 560);
    ctx.lineTo(740, 710);
    ctx.lineTo(1060, 580);
    ctx.lineTo(1200, 690);
    ctx.lineTo(1200, 900);
    ctx.lineTo(0, 900);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = "rgba(15, 23, 42, 0.72)";
    ctx.beginPath();
    ctx.roundRect(46, 44, 340, 54, 12);
    ctx.fill();
    ctx.fillStyle = "#ffffff";
    ctx.font = '600 22px "Microsoft YaHei UI", "PingFang SC", sans-serif';
    ctx.textAlign = "left";
    ctx.fillText("BatchWatermark 示例照片", 68, 78);
  }

  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/jpeg", 0.92));
  const filename = kind === "creative" ? "demo_creative_sample.jpg" : "demo_sample_photo.jpg";
  return new File([blob], filename, { type: "image/jpeg", lastModified: Date.now() });
}

export class CompatAndGuideController {
  constructor({ workApp, creativeApp, switchMode, toast }) {
    this.workApp = workApp;
    this.creativeApp = creativeApp;
    this.switchMode = switchMode;
    this.toast = toast;
    this._tourStep = 0;
    this._tourTotal = 4;
    this._report = detectBrowserCompatibility();

    this._initCompatibilityBanner();
    this._bindGuideAndDiagnostics();
    this._maybeAutoOpenOnboarding();
  }

  getReport() {
    return this._report;
  }

  _initCompatibilityBanner() {
    const banner = $("compatBanner");
    if (!banner) return;

    const dismissed = (() => {
      try {
        return sessionStorage.getItem(BANNER_DISMISS_SESSION_KEY) === "1";
      } catch {
        return false;
      }
    })();

    this._renderCompatBanner(dismissed);

    $("btnDismissCompatBanner")?.addEventListener("click", () => {
      banner.classList.add("hidden");
      try {
        sessionStorage.setItem(BANNER_DISMISS_SESSION_KEY, "1");
      } catch {
        // ignore
      }
    });

    $("btnOpenCompatModal")?.addEventListener("click", () => this.openCompatModal());
    $("btnStatusCompatCheck")?.addEventListener("click", () => this.openCompatModal());
    $("btnCloseCompatModal")?.addEventListener("click", () => this.closeCompatModal());
    $("btnCompatModalOk")?.addEventListener("click", () => this.closeCompatModal());
    $("compatHelpModal")?.addEventListener("click", (e) => {
      if (e.target === $("compatHelpModal")) this.closeCompatModal();
    });
  }

  _renderCompatBanner(dismissed = false) {
    const banner = $("compatBanner");
    const msgEl = $("compatBannerText");
    if (!banner || !msgEl) return;

    if (this._report.severity === "ok" || dismissed) {
      banner.classList.add("hidden");
      return;
    }

    banner.classList.remove("hidden", "compat-warn", "compat-error");
    banner.classList.add(this._report.severity === "error" ? "compat-error" : "compat-warn");
    msgEl.textContent = t(this._report.bannerText);
  }

  openCompatModal() {
    const modal = $("compatHelpModal");
    const list = $("compatCheckList");
    if (!modal || !list) return;

    list.innerHTML = "";
    const statusLabels = {
      ok: "✅ 正常支持",
      warn: "⚠️ 受限",
      error: "❌ 不支持",
      info: "ℹ️ 可选增强",
    };

    for (const item of this._report.checks) {
      const row = document.createElement("div");
      row.className = `compat-check-row status-${item.status}`;
      row.innerHTML = `
        <div class="compat-check-head">
          <span class="compat-check-name"></span>
          <span class="compat-status-pill ${item.status}"></span>
        </div>
        <div class="compat-check-detail"></div>
      `;
      row.querySelector(".compat-check-name").textContent = t(item.name);
      row.querySelector(".compat-status-pill").textContent = t(statusLabels[item.status] || item.status);
      row.querySelector(".compat-check-detail").textContent = t(item.detail);
      list.appendChild(row);
    }

    applyDomTranslations(modal, getLocale());
    modal.classList.remove("hidden");
  }

  closeCompatModal() {
    $("compatHelpModal")?.classList.add("hidden");
  }

  _bindGuideAndDiagnostics() {
    $("btnOpenGuide")?.addEventListener("click", () => this.openOnboarding(0));
    $("btnEmptyLoadDemo")?.addEventListener("click", () => this.loadDemoSample("work"));
    $("btnCreativeLoadDemo")?.addEventListener("click", () => this.loadDemoSample("creative"));

    $("btnCloseOnboarding")?.addEventListener("click", () => this.closeOnboarding(true));
    $("btnTourSkip")?.addEventListener("click", () => this.closeOnboarding(true));
    $("btnTourPrev")?.addEventListener("click", () => this._setTourStep(this._tourStep - 1));
    $("btnTourNext")?.addEventListener("click", () => {
      if (this._tourStep < this._tourTotal - 1) {
        this._setTourStep(this._tourStep + 1);
      } else {
        this.closeOnboarding(true);
      }
    });
    $("btnTourTryDemo")?.addEventListener("click", async () => {
      this.closeOnboarding(true);
      await this.loadDemoSample("work");
    });
    $("btnTourTryCreative")?.addEventListener("click", async () => {
      this.closeOnboarding(true);
      this.switchMode("creative");
      await this.loadDemoSample("creative");
    });
    $("btnTourOpenCompat")?.addEventListener("click", () => {
      this.closeOnboarding(false);
      this.openCompatModal();
    });

    document.querySelectorAll("#onboardingModal [data-tour-dot]").forEach((dot) => {
      dot.addEventListener("click", () => {
        this._setTourStep(Number(dot.dataset.tourDot) || 0);
      });
    });

    $("onboardingModal")?.addEventListener("click", (e) => {
      if (e.target === $("onboardingModal")) this.closeOnboarding(true);
    });

    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      if (!$("onboardingModal")?.classList.contains("hidden")) this.closeOnboarding(true);
      if (!$("compatHelpModal")?.classList.contains("hidden")) this.closeCompatModal();
    });
  }

  _maybeAutoOpenOnboarding() {
    try {
      const qp = new URLSearchParams(window.location.search);
      if (qp.get("noTour") === "1") return;
      if (qp.get("tour") === "1") {
        this.openOnboarding(0);
        return;
      }
      const done = localStorage.getItem(ONBOARDING_STORAGE_KEY);
      if (!done) {
        this.openOnboarding(0);
      }
    } catch {
      // ignore storage errors in restricted contexts
    }
  }

  openOnboarding(step = 0) {
    const modal = $("onboardingModal");
    if (!modal) return;
    this._setTourStep(step);
    applyDomTranslations(modal, getLocale());
    modal.classList.remove("hidden");
  }

  closeOnboarding(markDone = true) {
    $("onboardingModal")?.classList.add("hidden");
    this._clearHighlight();
    if (markDone) {
      try {
        localStorage.setItem(ONBOARDING_STORAGE_KEY, "1");
      } catch {
        // ignore
      }
    }
  }

  _clearHighlight() {
    document.querySelectorAll(".tour-highlight-pulse").forEach((el) => el.classList.remove("tour-highlight-pulse"));
  }

  _setTourStep(stepIdx) {
    this._tourStep = Math.max(0, Math.min(this._tourTotal - 1, stepIdx));
    document.querySelectorAll("#onboardingModal [data-tour-step]").forEach((pane) => {
      pane.classList.toggle("hidden", Number(pane.dataset.tourStep) !== this._tourStep);
    });
    document.querySelectorAll("#onboardingModal [data-tour-dot]").forEach((dot) => {
      const active = Number(dot.dataset.tourDot) === this._tourStep;
      dot.classList.toggle("active", active);
      dot.setAttribute("aria-selected", String(active));
    });

    const stepBadge = $("tourStepIndicator");
    if (stepBadge) {
      stepBadge.textContent = `${this._tourStep + 1} / ${this._tourTotal}`;
    }

    const prevBtn = $("btnTourPrev");
    const nextBtn = $("btnTourNext");
    if (prevBtn) prevBtn.disabled = this._tourStep === 0;
    if (nextBtn) {
      nextBtn.textContent = t(this._tourStep === this._tourTotal - 1 ? "完成并开始使用" : "下一步 →");
    }

    // Subtly highlight relevant workspace zone behind modal
    this._clearHighlight();
    const targetIds = ["modeTabBar", "quickTemplatesCard", "tabModeCreative", "btnExportZip"];
    const targetEl = $(targetIds[this._tourStep]);
    if (targetEl) targetEl.classList.add("tour-highlight-pulse");
  }

  async loadDemoSample(kind = "work") {
    try {
      const file = await createDemoSampleFile(kind);
      if (kind === "creative") {
        this.switchMode("creative");
        await this.creativeApp.addImageFiles([file]);
        this.creativeApp.generateAutoLayoutCurrent(false);
        this.toast("已载入示例图并自动生成避脸艺术排版，可点击任意水印自由拖拽！");
      } else {
        this.switchMode("work");
        await this.workApp.addFiles([file]);
        this.toast("已载入示例照片！点击右侧「一键场景预设模板」或调整参数即可实时预览");
      }
    } catch (err) {
      this.toast(`示例图加载失败：${err?.message || err}`);
    }
  }

  refreshTranslations() {
    this._renderCompatBanner(
      (() => {
        try {
          return sessionStorage.getItem(BANNER_DISMISS_SESSION_KEY) === "1";
        } catch {
          return false;
        }
      })(),
    );
    const nextBtn = $("btnTourNext");
    if (nextBtn) {
      nextBtn.textContent = t(this._tourStep === this._tourTotal - 1 ? "完成并开始使用" : "下一步 →");
    }
    for (const id of ["compatBanner", "onboardingModal", "compatHelpModal"]) {
      const el = $(id);
      if (el) applyDomTranslations(el, getLocale());
    }
  }
}
