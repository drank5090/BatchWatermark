/**
 * Lazy cached loader for self-hosted Web vendor libraries under /vendor/.
 * Uses import.meta.url so paths resolve identically from /, /en/, /ja/, /zh-hant/.
 */

let _pdfLibPromise = null;
let _pdfJsPromise = null;
let _gifEncPromise = null;
let _heic2AnyPromise = null;

function vendorUrl(filename) {
  return new URL(`../vendor/${filename}`, import.meta.url).href;
}

function loadClassicScript(url, checkGlobal) {
  if (checkGlobal()) return Promise.resolve();
  return new Promise((resolve, reject) => {
    const existing = Array.from(document.querySelectorAll("script")).find((s) => s.src === url);
    if (existing) {
      if (checkGlobal()) {
        resolve();
        return;
      }
      existing.addEventListener("load", () => resolve(), { once: true });
      existing.addEventListener("error", () => reject(new Error(`Failed to load ${url}`)), { once: true });
      return;
    }
    const script = document.createElement("script");
    script.src = url;
    script.async = true;
    script.onload = () => resolve();
    script.onerror = () => reject(new Error(`Failed to load vendor script: ${url}`));
    document.head.appendChild(script);
  });
}

export async function loadPdfLib() {
  if (typeof window !== "undefined" && window.PDFLib) return window.PDFLib;
  if (!_pdfLibPromise) {
    _pdfLibPromise = loadClassicScript(
      vendorUrl("pdf-lib.min.js"),
      () => typeof window !== "undefined" && Boolean(window.PDFLib),
    ).then(() => {
      if (!window.PDFLib) throw new Error("PDFLib global missing after script load");
      return window.PDFLib;
    }).catch((err) => {
      _pdfLibPromise = null;
      throw err;
    });
  }
  return _pdfLibPromise;
}

export async function loadPdfJs() {
  if (!_pdfJsPromise) {
    _pdfJsPromise = import(vendorUrl("pdf.min.mjs"))
      .then((mod) => {
        if (mod?.GlobalWorkerOptions && !mod.GlobalWorkerOptions.workerSrc) {
          mod.GlobalWorkerOptions.workerSrc = vendorUrl("pdf.worker.min.mjs");
        }
        return mod;
      })
      .catch((err) => {
        _pdfJsPromise = null;
        throw err;
      });
  }
  return _pdfJsPromise;
}

export async function loadGifEnc() {
  if (!_gifEncPromise) {
    _gifEncPromise = import(vendorUrl("gifenc.esm.js")).catch((err) => {
      _gifEncPromise = null;
      throw err;
    });
  }
  return _gifEncPromise;
}

export async function loadHeic2Any() {
  if (typeof window !== "undefined" && typeof window.heic2any === "function") {
    return window.heic2any;
  }
  if (!_heic2AnyPromise) {
    _heic2AnyPromise = loadClassicScript(
      vendorUrl("heic2any.min.js"),
      () => typeof window !== "undefined" && typeof window.heic2any === "function",
    ).then(() => {
      if (typeof window.heic2any !== "function") {
        throw new Error("heic2any global missing after script load");
      }
      return window.heic2any;
    }).catch((err) => {
      _heic2AnyPromise = null;
      throw err;
    });
  }
  return _heic2AnyPromise;
}
