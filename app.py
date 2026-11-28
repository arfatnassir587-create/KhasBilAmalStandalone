import os
import re
import json
import time
import sqlite3
import importlib.util
from flask import Flask, request, jsonify, render_template_string, make_response, Response

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_DIR = os.path.join(BASE_DIR, "archive_data")
os.makedirs(DB_DIR, exist_ok=True)
DB_PATH = os.path.join(DB_DIR, "orders_archive.db")

def init_db():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("""
        CREATE TABLE IF NOT EXISTS standalone_orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            created_at TEXT NOT NULL,
            summary TEXT NOT NULL,
            payload_json TEXT NOT NULL
        )
    """)
    conn.commit()
    conn.close()

init_db()

spec = importlib.util.spec_from_file_location("app_base", os.path.join(BASE_DIR, "app_base.py"))
base_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(base_mod)
app = base_mod.app

INJECT_SCRIPT = r"""
<script id="standaloneExactCloneEnhancer">
(function() {
  const API_BASE = window.location.origin;
  const ARCH_KEY = "khas_exact_standalone_archive_v1";

  const ORDERED_SPECS = [
    { key: "move_num", label: "رقــــم التحـــرك", rx: /^(?:movement_number|move_number|رقمالتحرك|رقمال[ـ]*تحرك)$/i },
    { key: "op_num", label: "الرقم العمـلياتي", rx: /^(?:operational_number|op_number|operation_number|الرقم[ـ]*العملياتي|عملياتي)$/i },
    { key: "reg_num", label: "رقم القيد بالسجل", rx: /^(?:registry_number|register_number|reg_number|رقم[ـ]*القيد[ـ]*بالسجل|رقم[ـ]*القيد|القيد[ـ]*بالسجل)$/i },
    { key: "report_type", label: "نوع البلاغ", rx: /^(?:report_type|نوع[ـ]*البلاغ)$/i },
    { key: "day", label: "اليوم", rx: /^(?:day|اليوم)$/i },
    { key: "date", label: "التاريخ", rx: /^(?:date|التاريخ)$/i },
    { key: "move_time", label: "وقت التحرك", rx: /^(?:movement_time|move_time|وقت[ـ]*التحرك)$/i },
    { key: "court", label: "المحكمة - النيابة", rx: /^(?:court_prosecution|court|prosecution|المحكمة[ـ]*النيابة|المحكمة|النيابة)$/i },
    { key: "reporter", label: "إسم المبلغ", rx: /^(?:reporter_name|reporter|informant|[إا]سم[ـ]*المبلغ)$/i },
    { key: "plaintiff", label: "(المدعي)طالب التنفيذ", rx: /^(?:plaintiff_applicant|plaintiff|applicant|المدعيطالبالتنفيذ|طالبالتنفيذالمدعي|طالب[ـ]*التنفيذ|المدعي)$/i },
    { key: "defendant", label: "(المدعى عليه)المنفذضده", rx: /^(?:defendant_respondent|defendant|respondent|target_against|المدعىعليهالمنفذضده|المنفذضدهالمدعىعليه|المنفذ[ـ]*ضده|المدعى[ـ]*عليه)$/i },
    { key: "order_type", label: "نـــوع الأمـــــر", rx: /^(?:order_type|نوع[ـ]*الأمر)$/i },
    { key: "order_purpose", label: "الغـرض مــن الأمـــر", rx: /^(?:order_purpose|purpose|الغرض[ـ]*من[ـ]*الأمر)$/i },
    { key: "issuer", label: "مُصدر التوجيه", rx: /^(?:directive_issuer|issuer|مصدر[ـ]*التوجيه)$/i },
    { key: "gov", label: "المحافظة", rx: /^(?:governorate|gov|المحافظة)$/i },
    { key: "district_village", label: "المديرية - القرية", rx: /^(?:directorate_village|district_village|district|village|المديرية[ـ]*القرية|المديرية|القرية)$/i },
    { key: "street_uzlah", label: "الشارع - العزلة", rx: /^(?:street_uzlah|street|uzlah|الشارع[ـ]*العزلة|الشارع|العزلة)$/i },
    { key: "neighborhood", label: "الــحــــي", rx: /^(?:neighborhood|الحي)$/i },
    { key: "landmark", label: "أقـرب معلم", rx: /^(?:nearest_landmark|landmark|أقرب[ـ]*معلم|اقرب[ـ]*معلم)$/i },
    { key: "vehicles_count", label: "عدد الوسائل", rx: /^(?:vehicles_count|عدد[ـ]*الوسائل)$/i },
    { key: "vehicles_type", label: "نوع الوسائل", rx: /^(?:vehicles_type|vehicle_type|نوع[ـ]*الوسائل)$/i },
    { key: "vehicles_nums", label: "أرقام الوسائل", rx: /^(?:vehicles_numbers|vehicles_nums|أرقام[ـ]*الوسائل|ارقام[ـ]*الوسائل)$/i },
    { key: "leader", label: "قــائد الــمــهــمـة", rx: /^(?:mission_commander|mission_leader|commander|leader|قائد[ـ]*المهمة|رئيس[ـ]*المهمة)$/i },
    { key: "leader_rank", label: "رتبة قائد المهمة", rx: /^(?:commander_rank|leader_rank|rank|رتبة[ـ]*قائد[ـ]*المهمة|رتبة[ـ]*القائد|الرتبة)$/i },
    { key: "officers_count", label: "عدد الضباط", rx: /^(?:officers_count|عدد[ـ]*الضباط)$/i },
    { key: "soldiers_count", label: "عدد الأفراد", rx: /^(?:soldiers_count|عدد[ـ]*الأفراد|عدد[ـ]*الافراد)$/i },
    { key: "women_police", label: "الشرطة النسائية", rx: /^(?:women_police|الشرطة[ـ]*النسائية)$/i },
    { key: "force_notes", label: "ملاحظات التحرك", rx: /^(?:force_notes|movement_notes|ملاحظات[ـ]*التحرك)$/i },
    { key: "return_time", label: "وقت العودة", rx: /^(?:return_time|وقت[ـ]*العودة)$/i },
    { key: "return_day", label: "يوم العودة", rx: /^(?:return_day|يوم[ـ]*العودة)$/i },
    { key: "return_date", label: "تاريخ العودة", rx: /^(?:return_date|تاريخ[ـ]*العودة)$/i },
    { key: "results", label: "النتائج", rx: /^(?:results|النتائج)$/i },
    { key: "non_exec_reasons", label: "أسباب عدم التنفيذ", rx: /^(?:non_execution_reasons|أسباب[ـ]*عدم[ـ]*التنفيذ|اسباب[ـ]*عدم[ـ]*التنفيذ)$/i },
    { key: "return_notes", label: "ملاحظات العودة", rx: /^(?:return_notes|notes|ملاحظات[ـ]*العودة|ملاحظات)$/i }
  ];

  const NOISE_RX = [
    /سيظهر\s*النص\s*المنسق\s*هنا/i,
    /نظام\s*الأزرار/i,
    /نسخة\s*مستقلة/i,
    /تم\s*إنشاء/i,
    /جاري\s*توليد/i,
    /^بند$/i,
    /^أطـــراف\s*الـــقــضـــيـــة$/i,
    /^الموقع\s*المتحرك\s*إليه$/i,
    /^الــــوســــائـــل$/i,
    /^قــــــــوة\s*الـــــتـــــحـــرك$/i,
    /^نـــتــــائــج\s*الــعــــودة$/i
  ];

  window.__latestExtractedFields = window.__latestExtractedFields || null;
  window.__latestFormattedText = window.__latestFormattedText || "";

  if (!window.__fetchHookedForStandalone) {
    window.__fetchHookedForStandalone = true;
    const origFetch = window.fetch;
    window.fetch = async function(...args) {
      const resp = await origFetch.apply(this, args);
      try {
        const clone = resp.clone();
        const data = await clone.json();
        if (data && data.success) {
          window.__latestExtractedFields = (data.fields && typeof data.fields === "object") ? data.fields : null;
          window.__latestFormattedText = (typeof data.formatted_text === "string") ? data.formatted_text : "";
        }
      } catch (_) {}
      return resp;
    };
  }

  function notify(msg, bg) {
    let bar = document.getElementById("standaloneExactBar");
    if (!bar) {
      bar = document.createElement("div");
      bar.id = "standaloneExactBar";
      bar.style.cssText = "position:fixed;bottom:8px;left:8px;right:8px;z-index:999999;padding:9px 12px;border-radius:9px;font-size:12px;font-weight:700;color:#fff;direction:rtl;text-align:right;box-shadow:0 4px 12px rgba(0,0,0,0.3);";
      document.body.appendChild(bar);
    }
    bar.textContent = msg;
    bar.style.background = bg || "#0284c7";
  }

  function cleanStr(s) {
    return String(s || "")
      .replace(/[*]+/g, "")
      .replace(/[ـ_]{2,}/g, " ")
      .replace(/\s{2,}/g, " ")
      .trim();
  }

  function stripOuterPunct(s) {
    return cleanStr(s).replace(/^[\(\)\[\]«»"'\s\-–:|]+|[\(\)\[\]«»"'\s\-–:|]+$/g, "").trim();
  }

  function normalizeForMatch(s) {
    return String(s || "")
      .replace(/[\u064B-\u065F\u0670ـ_]/g, "")
      .replace(/[\(\)\[\]«»"'\-–:|/\\]+/g, " ")
      .replace(/\s+/g, "")
      .trim()
      .toLowerCase();
  }

  function isNoiseValue(v) {
    const t = stripOuterPunct(v);
    if (!t || t === ":" || t === "::") return true;
    return NOISE_RX.some((r) => r.test(t));
  }

  function sanitizeFileName(name, fallback) {
    const cleaned = stripOuterPunct(name)
      .replace(/[\\/:*?"<>|]+/g, " ")
      .replace(/\s+/g, "_")
      .replace(/^_+|_+$/g, "")
      .trim();
    return cleaned || (fallback || "order");
  }

  function findSpecByLabel(rawLabel) {
    const norm = normalizeForMatch(rawLabel);
    if (!norm) return null;
    for (let i = 0; i < ORDERED_SPECS.length; i++) {
      if (ORDERED_SPECS[i].rx.test(norm)) {
        return { spec: ORDERED_SPECS[i], rank: i };
      }
    }
    return null;
  }

  // يبني كامل الحقول الثابتة بنفس الترتيب، ويضع القيمة المستخرجة فقط دون تخمين
  function collectOrderedRows() {
    const valuesByKey = new Map();
    ORDERED_SPECS.forEach((sp) => valuesByKey.set(sp.key, ""));

    let daySeen = 0;
    let dateSeen = 0;
    let notesSeen = 0;

    const setFieldValue = (rawLabel, rawValue) => {
      const lblClean = stripOuterPunct(rawLabel);
      if (!lblClean || NOISE_RX.some((r) => r.test(lblClean))) return;

      const found = findSpecByLabel(lblClean);
      if (!found) return;

      let key = found.spec.key;
      if (key === "day") {
        daySeen++;
        if (daySeen > 1) key = "return_day";
      } else if (key === "date") {
        dateSeen++;
        if (dateSeen > 1) key = "return_date";
      } else if (key === "force_notes" || key === "return_notes") {
        notesSeen++;
        key = notesSeen === 1 ? "force_notes" : "return_notes";
      }

      const valClean = isNoiseValue(rawValue) ? "" : stripOuterPunct(rawValue);
      if (valClean && !valuesByKey.get(key)) {
        valuesByKey.set(key, valClean);
      }
    };

    const ta = document.getElementById("formattedOut");
    const fmtText = (ta && ta.value) ? ta.value : (window.__latestFormattedText || "");
    if (fmtText.trim()) {
      fmtText.split(/\r?\n/).forEach((line) => {
        const cLine = cleanStr(line);
        if (!cLine || NOISE_RX.some((r) => r.test(cLine))) return;

        if (cLine.indexOf("|") !== -1) {
          const parts = cLine.split("|");
          setFieldValue(parts[0], parts.slice(1).join(" | "));
          return;
        }

        const parenM = cLine.match(/^([^\(\)]+?)\s*\(([^()]*)\)\s*$/);
        if (parenM) {
          setFieldValue(parenM[1], parenM[2]);
          return;
        }

        const colonM = cLine.match(/^([^:：]{1,40}?)\s*[:：]\s*(.*)$/);
        if (colonM && findSpecByLabel(colonM[1])) {
          setFieldValue(colonM[1], colonM[2]);
          return;
        }
      });
    }

    const srvFields = window.__latestExtractedFields;
    if (srvFields && typeof srvFields === "object") {
      Object.entries(srvFields).forEach(([k, v]) => {
        let valStr = "";
        if (Array.isArray(v)) valStr = v.map((x) => stripOuterPunct(x)).filter((x) => !isNoiseValue(x)).join(" - ");
        else if (v && typeof v === "object") {
          if ("value" in v) valStr = stripOuterPunct(v.value);
          else if ("text" in v) valStr = stripOuterPunct(v.text);
          else valStr = Object.values(v).map((x) => stripOuterPunct(x)).filter((x) => !isNoiseValue(x)).join(" - ");
        } else {
          valStr = stripOuterPunct(v);
        }
        setFieldValue(k, valStr);
      });
    }

    return ORDERED_SPECS.map((sp, idx) => ({
      key: sp.key,
      label: sp.label,
      value: valuesByKey.get(sp.key) || "",
      rank: idx
    }));
  }

  function extractKeyFields(rows) {
    let targetOrDefendant = "";
    let opNumber = "";
    let missionLeader = "";
    let regNumber = "";

    rows.forEach((r) => {
      if (!opNumber && r.key === "op_num" && r.value) opNumber = stripOuterPunct(r.value);
      if (!regNumber && r.key === "reg_num" && r.value) regNumber = stripOuterPunct(r.value);
      if (!missionLeader && r.key === "leader" && r.value) missionLeader = stripOuterPunct(r.value);
      if (!targetOrDefendant && r.key === "defendant" && r.value) targetOrDefendant = stripOuterPunct(r.value);
    });

    if (!targetOrDefendant) {
      rows.forEach((r) => {
        if (!targetOrDefendant && r.key === "plaintiff" && r.value) targetOrDefendant = stripOuterPunct(r.value);
      });
    }

    return {
      archiveTitleName: stripOuterPunct(targetOrDefendant) || "غير_محدد",
      opNumber: stripOuterPunct(opNumber) || "غير_محدد",
      missionLeader: stripOuterPunct(missionLeader) || "غير_محدد",
      regNumber: stripOuterPunct(regNumber) || ""
    };
  }

  function wrapLines(ctx, text, maxWidth) {
    const str = String(text || "");
    if (!str) return [""];
    const words = str.split(/\s+/).filter(Boolean);
    if (!words.length) return [""];
    const lines = [];
    let cur = "";
    for (let i = 0; i < words.length; i++) {
      const test = cur ? (cur + " " + words[i]) : words[i];
      if (ctx.measureText(test).width <= maxWidth) {
        cur = test;
      } else {
        if (cur) lines.push(cur);
        cur = words[i];
      }
    }
    if (cur) lines.push(cur);
    return lines;
  }

  function generateRealPdfBlob(rows, docTitle) {
    const pageW = 1240;
    const topMargin = 22;
    const headerH = 68;
    const padX = 28;
    const tableW = pageW - padX * 2;
    const labelColW = Math.round(tableW * 0.35);
    const valColW = tableW - labelColW;
    const lineH = 32;
    const vPad = 10;

    const measureCanvas = document.createElement("canvas");
    const mctx = measureCanvas.getContext("2d");

    const prepared = rows.map((r) => {
      mctx.font = "bold 22px sans-serif";
      const lblLines = wrapLines(mctx, r.label, labelColW - 20);
      mctx.font = "22px sans-serif";
      const valLines = wrapLines(mctx, r.value, valColW - 20);
      const maxLines = Math.max(lblLines.length, valLines.length, 1);
      const rowH = Math.max(44, maxLines * lineH + vPad * 2);
      return { lblLines, valLines, rowH };
    });

    const totalTableH = prepared.reduce((acc, item) => acc + item.rowH, 0);
    const pageH = Math.max(1754, topMargin + headerH + totalTableH + 50);

    const canvas = document.createElement("canvas");
    canvas.width = pageW;
    canvas.height = pageH;
    const ctx = canvas.getContext("2d");

    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, pageW, pageH);

    ctx.fillStyle = "#0284c7";
    ctx.fillRect(padX, topMargin, tableW, headerH);
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 28px sans-serif";
    ctx.textAlign = "right";
    ctx.fillText(docTitle, pageW - padX - 16, topMargin + 44);

    let y = topMargin + headerH;
    prepared.forEach((item) => {
      const lblX = pageW - padX - labelColW;
      const valX = padX;

      ctx.fillStyle = "#cceeff";
      ctx.fillRect(lblX, y, labelColW, item.rowH);

      ctx.fillStyle = "#ffffff";
      ctx.fillRect(valX, y, valColW, item.rowH);

      ctx.strokeStyle = "#7dd3fc";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(lblX, y, labelColW, item.rowH);

      ctx.strokeStyle = "#94a3b8";
      ctx.lineWidth = 1.5;
      ctx.strokeRect(valX, y, valColW, item.rowH);

      ctx.fillStyle = "#0c4a6e";
      ctx.font = "bold 22px sans-serif";
      ctx.textAlign = "right";
      item.lblLines.forEach((ln, idx) => {
        ctx.fillText(ln, pageW - padX - 10, y + vPad + 22 + idx * lineH);
      });

      ctx.fillStyle = "#0f172a";
      ctx.font = "22px sans-serif";
      ctx.textAlign = "right";
      item.valLines.forEach((ln, idx) => {
        if (ln) ctx.fillText(ln, lblX - 10, y + vPad + 22 + idx * lineH);
      });

      y += item.rowH;
    });

    const b64 = canvas.toDataURL("image/jpeg", 0.92).split(",")[1] || "";
    const bin = atob(b64);
    const jpg = new Uint8Array(bin.length);
    for (let i = 0; i < bin.length; i++) jpg[i] = bin.charCodeAt(i);

    const a4W = 595.28, a4H = 841.89, margin = 14;
    const scale = Math.min((a4W - margin * 2) / pageW, (a4H - margin * 2) / pageH);
    const dw = (pageW * scale).toFixed(2);
    const dh = (pageH * scale).toFixed(2);
    const px = ((a4W - parseFloat(dw)) / 2).toFixed(2);
    const py = (a4H - margin - parseFloat(dh)).toFixed(2);

    const enc = new TextEncoder();
    const cStream = enc.encode(`q ${dw} 0 0 ${dh} ${px} ${py} cm /Im0 Do Q\n`);
    const parts = [];
    const offsets = [0];
    let len = 0;

    const pushS = (s) => { const b = enc.encode(s); parts.push(b); len += b.length; };
    const pushB = (b) => { parts.push(b); len += b.length; };
    const mark = (n) => { offsets[n] = len; };

    pushS("%PDF-1.4\n");
    mark(1); pushS("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
    mark(2); pushS("2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n");
    mark(3); pushS(`3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 ${a4W.toFixed(2)} ${a4H.toFixed(2)}] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>\nendobj\n`);
    mark(4); pushS(`4 0 obj\n<< /Type /XObject /Subtype /Image /Width ${pageW} /Height ${pageH} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpg.length} >>\nstream\n`);
    pushB(jpg); pushS("\nendstream\nendobj\n");
    mark(5); pushS(`5 0 obj\n<< /Length ${cStream.length} >>\nstream\n`);
    pushB(cStream); pushS("\nendstream\nendobj\n");

    const xrefPos = len;
    pushS("xref\n0 6\n0000000000 65535 f \n");
    for (let i = 1; i <= 5; i++) pushS(String(offsets[i]).padStart(10, "0") + " 00000 n \n");
    pushS(`trailer\n<< /Size 6 /Root 1 0 R >>\nstartxref\n${xrefPos}\n%%EOF`);

    return new Blob(parts, { type: "application/pdf" });
  }

  let allArchiveCache = [];

  function ensureArchiveUi() {
    let card = document.getElementById("standaloneArchiveCard");
    if (!card) {
      card = document.createElement("div");
      card.id = "standaloneArchiveCard";
      card.style.cssText = "margin:14px;padding:12px;background:#ffffff;border:1px solid #cbd5e1;border-radius:10px;direction:rtl;text-align:right;";
      card.innerHTML = `
        <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:10px;">
          <h3 style="margin:0;color:#0c4a6e;font-size:15px;">الأرشيف المحفوظ</h3>
          <span id="standaloneArchiveCountBadge" style="background:#cceeff;color:#0c4a6e;padding:2px 10px;border-radius:999px;font-size:12px;font-weight:700;">0</span>
        </div>
        <input id="standaloneArchiveSearch" type="text" placeholder="بحث بالرقم العملياتي، رقم القيد بالسجل، أو اسم قائد المهمة..." style="width:100%;box-sizing:border-box;padding:9px 11px;border:1px solid #94a3b8;border-radius:8px;font-size:13px;margin-bottom:10px;direction:rtl;" />
        <div id="standaloneArchiveItems"></div>
      `;
      document.body.appendChild(card);

      document.getElementById("standaloneArchiveSearch").addEventListener("input", function() {
        renderFilteredArchive(this.value || "");
      });
    }
    return {
      searchInput: document.getElementById("standaloneArchiveSearch"),
      itemsContainer: document.getElementById("standaloneArchiveItems"),
      badge: document.getElementById("standaloneArchiveCountBadge")
    };
  }

  



/* ARCHIVE_FORM_IMAGE_CAPTURE_V4 */
/* ARCHIVE_FORM_IMAGE_CAPTURE_V6 */
window.captureMovementFormImageDataUrl = function() {
  try {
    const isArchiveArea = (el) => {
      if (!el) return true;
      if (el.closest(".standalone-arch-entry") || el.closest("#standaloneArchiveSection") || el.closest('[id*="Archive"]')) return true;
      const t = (el.innerText || "");
      return t.includes("الأرشيف المحفوظ") || (t.includes("تعديل") && t.includes("حذف"));
    };

    const canvases = Array.from(document.querySelectorAll("canvas")).filter(c => {
      if (!c || isArchiveArea(c) || c.width < 150 || c.height < 150) return false;
      const r = c.getBoundingClientRect();
      return r.width >= 120 && r.height >= 120;
    });
    if (canvases.length > 0) {
      try {
        return canvases[canvases.length - 1].toDataURL("image/jpeg", 0.78);
      } catch (_) {}
    }

    const imgs = Array.from(document.querySelectorAll("img")).filter(im => {
      if (!im || !im.src || isArchiveArea(im) || im.classList.contains("sa-archived-form-img")) return false;
      if (im.src.startsWith("data:image/jpeg") && im.src.length > 15000) return false;
      const r = im.getBoundingClientRect();
      return r.width >= 120 && r.height >= 120 && im.complete && im.naturalWidth > 0;
    });
    if (imgs.length > 0) {
      try {
        const targetImg = imgs[imgs.length - 1];
        const canvas = document.createElement("canvas");
        const maxW = 900;
        const scale = targetImg.naturalWidth > maxW ? (maxW / targetImg.naturalWidth) : 1;
        canvas.width = Math.round(targetImg.naturalWidth * scale);
        canvas.height = Math.round(targetImg.naturalHeight * scale);
        const ctx = canvas.getContext("2d");
        ctx.drawImage(targetImg, 0, 0, canvas.width, canvas.height);
        return canvas.toDataURL("image/jpeg", 0.78);
      } catch (_) {}
    }
  } catch (_) {}
  return "";
};

/* PERSIST_ARCHIVE_FETCH_AND_DOM_GUARD_V3 */
(function installArchivePersistenceGuard() {
  if (window.__archivePersistenceGuardInstalled) return;
  window.__archivePersistenceGuardInstalled = true;

  function getSavedEditsMap() {
    const edits = [];
    try {
      for (let i = 0; i < localStorage.length; i++) {
        const k = localStorage.key(i);
        if (!k) continue;
        if (k.startsWith("sa_edit_id_") || k.startsWith("sa_edit_name_") || k.startsWith("sa_edit_op_")) {
          const val = JSON.parse(localStorage.getItem(k) || "null");
          if (val && typeof val === "object") {
            let matchKey = "";
            if (k.startsWith("sa_edit_id_")) matchKey = k.replace("sa_edit_id_", "").trim();
            else if (k.startsWith("sa_edit_name_")) matchKey = k.replace("sa_edit_name_", "").trim();
            else if (k.startsWith("sa_edit_op_")) matchKey = k.replace("sa_edit_op_", "").trim();
            if (matchKey) edits.push({ matchKey, data: val });
          }
        }
      }
    } catch (_) {}
    return edits;
  }

  function isDeletedTextOrId(txt, idVal) {
    const delKeys = (typeof getDeletedArchiveKeys === "function") ? getDeletedArchiveKeys() : [];
    const cleanTxt = (txt || "").replace(/\s+/g, " ").trim();
    const cleanId = (idVal || "").trim();
    for (const dk of delKeys) {
      if (dk.startsWith("id:") && cleanId && dk.slice(3).trim() === cleanId) return true;
      if (dk.startsWith("name:") && cleanTxt) {
        const target = dk.slice(5).trim();
        if (target && cleanTxt.includes(target)) return true;
      }
      if (dk.startsWith("op:") && cleanTxt) {
        const target = dk.slice(3).trim();
        if (target && cleanTxt.includes(target)) return true;
      }
    }
    return false;
  }

  function findEditForTextOrId(txt, idVal) {
    const edits = getSavedEditsMap();
    const cleanTxt = (txt || "").replace(/\s+/g, " ").trim();
    const cleanId = (idVal || "").trim();
    for (const e of edits) {
      if (cleanId && e.matchKey === cleanId) return e.data;
      if (e.matchKey && cleanTxt && cleanTxt.includes(e.matchKey)) return e.data;
    }
    return null;
  }

  function applyDomPersistenceNow() {
    try {
      const cards = document.querySelectorAll(".standalone-arch-entry");
      cards.forEach(card => {
        if (!card || !card.parentNode) return;
        const titleNode = card.querySelector(".standalone-op-toggle span") || card.querySelector("button span");
        const bodyNode = card.querySelector('[id^="arch_body_"]');
        const rawId = (bodyNode && bodyNode.id) ? bodyNode.id.replace("arch_body_", "") : "";
        const titleText = titleNode ? titleNode.textContent.trim() : "";
        const cardText = card.innerText || titleText;

        if (isDeletedTextOrId(cardText, rawId)) {
          card.parentNode.removeChild(card);
          return;
        }

        const matchedEdit = findEditForTextOrId(titleText || cardText, rawId);
        if (matchedEdit) {
          if (titleNode && matchedEdit.archive_name && titleNode.textContent.trim() !== matchedEdit.archive_name) {
            titleNode.textContent = matchedEdit.archive_name;
          }
          if (bodyNode && typeof matchedEdit.full_form_text === "string") {
            const stampKey = matchedEdit.full_form_text;
            if (bodyNode.getAttribute("data-sa-applied") !== stampKey) {
              bodyNode.setAttribute("data-sa-applied", stampKey);
              const lines = matchedEdit.full_form_text.split(/\r?\n/).map(s => s.trim()).filter(Boolean);
              const cells = Array.from(bodyNode.querySelectorAll("td, div")).filter(el => el.children.length === 0 && (el.textContent || "").trim().length > 0);
              if (lines.length > 0 && cells.length >= lines.length) {
                lines.forEach((ln, idxLine) => {
                  const sep = ln.indexOf(":") !== -1 ? ln.indexOf(":") : ln.indexOf("：");
                  const valPart = sep > 0 ? ln.slice(sep + 1).trim() : ln;
                  cells[idxLine].textContent = valPart;
                });
              } else {
                const singleBox = bodyNode.querySelector("[data-sa-form-text]") || bodyNode.firstElementChild;
                if (singleBox && singleBox.children.length === 0) {
                  singleBox.textContent = matchedEdit.full_form_text;
                }
              }
            }
          }
        }
      });
    } catch (_) {}
  }

  if (typeof window.fetch === "function" && !window.__saFetchWrapped) {
    window.__saFetchWrapped = true;
    const origFetch = window.fetch.bind(window);
    window.fetch = async function(input, init) {
      const resp = await origFetch(input, init);
      try {
        const url = typeof input === "string" ? input : (input && input.url ? input.url : "");
        if (url.includes("/api/archive") && !url.includes("/update") && !url.includes("/delete") && !url.includes("/save")) {
          const clone = resp.clone();
          const data = await clone.json().catch(() => null);
          if (data) {
            if (Array.isArray(data) && typeof applyOverridesToArchiveList === "function") {
              const cleaned = applyOverridesToArchiveList(data);
              return new Response(JSON.stringify(cleaned), {
                status: resp.status,
                statusText: resp.statusText,
                headers: resp.headers
              });
            }
            if (data && typeof data === "object") {
              for (const k of ["items", "records", "archive", "data"]) {
                if (Array.isArray(data[k]) && typeof applyOverridesToArchiveList === "function") {
                  data[k] = applyOverridesToArchiveList(data[k]);
                  return new Response(JSON.stringify(data), {
                    status: resp.status,
                    statusText: resp.statusText,
                    headers: resp.headers
                  });
                }
              }
            }
          }
        }
      } catch (_) {}
      return resp;
    };
  }

  const observer = new MutationObserver(() => applyDomPersistenceNow());
  if (document.body) {
    observer.observe(document.body, { childList: true, subtree: true });
  } else {
    document.addEventListener("DOMContentLoaded", () => {
      observer.observe(document.body, { childList: true, subtree: true });
      applyDomPersistenceNow();
    });
  }
  setInterval(applyDomPersistenceNow, 500);
})();

window.deleteStandaloneArchiveItem = async function(encodedIdx) {
  const idx = Number(encodedIdx);
  if (!Array.isArray(allArchiveCache) || idx < 0 || idx >= allArchiveCache.length) return;
  const item = allArchiveCache[idx];
  if (!item) return;

  const title = stripOuterPunct(item.archive_name) || stripOuterPunct(item.op_number) || ("سجل #" + (idx + 1));
  if (!confirm("هل أنت متأكد من حذف الأمر المحفوظ: " + title + " ؟")) return;

  try {
    if (item.id) {
      await fetch("/api/standalone/archive/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: item.id })
      });
    }
  } catch (_) {}

  allArchiveCache.splice(idx, 1);
  const searchEl = document.getElementById("standaloneArchiveSearch");
  renderFilteredArchive(searchEl ? searchEl.value : "");
};

(function guardDuplicateOpNumber() {
  const origFetch = window.fetch;
  if (typeof origFetch === "function" && !window.__opDupGuardInstalled) {
    window.__opDupGuardInstalled = true;
    window.fetch = async function(input, init) {
      try {
        const url = typeof input === "string" ? input : (input && input.url ? input.url : "");
        const method = (init && init.method ? init.method : "GET").toUpperCase();
        if (method === "POST" && url && !url.includes("/update") && !url.includes("/delete") && init && init.body) {
          let bodyObj = null;
          try { bodyObj = JSON.parse(init.body); } catch (_) {}
          const candOp = bodyObj ? String(bodyObj.op_number || (bodyObj.payload && bodyObj.payload.op_number) || "").trim() : "";
          if (candOp && candOp !== "غير_محدد" && Array.isArray(allArchiveCache)) {
            const exists = allArchiveCache.some(it => String(it.op_number || "").trim() === candOp);
            if (exists) {
              alert("تنبيه: أمر التحرك بالرقم العملياتي (" + candOp + ") محفوظ مسبقاً ولا يُسمح بتكراره.");
              return new Response(JSON.stringify({ ok: false, duplicate: true, error: "duplicate op_number" }), {
                status: 409,
                headers: { "Content-Type": "application/json" }
              });
            }
          }
        }
      } catch (_) {}
      return origFetch.apply(this, arguments);
    };
  }
})();

window.editStandaloneArchiveItem = function(encodedIdx, triggerBtn) {
  const idx = Number(encodedIdx);
  let item = (Array.isArray(window.allArchiveCache) && idx >= 0 && window.allArchiveCache[idx])
    ? window.allArchiveCache[idx]
    : null;

  let cardEl = null;
  if (triggerBtn && triggerBtn.closest) {
    cardEl = triggerBtn.closest(".standalone-arch-entry") || (triggerBtn.parentElement && triggerBtn.parentElement.parentElement);
  }

  if (!item) {
    const titleNode = cardEl ? (cardEl.querySelector(".standalone-op-toggle span") || cardEl.querySelector("button span")) : null;
    const bodyNode = cardEl ? cardEl.querySelector('[id^="arch_body_"]') : null;
    const rawId = (bodyNode && bodyNode.id) ? bodyNode.id.replace("arch_body_", "") : ("card_" + (idx >= 0 ? idx : Date.now()));
    const titleText = titleNode ? titleNode.textContent.trim() : "";
    const bodyText = bodyNode ? bodyNode.innerText.trim() : "";
    item = {
      id: rawId,
      archive_name: titleText,
      full_form_text: bodyText,
      rows: [],
      __fromDomOnly: true,
      __cardEl: cardEl,
      __titleNode: titleNode,
      __bodyNode: bodyNode
    };
  }

  let modal = document.getElementById("standaloneEditModal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "standaloneEditModal";
    modal.style.cssText = "position:fixed;inset:0;background:rgba(15,23,42,0.65);z-index:1000000;display:flex;align-items:center;justify-content:center;padding:12px;direction:rtl;";
    modal.innerHTML =
      '<div style="background:#ffffff;color:#0f172a;width:100%;max-width:520px;border-radius:12px;padding:14px;box-shadow:0 12px 28px rgba(0,0,0,0.35);text-align:right;max-height:90vh;overflow-y:auto;">' +
        '<div style="font-weight:700;font-size:15px;margin-bottom:10px;color:#0c4a6e;">تعديل الأمر المحفوظ في الأرشيف</div>' +
        '<input type="hidden" id="standaloneEditIdx" />' +
        '<label style="display:block;font-size:12px;font-weight:700;margin-bottom:4px;">اسم / عنوان الأمر</label>' +
        '<input type="text" id="standaloneEditName" style="width:100%;box-sizing:border-box;padding:8px 10px;border:1px solid #94a3b8;border-radius:8px;margin-bottom:10px;font-size:13px;" />' +
        '<label style="display:block;font-size:12px;font-weight:700;margin-bottom:4px;">نص النموذج / التفاصيل</label>' +
        '<textarea id="standaloneEditText" rows="9" style="width:100%;box-sizing:border-box;padding:9px 11px;border:1px solid #94a3b8;border-radius:8px;margin-bottom:12px;font-size:13px;line-height:1.6;white-space:pre-wrap;word-break:break-word;"></textarea>' +
        '<div style="display:flex;gap:8px;justify-content:flex-end;">' +
          '<button type="button" id="standaloneEditCancel" style="padding:7px 13px;border:1px solid #94a3b8;border-radius:8px;background:#fff;color:#0f172a;cursor:pointer;font-size:12px;">إلغاء</button>' +
          '<button type="button" id="standaloneEditSave" style="padding:7px 15px;border:none;border-radius:8px;background:#0284c7;color:#fff;font-weight:700;cursor:pointer;font-size:12px;">حفظ التعديل</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(modal);

    document.getElementById("standaloneEditCancel").addEventListener("click", function() {
      modal.style.display = "none";
    });

    document.getElementById("standaloneEditSave").addEventListener("click", async function() {
      const targetIdx = Number(document.getElementById("standaloneEditIdx").value);
      const activeItem = window.__currentEditingArchiveItem || ((Array.isArray(window.allArchiveCache) && targetIdx >= 0) ? window.allArchiveCache[targetIdx] : null);
      if (!activeItem) { modal.style.display = "none"; return; }

      const newName = (document.getElementById("standaloneEditName").value || "").trim();
      const rawText = document.getElementById("standaloneEditText").value || "";
      const cleanLines = rawText.split(/\r?\n/).map(s => s.trim()).filter(Boolean);

      if (newName) activeItem.archive_name = newName;
      activeItem.full_form_text = cleanLines.length ? cleanLines.join("\n") : rawText;
      activeItem.rows = [];

      const finalFormText = cleanLines.length ? cleanLines.join("\n") : rawText;
      activeItem.full_form_text = finalFormText;

      if (activeItem.__titleNode && newName) {
        activeItem.__titleNode.textContent = newName;
      }
      if (activeItem.__bodyNode) {
        activeItem.__bodyNode.style.display = "block";
        const existingBox = activeItem.__bodyNode.querySelector("[data-sa-form-text]") || activeItem.__bodyNode.firstElementChild;
        if (existingBox && !existingBox.querySelector("table") && existingBox.children.length === 0) {
          existingBox.textContent = finalFormText;
          existingBox.style.whiteSpace = "pre-wrap";
          existingBox.style.wordBreak = "break-word";
          existingBox.style.lineHeight = "1.55";
        } else {
          activeItem.__bodyNode.innerHTML = '<div data-sa-form-text="1" style="padding:8px;font-size:12px;color:#0f172a;white-space:pre-wrap;word-break:break-word;line-height:1.55;">' + finalFormText + '</div>';
        }
        if (activeItem.image_data && !activeItem.__bodyNode.querySelector(".sa-archived-form-img")) {
          const imgBox = document.createElement("div");
          imgBox.className = "sa-archived-form-img";
          imgBox.style.cssText = "padding:8px;border-top:1px solid #e2e8f0;background:#f8fafc;text-align:center;";
          imgBox.innerHTML = '<img src="' + activeItem.image_data + '" alt="صورة أمر التحرك" style="max-width:100%;max-height:320px;border-radius:8px;border:1px solid #cbd5e1;" />';
          activeItem.__bodyNode.appendChild(imgBox);
        }
      }

      const keysToSave = new Set();
      if (activeItem.id) keysToSave.add("sa_edit_id_" + String(activeItem.id));
      if (activeItem.archive_name) keysToSave.add("sa_edit_name_" + String(activeItem.archive_name).trim());
      if (activeItem.op_number && activeItem.op_number !== "غير_محدد") keysToSave.add("sa_edit_op_" + String(activeItem.op_number).trim());
      keysToSave.add("sa_edit_idx_" + String(targetIdx));

      const overrideObj = {
        archive_name: activeItem.archive_name,
        full_form_text: activeItem.full_form_text,
        rows: []
      };

      try {
        keysToSave.forEach(k => localStorage.setItem(k, JSON.stringify(overrideObj)));
      } catch (_) {}

      try {
        if (activeItem.id && !String(activeItem.id).startsWith("card_")) {
          await fetch("/api/standalone/archive/update", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              id: activeItem.id,
              summary: activeItem.archive_name,
              payload: overrideObj
            })
          });
        }
      } catch (_) {}

      if (!activeItem.__fromDomOnly && typeof window.renderFilteredArchive === "function") {
        const searchEl = document.getElementById("standaloneArchiveSearch");
        window.renderFilteredArchive(searchEl ? searchEl.value : "");
      }
      modal.style.display = "none";
    });
  }

  window.__currentEditingArchiveItem = item;
  const initialText = item.full_form_text
    ? item.full_form_text
    : (Array.isArray(item.rows)
        ? item.rows.map(r => (r.label ? r.label + ": " : "") + (r.value || "")).join("\n")
        : "");

  document.getElementById("standaloneEditIdx").value = String(idx);
  document.getElementById("standaloneEditName").value = item.archive_name || item.op_number || "";
  document.getElementById("standaloneEditText").value = initialText;
  modal.style.display = "flex";
};

function getDeletedArchiveKeys() {
  try {
    const arr = JSON.parse(localStorage.getItem("sa_deleted_archive_keys") || "[]");
    return Array.isArray(arr) ? arr : [];
  } catch (_) {
    return [];
  }
}

function recordDeletedItem(item) {
  try {
    const keys = new Set(getDeletedArchiveKeys());
    if (item && item.id) keys.add("id:" + String(item.id));
    if (item && item.archive_name) keys.add("name:" + String(item.archive_name).trim());
    if (item && item.op_number && item.op_number !== "غير_محدد") keys.add("op:" + String(item.op_number).trim());
    localStorage.setItem("sa_deleted_archive_keys", JSON.stringify(Array.from(keys)));

    for (let i = localStorage.length - 1; i >= 0; i--) {
      const k = localStorage.key(i);
      if (!k || k === "sa_deleted_archive_keys" || k.startsWith("sa_edit_")) continue;
      const val = localStorage.getItem(k) || "";
      if (!val) continue;
      if ((item && item.id && val.includes(String(item.id))) || (item && item.archive_name && val.includes(String(item.archive_name)))) {
        try {
          const parsed = JSON.parse(val);
          if (Array.isArray(parsed)) {
            const filtered = parsed.filter(entry => {
              const s = JSON.stringify(entry || "");
              return !(item.id && s.includes(String(item.id))) && !(item.archive_name && s.includes(String(item.archive_name)));
            });
            localStorage.setItem(k, JSON.stringify(filtered));
          } else if (parsed && typeof parsed === "object") {
            const s = JSON.stringify(parsed);
            if ((item.id && s.includes(String(item.id))) || (item.archive_name && s.includes(String(item.archive_name)))) {
              localStorage.removeItem(k);
            }
          }
        } catch (_) {}
      }
    }
  } catch (_) {}
}

window.deleteStandaloneArchiveItem = async function(encodedIdx, triggerBtn) {
  const idx = Number(encodedIdx);
  let item = (Array.isArray(window.allArchiveCache) && idx >= 0 && window.allArchiveCache[idx])
    ? window.allArchiveCache[idx]
    : null;

  let cardEl = null;
  if (triggerBtn && triggerBtn.closest) {
    cardEl = triggerBtn.closest(".standalone-arch-entry") || (triggerBtn.parentElement && triggerBtn.parentElement.parentElement);
  }

  if (!item && cardEl) {
    const titleNode = cardEl.querySelector(".standalone-op-toggle span") || cardEl.querySelector("button span");
    const bodyNode = cardEl.querySelector('[id^="arch_body_"]');
    const rawId = (bodyNode && bodyNode.id) ? bodyNode.id.replace("arch_body_", "") : "";
    item = {
      id: rawId,
      archive_name: titleNode ? titleNode.textContent.trim() : ""
    };
  }

  if (!item) return;

  const title = (typeof stripOuterPunct === "function" ? stripOuterPunct(item.archive_name) : item.archive_name)
    || item.op_number
    || ("سجل #" + (idx + 1));

  if (!confirm("هل أنت متأكد من حذف الأمر المحفوظ: " + title + " ؟")) return;

  recordDeletedItem(item);

  try {
    if (item.id && !String(item.id).startsWith("card_")) {
      await fetch("/api/standalone/archive/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: item.id })
      });
    }
  } catch (_) {}

  if (Array.isArray(window.allArchiveCache) && idx >= 0 && idx < window.allArchiveCache.length) {
    window.allArchiveCache.splice(idx, 1);
  }
  if (cardEl && cardEl.parentNode) {
    cardEl.parentNode.removeChild(cardEl);
  }

  if (typeof window.renderFilteredArchive === "function") {
    const searchEl = document.getElementById("standaloneArchiveSearch");
    window.renderFilteredArchive(searchEl ? searchEl.value : "");
  }
};

function applyOverridesToArchiveList(list) {
  if (!Array.isArray(list)) return [];
  const deletedSet = new Set(getDeletedArchiveKeys());
  return list.filter(it => {
    if (!it) return false;
    if (it.id && deletedSet.has("id:" + String(it.id))) return false;
    if (it.archive_name && deletedSet.has("name:" + String(it.archive_name).trim())) return false;
    if (it.op_number && deletedSet.has("op:" + String(it.op_number).trim())) return false;
    return true;
  }).map((it, i) => {
    try {
      const candidateKeys = [
        it.id ? ("sa_edit_id_" + String(it.id)) : null,
        it.archive_name ? ("sa_edit_name_" + String(it.archive_name).trim()) : null,
        (it.op_number && it.op_number !== "غير_محدد") ? ("sa_edit_op_" + String(it.op_number).trim()) : null,
        "sa_edit_idx_" + String(i)
      ].filter(Boolean);
      for (const ck of candidateKeys) {
        const rawOv = localStorage.getItem(ck);
        if (rawOv) {
          const parsed = JSON.parse(rawOv);
          if (parsed && typeof parsed === "object") {
            if (parsed.archive_name) it.archive_name = parsed.archive_name;
            if (typeof parsed.full_form_text === "string") it.full_form_text = parsed.full_form_text;
            if (Array.isArray(parsed.rows)) it.rows = parsed.rows;
            break;
          }
        }
      }
    } catch (_) {}
    return it;
  });
}

(function syncArchiveOverridesPeriodically() {
  if (window.__archiveOverridesSyncInterval) return;
  window.__archiveOverridesSyncInterval = setInterval(function() {
    if (Array.isArray(window.allArchiveCache) && window.allArchiveCache.length) {
      const beforeLen = window.allArchiveCache.length;
      const beforeSnap = JSON.stringify(window.allArchiveCache.map(x => [x && x.id, x && x.archive_name, x && x.full_form_text]));
      window.allArchiveCache = applyOverridesToArchiveList(window.allArchiveCache);
      const afterSnap = JSON.stringify(window.allArchiveCache.map(x => [x && x.id, x && x.archive_name, x && x.full_form_text]));
      if (beforeLen !== window.allArchiveCache.length || beforeSnap !== afterSnap) {
        if (typeof window.renderFilteredArchive === "function") {
          const s = document.getElementById("standaloneArchiveSearch");
          window.renderFilteredArchive(s ? s.value : "");
        }
      }
    }
  }, 400);
})();

function renderFilteredArchive(queryText) {
    const q = stripOuterPunct(queryText).toLowerCase();
    const ui = ensureArchiveUi();

    const matches = !q
      ? allArchiveCache
      : allArchiveCache.filter((item) => {
          const hay = [
            item.archive_name,
            item.op_number,
            item.reg_number,
            item.mission_leader,
            item.full_form_text
          ].join(" ").toLowerCase();
          return hay.indexOf(q) !== -1;
        });

    if (ui.badge) ui.badge.textContent = String(matches.length);

    if (!matches.length) {
      ui.itemsContainer.innerHTML = `<div style="padding:12px;text-align:center;color:#64748b;font-size:13px;">لا توجد سجلات مطابقة في الأرشيف.</div>`;
      return;
    }

    const autoExpand = Boolean(q);

    ui.itemsContainer.innerHTML = matches.map((it, idx) => {
      const displayTitle = stripOuterPunct(it.archive_name) && stripOuterPunct(it.archive_name) !== "غير_محدد"
        ? stripOuterPunct(it.archive_name)
        : (stripOuterPunct(it.op_number) && stripOuterPunct(it.op_number) !== "غير_محدد" ? stripOuterPunct(it.op_number) : ("سجل #" + (idx + 1)));

      const detailDisplay = autoExpand ? "block" : "none";
      const rowsHtml = (Array.isArray(it.rows) && it.rows.length)
        ? it.rows.map(r => `
            <div style="display:flex;border-bottom:1px solid #cbd5e1;font-size:12px;">
              <div style="width:36%;background:#cceeff;color:#0c4a6e;font-weight:700;padding:7px 9px;border-left:1px solid #7dd3fc;">${r.label}</div>
              <div style="width:64%;background:#ffffff;color:#0f172a;padding:7px 9px;white-space:pre-wrap;word-break:break-word;line-height:1.55;">${r.value || ""}</div>
            </div>
          `).join("")
        : `<div style="padding:8px;font-size:12px;color:#0f172a;white-space:pre-wrap;word-break:break-word;line-height:1.55;">${it.full_form_text || ""}</div>`;

      return `
        <div class="standalone-arch-entry" style="border:1px solid #94a3b8;border-radius:9px;margin-bottom:10px;overflow:hidden;background:#ffffff;">
          <div style="display:flex;align-items:center;justify-content:space-between;gap:8px;padding:8px 12px;background:#cceeff;color:#0c4a6e;"><button type="button" class="standalone-op-toggle" data-target="arch_body_${it.id}" style="flex:1;display:flex;align-items:center;justify-content:space-between;gap:8px;padding:2px 0;background:transparent;color:#0c4a6e;border:none;cursor:pointer;text-align:right;font-weight:700;font-size:13px;"><span>${displayTitle}</span><span style="font-size:11px;color:#0369a1;">${autoExpand ? "إخفاء النموذج ▲" : "عرض النموذج ▼"}</span></button>${it.__isDup ? '<span style="padding:2px 7px;border-radius:999px;background:#fef2f2;color:#b91c1c;border:1px solid #fecaca;font-size:10.5px;font-weight:700;flex-shrink:0;">مكرر</span>' : ''}
<button type="button" data-edit-idx="${it.__rawIdx}" class="sa-edit-btn" style="padding:4px 10px;border:none;border-radius:6px;background:#0284c7;color:#fff;font-size:11.5px;font-weight:700;cursor:pointer;flex-shrink:0;">تعديل</button>
<button type="button" data-del-idx="${it.__rawIdx}" class="sa-del-btn" style="padding:4px 10px;border:none;border-radius:6px;background:${it.__isDup ? '#dc2626' : '#ef4444'};color:#fff;font-size:11.5px;font-weight:700;cursor:pointer;flex-shrink:0;">حذف</button></div>
          <div id="arch_body_${it.id}" style="display:${detailDisplay};background:#ffffff;">${(() => {
            let imgSrc = it.image_data || (it.payload && it.payload.image_data) || "";
            if (!imgSrc) {
              try {
                const k1 = it.archive_name ? localStorage.getItem("sa_img_" + String(it.archive_name).trim()) : "";
                const k2 = (it.op_number && it.op_number !== "غير_محدد") ? localStorage.getItem("sa_img_" + String(it.op_number).trim()) : "";
                imgSrc = k1 || k2 || "";
              } catch (_) {}
            }
            return imgSrc ? '<div class="sa-archived-form-img" style="padding:8px;border-top:1px solid #e2e8f0;background:#f8fafc;text-align:center;"><img src="' + imgSrc + '" alt="صورة أمر التحرك" style="max-width:100%;max-height:320px;border-radius:8px;border:1px solid #cbd5e1;" /></div>' : "";
          })()}
            ${rowsHtml}
          </div>
        </div>
      `;
    }).join("");

    
ui.itemsContainer.querySelectorAll(".sa-edit-btn").forEach((btn) => {
  btn.addEventListener("click", function(ev) {
    ev.stopPropagation();
    window.editStandaloneArchiveItem(this.getAttribute("data-edit-idx"), this);
  });
});
ui.itemsContainer.querySelectorAll(".sa-del-btn").forEach((btn) => {
  btn.addEventListener("click", function(ev) {
    ev.stopPropagation();
    window.deleteStandaloneArchiveItem(this.getAttribute("data-del-idx"), this);
  });
});

ui.itemsContainer.querySelectorAll(".standalone-op-toggle").forEach((btn) => {
      btn.addEventListener("click", function() {
        const targetId = this.getAttribute("data-target");
        const bodyEl = document.getElementById(targetId);
        if (!bodyEl) return;
        const isOpen = bodyEl.style.display !== "none";
        bodyEl.style.display = isOpen ? "none" : "block";
        const rightSpan = this.querySelectorAll("span")[1];
        if (rightSpan) rightSpan.textContent = isOpen ? "عرض النموذج ▼" : "إخفاء النموذج ▲";
      });
    });
  }

  async function refreshArchiveView(latestRec) {
    const localList = JSON.parse(localStorage.getItem(ARCH_KEY) || "[]");
    let serverList = [];
    try {
      const r = await fetch(API_BASE + "/api/archive");
      if (r.ok) {
        const d = await r.json();
        if (Array.isArray(d.items)) serverList = d.items;
        else if (Array.isArray(d.records)) serverList = d.records;
        else if (Array.isArray(d)) serverList = d;
      }
    } catch (_) {}

    const combined = [];
    const seen = new Set();

    const normalizeItem = (it) => {
      if (!it) return null;
      const payload = it.payload || it;
      let rawRows = Array.isArray(payload.rows) && payload.rows.length
        ? payload.rows
        : (payload.fields && typeof payload.fields === "object"
            ? Object.entries(payload.fields).map(([k, v]) => ({ label: k, value: v }))
            : []);

      const valMap = new Map();
      ORDERED_SPECS.forEach((sp) => valMap.set(sp.key, ""));
      rawRows.forEach((r) => {
        const cLbl = stripOuterPunct(r.label);
        const cVal = isNoiseValue(r.value) ? "" : stripOuterPunct(r.value);
        if (!cLbl || NOISE_RX.some((x) => x.test(cLbl))) return;
        const found = findSpecByLabel(cLbl);
        if (found && cVal && !valMap.get(found.spec.key)) {
          valMap.set(found.spec.key, cVal);
        }
      });

      const rows = ORDERED_SPECS.map((sp, idx) => ({
        key: sp.key,
        label: sp.label,
        value: valMap.get(sp.key) || "",
        rank: idx
      }));

      const keys = extractKeyFields(rows);
      const archName = stripOuterPunct(payload.archive_name || it.archive_name || keys.archiveTitleName);
      const opNum = stripOuterPunct(payload.op_number || it.op_number || keys.opNumber);
      const regNum = stripOuterPunct(payload.reg_number || it.reg_number || keys.regNumber);
      const leader = stripOuterPunct(payload.mission_leader || it.mission_leader || keys.missionLeader);
      const fullText = rows.map((r) => `${r.label}: ${r.value}`).join("\n");
      const id = it.id || payload.id || Date.now();
      const dedupKey = `${archName}::${opNum}::${fullText.slice(0, 80)}`;
      if (seen.has(dedupKey)) return null;
      seen.add(dedupKey);

      return {
        id,
        archive_name: archName,
        op_number: opNum,
        reg_number: regNum,
        mission_leader: leader,
        rows,
        full_form_text: fullText
      };
    };

    if (latestRec) {
      const n = normalizeItem(latestRec);
      if (n) combined.push(n);
    }
    localList.forEach((x) => {
      const n = normalizeItem(x);
      if (n) combined.push(n);
    });
    serverList.forEach((x) => {
      const n = normalizeItem(x);
      if (n) combined.push(n);
    });

    allArchiveCache = combined;
    const ui = ensureArchiveUi();
    renderFilteredArchive(ui.searchInput ? ui.searchInput.value : "");
  }

  let pdfExportLockUntil = 0;

  window.exportFormAsImagePdf = function() {
    const now = Date.now();
    if (now < pdfExportLockUntil) return;
    pdfExportLockUntil = now + 1500;

    const rows = collectOrderedRows();
    const keys = extractKeyFields(rows);
    const fname = `${sanitizeFileName(`${keys.missionLeader}_${keys.opNumber}`, "order")}.pdf`;
    const docTitle = `أمر تحرك — ${keys.missionLeader} (${keys.opNumber})`;

    notify("جاري توليد ملف PDF باسم: " + fname, "#0284c7");
    const blob = generateRealPdfBlob(rows, docTitle);

    if (window.AndroidBridge && typeof window.AndroidBridge.saveBase64File === "function") {
      const fr = new FileReader();
      fr.onload = () => {
        try {
          window.AndroidBridge.saveBase64File(fr.result || "", fname, "application/pdf");
          notify("تم حفظ ملف PDF باسم: " + fname, "#15803d");
        } catch (e) {
          notify("خطأ في حفظ PDF: " + e.message, "#b91c1c");
        }
      };
      fr.readAsDataURL(blob);
    } else {
      const u = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = u;
      a.download = fname;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(u), 2000);
      notify("تم إنشاء ملف PDF باسم: " + fname, "#15803d");
    }
  };

  window.saveCurrentOrderToArchive = async function() {
    const rows = collectOrderedRows();
    const keys = extractKeyFields(rows);
    const archiveName = keys.archiveTitleName;
    const fullText = rows.map((r) => `${r.label}: ${r.value}`).join("\n");
    const fieldsObj = {};
    rows.forEach((r) => { fieldsObj[r.label] = r.value; });

    const rec = {
      id: Date.now(),
      created_at: new Date().toLocaleString("ar"),
      archive_name: archiveName,
      title: archiveName,
      target_against: archiveName,
      op_number: keys.opNumber,
      reg_number: keys.regNumber,
      mission_leader: keys.missionLeader,
      rows,
      full_form_text: fullText,
      summary: `${archiveName} (${keys.opNumber})`,
      fields: fieldsObj,
      formatted_text: fullText,
      image_data_url: window.__lastUploadedImageDataUrl || ""
    };

    try {
      const localList = JSON.parse(localStorage.getItem(ARCH_KEY) || "[]");
      localList.unshift(rec);
      localStorage.setItem(ARCH_KEY, JSON.stringify(localList));
    } catch (_) {}

    try {
      if (rec && typeof rec === "object") {
        const imgKey = rec.archive_name || rec.op_number || rec.id;
        const capImg = rec.image_data || window.captureMovementFormImageDataUrl();
        if (capImg && imgKey) {
          try { localStorage.setItem("sa_img_" + String(imgKey).trim(), capImg); } catch (_) {}
        }
        const lightweightRec = Object.assign({}, rec);
        delete lightweightRec.image_data;
        if (lightweightRec.payload && typeof lightweightRec.payload === "object") {
          lightweightRec.payload = Object.assign({}, lightweightRec.payload);
          delete lightweightRec.payload.image_data;
        }
        try {
          const curLocal = JSON.parse(localStorage.getItem(ARCH_KEY) || "[]");
          const arr = Array.isArray(curLocal) ? curLocal : [];
          arr.unshift(lightweightRec);
          localStorage.setItem(ARCH_KEY, JSON.stringify(arr.slice(0, 200)));
        } catch (_) {}
      }
      await fetch(API_BASE + "/api/archive/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(rec)
      });
    } catch (_) {}

    await refreshArchiveView(rec);
    notify(`تم حفظ الأمر في الأرشيف باسم: ${archiveName}`, "#15803d");
  };

  document.addEventListener("click", function(ev) {
    const btn = ev && ev.target && ev.target.closest("button");
    if (!btn) return;
    if (btn.classList.contains("standalone-op-toggle")) return;
    const txt = btn.textContent || "";
    if (btn.id === "exportFormImagePdfBtn" || txt.indexOf("PDF") !== -1) {
      ev.preventDefault();
      ev.stopPropagation();
      ev.stopImmediatePropagation();
      window.exportFormAsImagePdf();
    } else if (btn.id === "saveArchiveBtnMain" || txt.indexOf("الأرشيف") !== -1) {
      ev.preventDefault();
      ev.stopPropagation();
      ev.stopImmediatePropagation();
      window.saveCurrentOrderToArchive();
    }
  }, true);

  refreshArchiveView(null);
  notify("النسخة المستقلة جاهزة — عرض الحقول الثابتة بدقة دون تخمين", "#0284c7");
})();
</script>
"""

orig_index_func = app.view_functions.get("index")

def standalone_exact_index():
    resp = orig_index_func() if orig_index_func else make_response("")
    if not hasattr(resp, "get_data"):
        resp = make_response(resp)
    html = resp.get_data(as_text=True)
    if "</body>" in html:
        # CLOUD_GATEWAY_TOPBAR_INJECTED
        cloud_bar_html = '\n<style id="awamer-cloud-clean-style">\n  #awamer-cloud-bar-wrap {\n    width: 100%;\n    box-sizing: border-box;\n    border-radius: 8px;\n    overflow: hidden;\n    margin-bottom: 10px;\n    background: #0f172a;\n    color: #f8fafc;\n    font-family: system-ui, -apple-system, sans-serif;\n    border-bottom: 1px solid #334155;\n  }\n  #awamer-cloud-top {\n    display: flex;\n    align-items: center;\n    justify-content: space-between;\n    padding: 6px 10px;\n    gap: 8px;\n    font-size: 12px;\n  }\n  #awamer-cloud-top .aw-label {\n    white-space: nowrap;\n    overflow: hidden;\n    text-overflow: ellipsis;\n  }\n  #awamer-cloud-toggle {\n    flex-shrink: 0;\n    white-space: nowrap;\n    background: #1e293b;\n    color: #38bdf8;\n    border: 1px solid #38bdf8;\n    border-radius: 5px;\n    padding: 4px 10px;\n    font-size: 11px;\n    font-weight: 600;\n  }\n  #awamer-cloud-drawer {\n    display: none;\n    padding: 8px 10px 10px;\n    background: #1e293b;\n    border-top: 1px solid #334155;\n  }\n  #awamer-cloud-drawer.open {\n    display: block;\n  }\n  #awamer-cloud-drawer input {\n    display: block;\n    width: 100%;\n    box-sizing: border-box;\n    padding: 7px 9px;\n    margin-bottom: 7px;\n    border-radius: 6px;\n    border: 1px solid #475569;\n    background: #0f172a;\n    color: #ffffff;\n    font-size: 12px;\n  }\n  #awamer-cloud-drawer .aw-actions {\n    display: flex;\n    align-items: center;\n    justify-content: space-between;\n    gap: 8px;\n  }\n  #awamer-cloud-save {\n    white-space: nowrap;\n    background: #0284c7;\n    color: #ffffff;\n    border: none;\n    border-radius: 6px;\n    padding: 6px 14px;\n    font-size: 12px;\n    font-weight: 700;\n  }\n</style>\n<div id="awamer-cloud-bar-wrap" dir="rtl">\n  <div id="awamer-cloud-top">\n    <span class="aw-label">البوابة السحابية: <strong id="awCloudStateText" style="color:#fbbf24;">غير مضبوطة</strong></span>\n    <button id="awamer-cloud-toggle" type="button">إعداد الرابط والرمز</button>\n  </div>\n  <div id="awamer-cloud-drawer">\n    <input id="cloudGatewayUrlInput" type="url" placeholder="رابط البوابة السحابية (https://...)" />\n    <input id="cloudAccessCodeInput" type="password" placeholder="رمز الوصول (Access Code)" />\n    <div class="aw-actions">\n      <button id="awamer-cloud-save" type="button">حفظ</button>\n      <span id="cloudStatusBadge" style="font-size:11px;color:#cbd5e1;"></span>\n    </div>\n  </div>\n</div>\n<script id="awamer-cloud-clean-script">\n(function(){\n  const U_KEY = "awamer_cloud_gateway_url";\n  const C_KEY = "awamer_cloud_access_code";\n  function getUrl(){ return (localStorage.getItem(U_KEY) || "").trim().replace(/\\/+$/,""); }\n  function getCode(){ return (localStorage.getItem(C_KEY) || "").trim(); }\n  window.getCloudGatewayConfig = function(){ return { url: getUrl(), code: getCode() }; };\n\n  function refreshState(){\n    const el = document.getElementById("awCloudStateText");\n    const ready = Boolean(getUrl() && getCode());\n    if (el){\n      el.textContent = ready ? "متصلة بالرمز ✓" : "أدخل الرابط والرمز";\n      el.style.color = ready ? "#4ade80" : "#fbbf24";\n    }\n  }\n\n  function setup(){\n    const btn = document.getElementById("awamer-cloud-toggle");\n    const drawer = document.getElementById("awamer-cloud-drawer");\n    const uIn = document.getElementById("cloudGatewayUrlInput");\n    const cIn = document.getElementById("cloudAccessCodeInput");\n    const saveBtn = document.getElementById("awamer-cloud-save");\n    const badge = document.getElementById("cloudStatusBadge");\n    if (uIn) uIn.value = getUrl();\n    if (cIn) cIn.value = getCode();\n    refreshState();\n    if (btn && drawer && !btn.dataset.ready){\n      btn.dataset.ready = "1";\n      btn.addEventListener("click", function(){ drawer.classList.toggle("open"); });\n    }\n    if (saveBtn && !saveBtn.dataset.ready){\n      saveBtn.dataset.ready = "1";\n      saveBtn.addEventListener("click", function(){\n        const cleanU = (uIn ? uIn.value : "").trim().replace(/\\/+$/,"");\n        const cleanC = (cIn ? cIn.value : "").trim();\n        localStorage.setItem(U_KEY, cleanU);\n        localStorage.setItem(C_KEY, cleanC);\n        if (uIn) uIn.value = cleanU;\n        refreshState();\n        if (badge){\n          badge.textContent = (cleanU && cleanC) ? "تم الحفظ ✓" : "يرجى إدخال الرابط والرمز";\n          badge.style.color = (cleanU && cleanC) ? "#4ade80" : "#fbbf24";\n        }\n        if (cleanU && cleanC && drawer) drawer.classList.remove("open");\n      });\n    }\n  }\n\n  if (document.readyState === "loading") {\n    document.addEventListener("DOMContentLoaded", setup);\n  } else {\n    setup();\n  }\n\n  const origFetch = window.fetch;\n  if (origFetch){\n    window.fetch = async function(input, init){\n      const cfg = window.getCloudGatewayConfig();\n      let urlStr = typeof input === "string" ? input : (input && input.url ? input.url : "");\n      if (cfg && cfg.url && cfg.code){\n        const isLocal = /^https?:\\/\\/(127\\.0\\.0\\.1|localhost)(:\\d+)?(\\/|$)/i.test(urlStr);\n        const isRel = urlStr.startsWith("/") || (!/^https?:\\/\\//i.test(urlStr) && urlStr.trim() !== "");\n        if (isLocal || isRel){\n          const cleanPath = isLocal\n            ? urlStr.replace(/^https?:\\/\\/(127\\.0\\.0\\.1|localhost)(:\\d+)?/i, "")\n            : (urlStr.startsWith("/") ? urlStr : ("/" + urlStr));\n          const targetUrl = cfg.url + cleanPath;\n          const nextInit = Object.assign({}, init || {});\n          const headers = Object.assign({}, nextInit.headers || {});\n          headers["X-Access-Code"] = cfg.code;\n          headers["Authorization"] = "Bearer " + cfg.code;\n          nextInit.headers = headers;\n          const resp = await origFetch(targetUrl, nextInit);\n          if (resp.status === 401 || resp.status === 403){\n            throw new Error("تم رفض رمز الوصول (" + resp.status + ") — الرمز غير صحيح أو تم إبطاله من الخادم.");\n          }\n          return resp;\n        }\n      }\n      return origFetch(input, init);\n    };\n  }\n})();\n</script>\n'
        if "</body>" in html:
            html = html.replace("</body>", cloud_bar_html + "\n" + INJECT_SCRIPT + "\n</body>", 1)
        else:
            html += cloud_bar_html + INJECT_SCRIPT
    else:
        html += INJECT_SCRIPT
    out = make_response(html)
    out.headers["Cache-Control"] = "no-store, no-cache, must-revalidate, max-age=0"
    return out

app.view_functions["index"] = standalone_exact_index

@app.route("/api/standalone/archive", methods=["GET"])
def standalone_archive_list():
    conn = sqlite3.connect(DB_PATH)
    cur = conn.cursor()
    cur.execute("SELECT id, created_at, summary, payload_json FROM standalone_orders ORDER BY id DESC")
    rows = cur.fetchall()
    conn.close()
    return jsonify({
        "ok": True,
        "items": [{"id": r[0], "created_at": r[1], "summary": r[2], "payload": json.loads(r[3] or "{}")} for r in rows]
    })


@app.route("/api/standalone/archive/delete", methods=["POST"])
def standalone_archive_delete():
    try:
        data = request.get_json(silent=True) or {}
        rec_id = str(data.get("id") or "").strip()
        if not rec_id:
            return jsonify({"ok": False, "error": "missing id"}), 400
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("DELETE FROM standalone_orders WHERE id = ?", (rec_id,))
        conn.commit()
        conn.close()
        return jsonify({"ok": True, "id": rec_id})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/standalone/archive/update", methods=["POST"])
def standalone_archive_update():
    try:
        data = request.get_json(silent=True) or {}
        rec_id = str(data.get("id") or "").strip()
        if not rec_id:
            return jsonify({"ok": False, "error": "missing id"}), 400
        summary = str(data.get("summary") or data.get("archive_name") or "").strip()
        payload_obj = data.get("payload") if isinstance(data.get("payload"), dict) else data
        conn = sqlite3.connect(DB_PATH)
        cur = conn.cursor()
        cur.execute("SELECT payload_json, summary FROM standalone_orders WHERE id = ?", (rec_id,))
        row = cur.fetchone()
        if row:
            existing_payload = {}
            try:
                existing_payload = json.loads(row[0] or "{}")
            except Exception:
                existing_payload = {}
            if isinstance(payload_obj, dict):
                existing_payload.update(payload_obj)
            new_summary = summary or row[1] or rec_id
            cur.execute(
                "UPDATE standalone_orders SET summary = ?, payload_json = ? WHERE id = ?",
                (new_summary, json.dumps(existing_payload, ensure_ascii=False), rec_id),
            )
            conn.commit()
        conn.close()
        return jsonify({"ok": True, "id": rec_id})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


# --- V2_ISOLATED_HOOK ---
try:
    from auth_and_archive import attach_security_and_archive
    if "app" in globals():
        attach_security_and_archive(app)
except Exception as _v2_err:
    print("V2 hook warning:", _v2_err)

if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5060"))
    app.run(host="0.0.0.0", port=port, debug=False)



