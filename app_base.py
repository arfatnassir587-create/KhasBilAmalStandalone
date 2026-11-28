import json
import uuid
import base64, io, json, os
from datetime import datetime
import requests
from flask import send_from_directory, Flask, jsonify, request
from PIL import Image

app = Flask(__name__)
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_FILE = os.path.join(BASE_DIR, "orders_log.jsonl")
UPLOAD_DIR = os.path.join(BASE_DIR, "uploads")
FIXED_FIELDS_FILE = os.path.join(BASE_DIR, "fixed_fields_config.json")
CFG_FILE = FIXED_FIELDS_FILE
os.makedirs(UPLOAD_DIR, exist_ok=True)
GEMINI_MODEL = "gemini-3.8-flash"

FIELDS = [
    ("movement_number", "رقم التحرك"),
    ("operational_number", "الرقم العملياتي"),
    ("registry_number", "رقم القيد بالسجل"),
    ("report_type", "نوع البلاغ"),
    ("day", "اليوم"),
    ("date", "التاريخ"),
    ("movement_time", "وقت التحرك"),
    ("court_prosecution", "المحكمة - النيابة"),
    ("reporter_name", "إسم المبلغ"),
    ("plaintiff", "(المدعي)طالب التنفيذ"),
    ("defendant", "(المدعى عليه)المنفذضده"),
    ("order_type", "نوع الأمر"),
    ("order_purpose", "الغرض من الأمر"),
    ("directive_issuer", "مُصدر التوجيه"),
    ("governorate", "المحافظة"),
    ("directorate_village", "المديرية - القرية"),
    ("street_subdistrict", "الشارع - العزلة"),
    ("neighborhood", "الحي"),
    ("nearest_landmark", "أقرب معلم"),
    ("vehicles_count", "عدد الوسائل"),
    ("vehicles_type", "نوع الوسائل"),
    ("vehicles_numbers", "أرقام الوسائل"),
    ("mission_commander", "قائد المهمة"),
    ("commander_rank", "رتبة قائد المهمة"),
    ("officers_count", "عدد الضباط"),
    ("soldiers_count", "عدد الأفراد"),
    ("female_police_count", "الشرطة النسائية"),
    ("force_notes", "ملاحظات قوة التحرك"),
    ("return_time", "وقت العودة"),
    ("return_day", "يوم العودة"),
    ("return_date", "تاريخ العودة"),
    ("results", "النتائج"),
    ("non_execution_reasons", "أسباب عدم التنفيذ"),
    ("return_notes", "ملاحظات العودة"),
]

DAYS = {
    "Monday": "الاثنين", "Tuesday": "الثلاثاء", "Wednesday": "الأربعاء",
    "Thursday": "الخميس", "Friday": "الجمعة", "Saturday": "السبت", "Sunday": "الأحد",
}

PROMPT = (
    "أنت مستخرج بيانات دقيق لوثائق الشرطة القضائية. استخرج فقط البيانات المكتوبة فعلياً في الصورة وأعد JSON صالحاً فقط.\n"
    "قاعدة صارمة: أي حقل فارغ أو غير مكتوب أو غير ظاهر في الصورة يجب أن تكون قيمته \"\" (سلسلة فارغة) تماماً. "
    "لا تخمّن، ولا تنقل قيمة من حقل إلى حقل آخر، ولا تضع أصفاراً أو تواريخ أو نصوصاً للحقول الفارغة.\n"
    "المفاتيح المطلوبة: " + ", ".join(k for k, _ in FIELDS if k not in ("day", "date", "movement_time"))
)

def default_cfg():
    return {k: {"enabled": False, "value": ""} for k, _ in FIELDS}


def load_cfg():
    base = default_cfg()
    if not os.path.exists(CFG_FILE):
        return base
    try:
        with open(CFG_FILE, "r", encoding="utf-8") as f:
            saved = json.load(f)
        if isinstance(saved, dict):
            for k in base:
                item = saved.get(k)
                if isinstance(item, dict):
                    base[k]["enabled"] = bool(item.get("enabled", False))
                    base[k]["value"] = "" if item.get("value") is None else str(item.get("value"))
                elif isinstance(item, str) and item.strip():
                    base[k]["enabled"] = True
                    base[k]["value"] = item.strip()
    except Exception:
        pass
    return base


def save_cfg(cfg):
    clean = default_cfg()
    for k in clean:
        item = (cfg or {}).get(k)
        if isinstance(item, dict):
            clean[k]["enabled"] = bool(item.get("enabled", False))
            clean[k]["value"] = "" if item.get("value") is None else str(item.get("value")).strip()
    with open(CFG_FILE, "w", encoding="utf-8") as f:
        json.dump(clean, f, ensure_ascii=False, indent=2)
    return clean


def now_parts(d="", dt="", tm=""):
    n = datetime.now()
    days_ar = [
        "الاثنين",
        "الثلاثاء",
        "الأربعاء",
        "الخميس",
        "الجمعة",
        "السبت",
        "الأحد",
    ]
    day_val = (d or "").strip() or days_ar[n.weekday()]
    date_val = (dt or "").strip() or n.strftime("%Y-%m-%d")
    h24 = n.hour
    period = "م" if h24 >= 12 else "ص"
    h12 = h24 % 12
    if h12 == 0:
        h12 = 12
    time_val = (tm or "").strip() or f"{h12:02d}:{n.strftime('%M')} {period}"
    return day_val, date_val, time_val


def build_data(raw, d, dt, tm, cfg):
    out = {k: "" for k, _ in FIELDS}
    empty_tokens = {
        "", "-", "--", "—", ".", "/", "0", "00",
        "غير مذكور", "غير محدد", "غير واضح", "لا يوجد", "فارغ",
        "null", "none", "n/a", "na"
    }
    for k, v in (raw or {}).items():
        if k in out and v is not None:
            s = str(v).strip()
            if s.lower() in empty_tokens:
                s = ""
            out[k] = s

    # الحقول الفارغة في الصورة تبقى فارغة في النموذج
    out["day"] = d
    out["date"] = dt
    out["movement_time"] = tm

    # تطبيق الحقول الثابتة المفعّلة من إعدادات التطبيق بشكل مستمر حتى إلغاء تحديدها
    active_cfg = cfg if isinstance(cfg, dict) else default_cfg()
    for k, rule in active_cfg.items():
        if k in out and isinstance(rule, dict) and rule.get("enabled") is True:
            fixed_val = "" if rule.get("value") is None else str(rule.get("value")).strip()
            out[k] = fixed_val

    # إبقاء رقم التحرك فارغاً افتراضياً وعدم نسخه من الرقم العملياتي
    if out.get("movement_number") and out.get("movement_number") == out.get("operational_number"):
        out["movement_number"] = ""

    return out


def render_msg(x):
    g = lambda k: (x.get(k) or "").strip()
    off = f"({g('officers_count')})" if g("officers_count") else "( )"
    sol = f"({g('soldiers_count')})" if g("soldiers_count") else "( )"
    fem = f"({g('female_police_count')})" if g("female_police_count") else "( )"
    return (
        f"*رقــــم التحـــرك ({g('movement_number')})*\n\n"
        f"*الرقم العمـلياتي ({g('operational_number')})* \n"
        f"ــــــــــــــــــــــــــــــــــــــــــ\n"
        f"رقم القيد بالسجل ({g('registry_number')})\n"
        f"نوع البلاغ | {g('report_type')}\n"
        f"اليوم | {g('day')}\n"
        f"التاريخ | {g('date')}\n"
        f"وقت التحرك | {g('movement_time')}\n"
        f"المحكمة - النيابة | {g('court_prosecution')}\n"
        f"ـــــــــــــــــــــــــــــــــــــــــــــ \n"
        f"إسم المبلغ | {g('reporter_name')}\n"
        f"ـــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"*أطـــراف الـــقــضـــيـــة*\n"
        f"ــــــــــــــــــــــــــــــــــــــــــ\n"
        f"(المدعي)طالب التنفيذ | {g('plaintiff')}\n"
        f"(المدعى عليه)المنفذضده | {g('defendant')}\n"
        f"ــــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"نـــوع الأمـــــر | {g('order_type')}\n\n"
        f"الغـرض مــن الأمـــر | {g('order_purpose')}\n"
        f"ــــــــــــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"مُصدر التوجيه | {g('directive_issuer')}\n"
        f"ـــــــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"*الموقع المتحرك إليه*\n"
        f"ـــــــــــــــــــــــــــــــــــــــــ\n"
        f"المحافظة | {g('governorate')}\n"
        f"المديرية - القرية | {g('directorate_village')}\n"
        f"الشارع - العزلة | {g('street_subdistrict')}\n"
        f"الــحــــي | {g('neighborhood')}\n"
        f"أقـرب معلم | {g('nearest_landmark')}\n"
        f"ــــــــــــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"*الــــوســــائـــل*\n"
        f"ــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"عدد الوسائل | {g('vehicles_count')}\n\n"
        f"نوع الوسائل | {g('vehicles_type')}\n\n"
        f"أرقام الوسائل | {g('vehicles_numbers')}\n\n"
        f"ــــــــــــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"*قــــــــوة الـــــتـــــحـــرك*\n"
        f"ـــــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"قــائد الــمــهــمـة | {g('mission_commander')}\n"
        f"رتبة قائد المهمة | {g('commander_rank')}\n"
        f"عدد الضباط | {off}\n"
        f"عدد الأفراد | {sol}\n"
        f"الشرطة النسائية | {fem}\n"
        f"ملاحظات | {g('force_notes')}\n"
        f"ــــــــــــــــــــــــــــــــــــــــــ\n"
        f"*نـــتــــائــج الــعــــودة*\n"
        f"ـــــــــــــــــــــــــــــــــــــــــــــ\n"
        f"وقت العودة | {g('return_time')}\n"
        f"اليوم | {g('return_day')}\n"
        f"التاريخ | {g('return_date')}\n"
        f"النتائج | {g('results')}\n"
        f"أسباب عدم التنفيذ | {g('non_execution_reasons')}\n"
        f"ملاحظات | {g('return_notes')}"
    )

import time

import time

import time
def extract_gemini(img_path):
    key = os.environ.get('GEMINI_API_KEY', '').strip()
    if not key:
        raise RuntimeError('GEMINI_API_KEY missing')
    im = Image.open(img_path).convert('RGB')
    im.thumbnail((1800, 1800))
    buf = io.BytesIO()
    im.save(buf, format='JPEG', quality=88, optimize=True)
    b64 = base64.b64encode(buf.getvalue()).decode('utf-8')
    body = {'contents': [{'parts': [{'text': PROMPT}, {'inline_data': {'mime_type': 'image/jpeg', 'data': b64}}]}], 'generationConfig': {'temperature': 0.1, 'response_mime_type': 'application/json'}}
    err = ''
    for m in ['gemini-flash-lite-latest', 'gemini-3.6-flash', GEMINI_MODEL, 'gemini-flash-latest']:
        u = f'https://generativelanguage.googleapis.com/v1beta/models/{m}:generateContent?key={key}'
        for d in (1,):
            try:
                r = requests.post(u, json=body, timeout=60)
            except requests.exceptions.RequestException as ex:
                err = f'{m} net: {ex}'
                time.sleep(d)
                continue
            if r.status_code == 200:
                return json.loads(r.json()['candidates'][0]['content']['parts'][0]['text'])
            err = f'{m} {r.status_code}: {r.text[:200]}'
            if r.status_code == 404:
                break
            if r.status_code in (503, 429, 500):
                time.sleep(d)
                continue
            raise RuntimeError(err)
    raise RuntimeError(err)

@app.route("/api/settings/fixed-fields", methods=["GET"])
def get_fixed():
    cfg = load_cfg()
    return jsonify({"success": True, "fields": [
        {"key": k, "label": lbl, "enabled": cfg[k]["enabled"], "value": cfg[k]["value"]}
        for k, lbl in FIELDS
    ]})

@app.route("/api/settings/fixed-fields", methods=["POST"])
def set_fixed():
    p = request.get_json(silent=True) or {}
    upd = p.get("fields", p)
    if not isinstance(upd, dict):
        return jsonify({"success": False, "error": "بيانات غير صالحة"}), 400
    cfg = load_cfg()
    for k, r in upd.items():
        if k in cfg and isinstance(r, dict):
            if "enabled" in r: cfg[k]["enabled"] = bool(r["enabled"])
            if "value" in r: cfg[k]["value"] = str(r["value"] or "")
    save_cfg(cfg)
    return jsonify({"success": True, "fields": cfg})

@app.route("/api/settings/fixed-fields/reset", methods=["POST"])
def reset_fixed():
    k = (request.get_json(silent=True) or {}).get("key")
    cfg = load_cfg()
    if k:
        if k not in cfg:
            return jsonify({"success": False, "error": "حقل غير موجود"}), 404
        cfg[k]["enabled"], cfg[k]["value"] = False, ""
    else:
        cfg = default_cfg()
    save_cfg(cfg)
    return jsonify({"success": True, "fields": cfg})

@app.route("/api/extract", methods=["POST"])
def extract():
    if "image" not in request.files or not request.files["image"].filename:
        return jsonify({"success": False, "error": "أرفق صورة بالحقل image"}), 400
    f = request.files["image"]
    path = os.path.join(UPLOAD_DIR, f.filename)
    f.save(path)
    try:
        d, dt, tm = now_parts(request.form.get("day", ""), request.form.get("date", ""), request.form.get("movement_time", ""))
        data = build_data(extract_gemini(path), d, dt, tm, load_cfg())
        msg = render_msg(data)
        with open(LOG_FILE, "a", encoding="utf-8") as lf:
            lf.write(json.dumps({"logged_at": datetime.now().isoformat(), "fields": data, "formatted_text": msg}, ensure_ascii=False) + "\n")
        return jsonify({"success": True, "fields": data, "formatted_text": msg, "log_file": LOG_FILE})
    except Exception as e:
        return jsonify({"success": False, "error": str(e)}), 500
    finally:
        if os.path.exists(path):
            os.remove(path)

@app.route("/api/logs", methods=["GET"])
def logs():
    if not os.path.exists(LOG_FILE):
        return jsonify({"success": True, "logs": []})
    with open(LOG_FILE, "r", encoding="utf-8") as lf:
        items = [json.loads(line) for line in lf if line.strip()]
    return jsonify({"success": True, "count": len(items), "logs": items})

@app.route("/", methods=["GET"])
def index():
    html = """<!doctype html>
<html lang="ar" dir="rtl">
<head>
  <meta charset="utf-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1" />
  <title>خاص بالعمل</title>
  <style>


body { font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 14px; background: #f4f6f9; color: #111; }
    .card { background: #fff; border-radius: 12px; padding: 14px; margin-bottom: 14px; box-shadow: 0 1px 4px rgba(0,0,0,.08); }
    h2 { margin: 0 0 10px; font-size: 18px; }
    button { background: #0f4c81; color: #fff; border: 0; border-radius: 8px; padding: 10px 14px; font-size: 14px; cursor: pointer; }
    button.sec { background: #5c6b73; }
    button.ok { background: #1e7e34; }
    textarea.out { width: 100%; min-height: 240px; font-family: monospace; font-size: 13px; padding: 10px; border-radius: 8px; border: 1px solid #ccc; box-sizing: border-box; }
    .row { display: flex; gap: 8px; align-items: center; margin-bottom: 8px; flex-wrap: wrap; }
    .row label.lbl { min-width: 155px; font-size: 13px; font-weight: 600; }
    .row input[type="text"] { flex: 1; min-width: 140px; padding: 7px 9px; border: 1px solid #ccc; border-radius: 6px; font-size: 13px; }
    .status { font-size: 13px; margin-top: 8px; color: #0f4c81; white-space: pre-wrap; }
    .actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 10px; }
  </style>

    <style id="devBadgeFixStyle">
      .topbar {
        display: flex !important;
        flex-direction: row !important;
        justify-content: space-between !important;
        align-items: center !important;
        gap: 8px !important;
        margin-bottom: 10px !important;
        padding: 6px 10px !important;
        background: linear-gradient(135deg, #0b3c5d, #1d6fa5) !important;
        border-radius: 10px !important;
        direction: ltr !important;
      }
      .topbar .app-title {
        font-size: 13px !important;
        font-weight: 700 !important;
        color: #ffffff !important;
        white-space: nowrap !important;
      }
      .topbar .dev-badge {
        font-family: 'Amiri', 'Cairo', 'Tajawal', system-ui, sans-serif !important;
        font-size: 9.5px !important;
        font-weight: 600 !important;
        line-height: 1.2 !important;
        color: #fef08a !important;
        background: rgba(255, 255, 255, 0.10) !important;
        border: 1px solid rgba(254, 240, 138, 0.35) !important;
        padding: 2px 7px !important;
        border-radius: 999px !important;
        white-space: nowrap !important;
        max-width: 68% !important;
        overflow: hidden !important;
        text-overflow: ellipsis !important;
      }
    </style>

</head>
<body>
  <span id="programmerCreditBadge" style="display:inline-flex;align-items:center;padding:3px 9px;border:1.5px solid #eab308;border-radius:7px;background:rgba(250,204,21,0.16);color:#111827;font-size:11px;font-weight:700;line-height:1.3;white-space:nowrap;flex-shrink:0;">تصميم المبرمج / عرفات ناصر علي الراعي</span><span class="app-title" dir="rtl">خاص بالعمل</span></div>

  <div class="card">
    <h2>استخراج بيانات النموذج</h2>
    <div class="row">
      <input type="file" id="imgInput" accept="image/*" />
      <button type="button" id="extractBtn" onclick="doExtract()">استخراج البيانات</button>
    </div>
    <div class="status" id="extractStatus"></div>
    <div class="actions">
      <button type="button" class="ok" onclick="copyResult()">نسخ النص المنسق</button>
    </div>
    <br />
    <textarea class="out" id="formattedOut" placeholder="سيظهر النص المنسق هنا..."></textarea>
  </div>

  <div class="card">
    <h2>إعدادات الحقول الثابتة (34 حقلاً)</h2>
    <p style="font-size:12px;color:#555;margin:0 0 10px;">حدّد الحقل واكتب قيمته ليبقى ثابتاً في كل استخراج حتى تلغي تحديده.</p>
    <div id="fixedList"></div>
    <div class="actions">
      <button type="button" class="ok" onclick="saveFixed()">حفظ الإعدادات الثابتة</button>
      <button type="button" class="sec" onclick="resetFixed()">إلغاء الكل</button>
    </div>
    <div class="status" id="fixedStatus"></div>
  </div>

<script>
const FIELD_LABELS = [
  ["movement_number", "رقم التحرك"],
  ["operational_number", "الرقم العملياتي"],
  ["registry_number", "رقم القيد بالسجل"],
  ["report_type", "نوع البلاغ"],
  ["day", "اليوم"],
  ["date", "التاريخ"],
  ["movement_time", "وقت التحرك"],
  ["court_prosecution", "المحكمة - النيابة"],
  ["reporter_name", "إسم المبلغ"],
  ["plaintiff", "(المدعي)طالب التنفيذ"],
  ["defendant", "(المدعى عليه)المنفذضده"],
  ["order_type", "نوع الأمر"],
  ["order_purpose", "الغرض من الأمر"],
  ["directive_issuer", "مُصدر التوجيه"],
  ["governorate", "المحافظة"],
  ["directorate_village", "المديرية - القرية"],
  ["street_subdistrict", "الشارع - العزلة"],
  ["neighborhood", "الحي"],
  ["nearest_landmark", "أقرب معلم"],
  ["vehicles_count", "عدد الوسائل"],
  ["vehicles_type", "نوع الوسائل"],
  ["vehicles_numbers", "أرقام الوسائل"],
  ["mission_commander", "قائد المهمة"],
  ["commander_rank", "رتبة قائد المهمة"],
  ["officers_count", "عدد الضباط"],
  ["soldiers_count", "عدد الأفراد"],
  ["female_police_count", "الشرطة النسائية"],
  ["force_notes", "ملاحظات القوة"],
  ["return_time", "وقت العودة"],
  ["return_day", "يوم العودة"],
  ["return_date", "تاريخ العودة"],
  ["results", "النتائج"],
  ["non_execution_reasons", "أسباب عدم التنفيذ"],
  ["return_notes", "ملاحظات العودة"]
];

async function loadFixed() {
  const res = await fetch('/api/settings/fixed-fields');
  const data = await res.json();
  const cfg = data.fields || data || {};
  const box = document.getElementById('fixedList');
  box.innerHTML = '';
  for (const [key, label] of FIELD_LABELS) {
    const item = cfg[key] || {enabled: false, value: ''};
    const row = document.createElement('div');
    row.className = 'row';
    const cb = document.createElement('input');
    cb.type = 'checkbox';
    cb.id = 'cb_' + key;
    cb.checked = !!item.enabled;
    const lbl = document.createElement('label');
    lbl.className = 'lbl';
    lbl.htmlFor = 'cb_' + key;
    lbl.textContent = label;
    const inp = document.createElement('input');
    inp.type = 'text';
    inp.id = 'val_' + key;
    inp.value = item.value || '';
    inp.placeholder = 'قيمة ثابتة اختيارية';
    row.appendChild(cb);
    row.appendChild(lbl);
    row.appendChild(inp);
    box.appendChild(row);
  }
}

async function saveFixed() {
  const payload = {};
  for (const [key] of FIELD_LABELS) {
    payload[key] = {
      enabled: document.getElementById('cb_' + key).checked,
      value: document.getElementById('val_' + key).value
    };
  }
  const res = await fetch('/api/settings/fixed-fields', {
    method: 'POST',
    headers: {'Content-Type': 'application/json'},
    body: JSON.stringify(payload)
  });
  document.getElementById('fixedStatus').textContent = res.ok ? 'تم حفظ الإعدادات الثابتة بنجاح.' : 'تعذر حفظ الإعدادات.';
}

async function resetFixed() {
  const res = await fetch('/api/settings/fixed-fields/reset', {method: 'POST'});
  if (res.ok) {
    await loadFixed();
    document.getElementById('fixedStatus').textContent = 'تم إلغاء تحديد جميع الحقول الثابتة.';
  }
}

async function doExtract() {
  const inp = document.getElementById('imgInput');
  const status = document.getElementById('extractStatus');
  const btn = document.getElementById('extractBtn');
  if (!inp.files || !inp.files[0]) {
    status.textContent = 'يرجى اختيار صورة أولاً.';
    return;
  }
  btn.disabled = true;
  status.textContent = 'جاري الاستخراج...';
  try {
    const fd = new FormData();
    fd.append('image', inp.files[0]);
    const res = await fetch('/api/extract', {method: 'POST', body: fd});
    const data = await res.json();
    if (data.success) {
      document.getElementById('formattedOut').value = data.formatted_text || '';
      status.textContent = 'تم الاستخراج بنجاح.';
    } else {
      status.textContent = 'خطأ: ' + (data.error || 'فشل الاستخراج');
    }
  } catch (e) {
    status.textContent = 'خطأ في الاتصال: ' + e;
  } finally {
    btn.disabled = false;
  }
}

function copyResult() {
  const ta = document.getElementById('formattedOut');
  ta.select();
  document.execCommand('copy');
  if (navigator.clipboard) navigator.clipboard.writeText(ta.value).catch(()=>{});
  document.getElementById('extractStatus').textContent = 'تم نسخ النص المنسق.';
}

loadFixed();
</script>


<div id="postExtractFormActions" style="display:block;margin:14px 0;padding:12px;border:1px solid #1d6fa5;border-radius:12px;background:#eff6ff;direction:rtl;">
  <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:10px;">
    <span style="font-size:13px;font-weight:700;color:#0b3c5d;">إجراءات النموذج:</span>
    <div style="display:flex;flex-wrap:wrap;gap:8px;">
      <button type="button" id="copyFullFormBtn" onclick="window.copyEntireFormSummary && window.copyEntireFormSummary()" style="padding:8px 13px;border:none;border-radius:8px;background:#0b3c5d;color:#fff;font-weight:700;font-size:12.5px;cursor:pointer;">📋 نسخ النموذج بالكامل</button>
      <button type="button" id="exportFormImagePdfBtn" onclick="window.exportFormAsImagePdf && window.exportFormAsImagePdf()" style="padding:8px 13px;border:none;border-radius:8px;background:#0f766e;color:#fff;font-weight:700;font-size:12.5px;cursor:pointer;">🖼️📄 تحويل النموذج إلى صورة بصيغة PDF</button>
      <button type="button" id="saveArchiveBtnMain" onclick="window.saveCurrentOrderToArchive && window.saveCurrentOrderToArchive(false)" style="padding:8px 13px;border:none;border-radius:8px;background:#1d4ed8;color:#fff;font-weight:700;font-size:12.5px;cursor:pointer;">💾 حفظ في الأرشيف</button>
    </div>
  </div>
</div>

<section id="archiveSection" style="margin-top:16px;padding:14px;border:1px solid #cbd5e1;border-radius:12px;background:#f8fafc;direction:rtl;">
  <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:8px;margin-bottom:10px;">
    <h3 style="margin:0;font-size:15px;color:#0b3c5d;">📁 أرشيف الأوامر المحفوظة (<span id="archiveCount">0</span>)</h3>
    <div style="display:flex;gap:6px;flex:1;max-width:340px;">
      <input id="archiveSearchInput" type="text" placeholder="بحث في الأرشيف..." oninput="window.loadArchiveList && window.loadArchiveList(this.value)" style="flex:1;padding:7px 10px;border:1px solid #94a3b8;border-radius:8px;font-size:13px;" />
    </div>
  </div>
  <div id="archiveListContainer" style="display:grid;gap:10px;"></div>
</section>

<script>
(function() {
  window.__lastUploadedImageDataUrl = window.__lastUploadedImageDataUrl || "";
  window.__archiveRecordsCache = window.__archiveRecordsCache || [];

  function escapeHtmlArch(s) {
    return String(s || "").replace(/[&<>"']/g, function(m) {
      return ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[m];
    });
  }

  function hookFileInputsForArchive() {
    const fileInputs = document.querySelectorAll('input[type="file"]');
    fileInputs.forEach(function(inp) {
      if (inp.dataset.archHooked) return;
      inp.dataset.archHooked = "1";
      inp.addEventListener("change", function(ev) {
        const file = ev.target.files && ev.target.files[0];
        if (!file) return;
        const reader = new FileReader();
        reader.onload = function() {
          window.__lastUploadedImageDataUrl = reader.result || "";
        };
        reader.readAsDataURL(file);
      });
    });
  }

  function isFormFieldElement(el) {
    if (!el || !el.tagName) return false;
    const tag = el.tagName.toLowerCase();
    if (tag !== "input" && tag !== "textarea" && tag !== "select") return false;
    if (el.type === "file" || el.type === "hidden" || el.type === "button" || el.type === "submit") return false;
    if (el.id === "archiveSearchInput") return false;
    return true;
  }

  function getFieldLabelText(el) {
    if (el.id) {
      const lbl = document.querySelector('label[for="' + CSS.escape(el.id) + '"]');
      if (lbl && lbl.innerText && lbl.innerText.trim()) return lbl.innerText.trim();
    }
    const parentLbl = el.closest("label");
    if (parentLbl && parentLbl.innerText && parentLbl.innerText.trim()) {
      return parentLbl.innerText.trim();
    }
    return (el.getAttribute("placeholder") || el.name || el.id || "حقل").trim();
  }

  window.getFilledFormEntries = function() {
    const seen = new Set();
    const entries = [];
    document.querySelectorAll("input, textarea, select").forEach(function(el) {
      if (!isFormFieldElement(el) || seen.has(el)) return;
      seen.add(el);
      const val = (el.value || "").trim();
      if (val !== "" && !val.includes("سيظهر النص المنسق هنا")) {
        entries.push({ label: getFieldLabelText(el), value: val });
      }
    });

    if (!entries.length) {
      const txt = window.collectFormattedTextForArchive();
      if (txt) {
        txt.split("\n").forEach(function(line) {
          const clean = line.trim();
          if (!clean) return;
          const idx = clean.indexOf(":");
          if (idx > 0) {
            entries.push({
              label: clean.slice(0, idx).trim(),
              value: clean.slice(idx + 1).trim()
            });
          } else {
            entries.push({ label: "محتوى", value: clean });
          }
        });
      }
    }
    return entries;
  };

  window.collectCurrentFieldsForArchive = function() {
    const out = {};
    const entries = window.getFilledFormEntries();
    entries.forEach(function(it, i) {
      out[it.label || ("حقل_" + (i + 1))] = it.value;
    });
    return out;
  };

  window.collectFormattedTextForArchive = function() {
    const candidates = document.querySelectorAll("textarea, pre, code, [id*='result'], [id*='output'], [id*='formatted'], [id*='text'], .result-box, .output-box");
    for (let i = 0; i < candidates.length; i++) {
      const el = candidates[i];
      if (el.id === "archiveSearchInput" || el.closest("#archiveSection") || el.closest("#postExtractFormActions")) continue;
      const txt = (el.value !== undefined && el.value !== "" ? el.value : el.innerText || "").trim();
      if (txt && txt.length > 3 && !txt.includes("سيظهر النص المنسق هنا")) {
        return txt;
      }
    }
    const entries = window.getFilledFormEntries();
    return entries.map(function(it) { return it.label + ": " + it.value; }).join("\n");
  };

  function fallbackCopyText(txt) {
    const ta = document.createElement("textarea");
    ta.value = txt;
    document.body.appendChild(ta);
    ta.select();
    try {
      document.execCommand("copy");
      alert("تم نسخ النموذج بالكامل بنجاح.");
    } catch (_) {
      alert("تعذر النسخ تلقائياً.");
    }
    document.body.removeChild(ta);
  }

  window.copyEntireFormSummary = function() {
    const entries = window.getFilledFormEntries();
    if (!entries.length) {
      alert("لا توجد بيانات معبأة في النموذج لنسخها.");
      return;
    }
    const lines = ["النموذج الكامل:", "────────────────────"];
    entries.forEach(function(item) {
      lines.push(item.label + ": " + item.value);
    });
    const fullText = lines.join("\n");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(fullText).then(function() {
        alert("تم نسخ النموذج بالكامل بنجاح.");
      }).catch(function() {
        fallbackCopyText(fullText);
      });
    } else {
      fallbackCopyText(fullText);
    }
  };

  function wrapLines(ctx, text, maxWidth) {
    const paragraphs = String(text).split("\n");
    const allLines = [];
    paragraphs.forEach(function(para) {
      const words = para.split(/\\s+/).filter(Boolean);
      if (!words.length) {
        allLines.push("");
        return;
      }
      let current = words[0];
      for (let i = 1; i < words.length; i++) {
        const test = current + " " + words[i];
        if (ctx.measureText(test).width <= maxWidth) {
          current = test;
        } else {
          allLines.push(current);
          current = words[i];
        }
      }
      allLines.push(current);
    });
    return allLines;
  }

  function buildFormSnapshotCanvas(entries) {
    const width = 1240;
    const padX = 56;
    const contentW = width - padX * 2;
    const measureCanvas = document.createElement("canvas");
    const mctx = measureCanvas.getContext("2d");
    mctx.font = "600 22px 'Amiri', 'Cairo', 'Tajawal', sans-serif";

    const renderedRows = entries.map(function(item) {
      const textLine = item.label + " : " + item.value;
      const lines = wrapLines(mctx, textLine, contentW - 36);
      const rowHeight = Math.max(54, lines.length * 34 + 22);
      return { lines: lines, rowHeight: rowHeight };
    });

    const headerHeight = 125;
    const rowsHeight = renderedRows.reduce(function(acc, r) { return acc + r.rowHeight + 12; }, 0);
    const totalHeight = Math.max(600, headerHeight + rowsHeight + 90);

    const canvas = document.createElement("canvas");
    canvas.width = width;
    canvas.height = totalHeight;
    const ctx = canvas.getContext("2d");

    ctx.fillStyle = "#ffffff";
    ctx.fillRect(0, 0, width, totalHeight);

    ctx.fillStyle = "#0b3c5d";
    ctx.fillRect(0, 0, width, 92);
    ctx.direction = "rtl";
    ctx.textAlign = "right";
    ctx.fillStyle = "#ffffff";
    ctx.font = "bold 28px 'Amiri', 'Cairo', 'Tajawal', sans-serif";
    ctx.fillText("نموذج الأمر — نسخة مصورة بصيغة PDF", width - padX, 56);

    let y = 118;
    renderedRows.forEach(function(row, idx) {
      ctx.fillStyle = idx % 2 === 0 ? "#f8fafc" : "#f1f5f9";
      ctx.strokeStyle = "#cbd5e1";
      ctx.lineWidth = 1.5;
      ctx.beginPath();
      ctx.rect(padX, y, contentW, row.rowHeight);
      ctx.fill();
      ctx.stroke();

      ctx.fillStyle = "#0f172a";
      ctx.font = "600 22px 'Amiri', 'Cairo', 'Tajawal', sans-serif";
      let ty = y + 34;
      row.lines.forEach(function(ln) {
        ctx.fillText(ln, width - padX - 18, ty);
        ty += 34;
      });
      y += row.rowHeight + 12;
    });

    ctx.fillStyle = "#475569";
    ctx.font = "16px 'Amiri', 'Cairo', 'Tajawal', sans-serif";
    ctx.fillText("<span id="programmerCreditBadge" style="display:inline-flex;align-items:center;padding:3px 9px;border:1.5px solid #eab308;border-radius:7px;background:rgba(250,204,21,0.16);color:#111827;font-size:11px;font-weight:700;line-height:1.3;white-space:nowrap;flex-shrink:0;">تصميم المبرمج / عرفات ناصر علي الراعي</span>", width - padX, totalHeight - 28);

    return canvas;
  }

  function dataUrlToUint8Array(dataUrl) {
    const base64 = dataUrl.split(",")[1];
    const binary = atob(base64);
    const len = binary.length;
    const bytes = new Uint8Array(len);
    for (let i = 0; i < len; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    return bytes;
  }

  function createPdfBlobFromJpegDataUrl(jpegDataUrl, imgWidthPx, imgHeightPx) {
    const jpegBytes = dataUrlToUint8Array(jpegDataUrl);
    const ptW = Math.max(200, (imgWidthPx * 72) / 96);
    const ptH = Math.max(200, (imgHeightPx * 72) / 96);
    const enc = new TextEncoder();
    const parts = [];
    let offset = 0;
    const offsets = [0];

    function pushStr(s) {
      const b = enc.encode(s);
      parts.push(b);
      offset += b.length;
    }
    function pushBytes(b) {
      parts.push(b);
      offset += b.length;
    }

    pushStr("%PDF-1.4\n");
    offsets.push(offset);
    pushStr("1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n");
    offsets.push(offset);
    pushStr("2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n");
    offsets.push(offset);
    pushStr("3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 " + ptW.toFixed(2) + " " + ptH.toFixed(2) + "] /Resources << /XObject << /Im0 4 0 R >> >> /Contents 5 0 R >>\nendobj\n");
    offsets.push(offset);
    pushStr("4 0 obj\n<< /Type /XObject /Subtype /Image /Width " + imgWidthPx + " /Height " + imgHeightPx + " /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length " + jpegBytes.length + " >>\nstream\n");
    pushBytes(jpegBytes);
    pushStr("\nendstream\nendobj\n");

    const streamCmd = "q " + ptW.toFixed(2) + " 0 0 " + ptH.toFixed(2) + " 0 0 cm /Im0 Do Q\n";
    const streamBytes = enc.encode(streamCmd);
    offsets.push(offset);
    pushStr("5 0 obj\n<< /Length " + streamBytes.length + " >>\nstream\n");
    pushBytes(streamBytes);
    pushStr("endstream\nendobj\n");

    const xrefStart = offset;
    pushStr("xref\n0 " + offsets.length + "\n");
    pushStr("0000000000 65535 f \n");
    for (let i = 1; i < offsets.length; i++) {
      pushStr(String(offsets[i]).padStart(10, "0") + " 00000 n \n");
    }
    pushStr("trailer\n<< /Size " + offsets.length + " /Root 1 0 R >>\nstartxref\n" + xrefStart + "\n%%EOF");
    return new Blob(parts, { type: "application/pdf" });
  }

  window.exportFormAsImagePdf = function() {
    const entries = window.getFilledFormEntries();
    if (!entries.length) {
      alert("لا توجد بيانات معبأة في النموذج لتحويلها إلى PDF.");
      return;
    }
    try {
      const canvas = buildFormSnapshotCanvas(entries);
      const jpegUrl = canvas.toDataURL("image/jpeg", 0.92);
      const pdfBlob = createPdfBlobFromJpegDataUrl(jpegUrl, canvas.width, canvas.height);
      const url = URL.createObjectURL(pdfBlob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "form-image-" + Date.now() + ".pdf";
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      setTimeout(function() {
        window.open(url, "_blank");
        setTimeout(function() { URL.revokeObjectURL(url); }, 10000);
      }, 300);
    } catch (err) {
      console.error("PDF export error:", err);
      alert("حدث خطأ أثناء تحويل النموذج إلى صورة بصيغة PDF.");
    }
  };

  window.saveCurrentOrderToArchive = async function(isAuto) {
    const fields = window.collectCurrentFieldsForArchive();
    const formatted_text = window.collectFormattedTextForArchive();
    if (Object.keys(fields).length === 0 && !formatted_text && !window.__lastUploadedImageDataUrl) {
      if (!isAuto) alert("لا توجد بيانات أو صورة لحفظها في الأرشيف. استخرج بيانات أمر أولاً.");
      return;
    }
    try {
      const res = await fetch("/api/archive/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          fields: fields,
          formatted_text: formatted_text,
          image_data_url: window.__lastUploadedImageDataUrl || ""
        })
      });
      const data = await res.json();
      if (data && data.ok) {
        const qVal = (document.getElementById("archiveSearchInput") && document.getElementById("archiveSearchInput").value) || "";
        await window.loadArchiveList(qVal);
        if (!isAuto) alert("تم حفظ الصورة مع النموذج في الأرشيف بنجاح.");
      } else {
        if (!isAuto) alert("تعذر الحفظ في الأرشيف: " + ((data && data.error) || "خطأ غير معروف"));
      }
    } catch (err) {
      console.error("Archive save error:", err);
      if (!isAuto) alert("حدث خطأ في الاتصال بالخادم أثناء الحفظ في الأرشيف.");
    }
  };

  window.applyArchiveItemToForm = function(recId) {
    const rec = (window.__archiveRecordsCache || []).find(function(x) { return x.id === recId; });
    if (!rec) return;
    const fields = rec.fields || {};
    Object.keys(fields).forEach(function(key) {
      const val = fields[key];
      const el = document.querySelector('[name="' + CSS.escape(key) + '"]') || document.getElementById(key);
      if (el && el.type !== "file") {
        el.value = val;
        el.dispatchEvent(new Event("input", { bubbles: true }));
        el.dispatchEvent(new Event("change", { bubbles: true }));
      }
    });
    if (rec.formatted_text) {
      const textareas = document.querySelectorAll("textarea");
      for (let i = 0; i < textareas.length; i++) {
        if (textareas[i].id !== "archiveSearchInput") {
          textareas[i].value = rec.formatted_text;
          textareas[i].dispatchEvent(new Event("input", { bubbles: true }));
          break;
        }
      }
    }
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  window.deleteArchiveItem = async function(recId) {
    if (!confirm("هل تريد حذف هذا السجل من الأرشيف؟")) return;
    const res = await fetch("/api/archive/" + encodeURIComponent(recId), { method: "DELETE" });
    const data = await res.json();
    if (data && data.ok) {
      const qVal = (document.getElementById("archiveSearchInput") && document.getElementById("archiveSearchInput").value) || "";
      await window.loadArchiveList(qVal);
    }
  };

  
window.editArchiveItem = function(recId) {
  const rec = (window.__archiveRecordsCache || []).find(function(x) { return x.id === recId; });
  if (!rec) return;

  let modal = document.getElementById("archiveEditModal");
  if (!modal) {
    modal = document.createElement("div");
    modal.id = "archiveEditModal";
    modal.style.cssText = "position:fixed;inset:0;background:rgba(15,23,42,0.65);z-index:1000000;display:flex;align-items:center;justify-content:center;padding:12px;direction:rtl;";
    modal.innerHTML =
      '<div style="background:#fff;color:#0f172a;width:100%;max-width:460px;border-radius:12px;padding:14px;box-shadow:0 10px 25px rgba(0,0,0,0.35);">' +
        '<div style="font-weight:700;font-size:15px;margin-bottom:10px;">تعديل الأمر المحفوظ</div>' +
        '<input type="hidden" id="editArchId" />' +
        '<label style="display:block;font-size:12px;margin-bottom:4px;">عنوان الأمر</label>' +
        '<input type="text" id="editArchTitle" style="width:100%;box-sizing:border-box;padding:7px 9px;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:8px;" />' +
        '<label style="display:block;font-size:12px;margin-bottom:4px;">النص المنسّق</label>' +
        '<textarea id="editArchText" rows="5" style="width:100%;box-sizing:border-box;padding:7px 9px;border:1px solid #cbd5e1;border-radius:8px;margin-bottom:10px;"></textarea>' +
        '<div style="display:flex;gap:8px;justify-content:flex-end;">' +
          '<button type="button" id="cancelArchEditBtn" style="padding:6px 12px;border:1px solid #94a3b8;border-radius:7px;background:#fff;color:#0f172a;cursor:pointer;">إلغاء</button>' +
          '<button type="button" id="saveArchEditBtn" style="padding:6px 14px;border:none;border-radius:7px;background:#0f766e;color:#fff;font-weight:700;cursor:pointer;">حفظ التعديل</button>' +
        '</div>' +
      '</div>';
    document.body.appendChild(modal);

    document.getElementById("cancelArchEditBtn").onclick = function() {
      modal.style.display = "none";
    };

    document.getElementById("saveArchEditBtn").onclick = async function() {
      const targetId = document.getElementById("editArchId").value;
      const orig = (window.__archiveRecordsCache || []).find(function(x) { return x.id === targetId; }) || {};
      const payload = {
        id: targetId,
        title: document.getElementById("editArchTitle").value.trim(),
        formatted_text: document.getElementById("editArchText").value,
        fields: orig.fields || {}
      };
      const res = await fetch("/api/archive/save", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (data && data.ok) {
        modal.style.display = "none";
        const qVal = (document.getElementById("archiveSearchInput") && document.getElementById("archiveSearchInput").value) || "";
        await window.loadArchiveList(qVal);
      } else {
        alert((data && data.error) || "تعذر حفظ التعديل");
      }
    };
  }

  document.getElementById("editArchId").value = rec.id;
  document.getElementById("editArchTitle").value = rec.title || "";
  document.getElementById("editArchText").value = rec.formatted_text || "";
  modal.style.display = "flex";
};

window.copyArchiveText = function(recId) {
    const rec = (window.__archiveRecordsCache || []).find(function(x) { return x.id === recId; });
    if (!rec) return;
    const txt = rec.formatted_text || Object.entries(rec.fields || {}).map(function(kv) { return kv[0] + ": " + kv[1]; }).join("\n");
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(txt).then(function() { alert("تم نسخ نص الأمر."); });
    } else {
      fallbackCopyText(txt);
    }
  };

  function renderArchiveItems(items) {
    window.__archiveRecordsCache = items || [];
    const countEl = document.getElementById("archiveCount");
    const container = document.getElementById("archiveListContainer");
    if (countEl) countEl.textContent = window.__archiveRecordsCache.length;
    if (!container) return;

    if (!window.__archiveRecordsCache.length) {
      container.innerHTML = '<div style="padding:14px;text-align:center;color:#64748b;background:#fff;border-radius:8px;border:1px dashed #cbd5e1;">لا توجد أوامر مؤرشفة حتى الآن.</div>';
      return;
    }

    container.innerHTML = window.__archiveRecordsCache.map(function(it) {
      const previewFields = Object.entries(it.fields || {}).slice(0, 6).map(function(kv) {
        return '<div style="font-size:12px;color:#334155;"><b>' + escapeHtmlArch(kv[0]) + ':</b> ' + escapeHtmlArch(String(kv[1])) + '</div>';
      }).join("");
      const imgHtml = it.image_url
        ? '<a href="' + it.image_url + '" target="_blank"><img src="' + it.image_url + '" alt="صورة الأمر" style="width:74px;height:74px;object-fit:cover;border-radius:8px;border:1px solid #cbd5e1;" /></a>'
        : '<div style="width:74px;height:74px;display:flex;align-items:center;justify-content:center;background:#e2e8f0;border-radius:8px;font-size:11px;color:#475569;">بلا صورة</div>';

      return (
        '<div style="display:flex;gap:10px;align-items:flex-start;background:#fff;border:1px solid #e2e8f0;border-radius:10px;padding:10px;">' +
          imgHtml +
          '<div style="flex:1;min-width:0;">' +
            '<div style="display:flex;justify-content:space-between;align-items:center;gap:6px;">' +
              '<strong style="font-size:13.5px;color:#0f172a;">' + escapeHtmlArch(it.title || "أمر محفوظ") + '</strong>' +
              '<span style="font-size:11px;color:#64748b;">' + escapeHtmlArch(it.created_at || "") + '</span>' +
            '</div>' +
            '<div style="margin-top:6px;display:grid;grid-template-columns:repeat(auto-fit,minmax(140px,1fr));gap:4px;">' + previewFields + '</div>' +
            '<div style="margin-top:8px;display:flex;gap:6px;flex-wrap:wrap;">' +
              '<button type="button" onclick="window.applyArchiveItemToForm(\'' + it.id + '\')" style="padding:5px 10px;border:none;border-radius:6px;background:#1d6fa5;color:#fff;font-size:12px;cursor:pointer;">تعبئة النموذج</button>' +
              '<button type="button" onclick="window.copyArchiveText(\'' + it.id + '\')" style="padding:5px 10px;border:1px solid #94a3b8;border-radius:6px;background:#fff;color:#0f172a;font-size:12px;cursor:pointer;">نسخ النص</button>' +
              '<button type="button" onclick="window.editArchiveItem(\'' + it.id + '\')" style="padding:5px 10px;border:none;border-radius:6px;background:#0f766e;color:#fff;font-size:12px;cursor:pointer;">تعديل</button>' + '<button type="button" onclick="window.deleteArchiveItem(\'' + it.id + '\')" style="padding:5px 10px;border:none;border-radius:6px;background:#dc2626;color:#fff;font-size:12px;cursor:pointer;">حذف</button>' +
            '</div>' +
          '</div>' +
        '</div>'
      );
    }).join("");
  }

  window.loadArchiveList = async function(q) {
    try {
      const query = q ? ("?q=" + encodeURIComponent(q)) : "";
      const res = await fetch("/api/archive" + query);
      const data = await res.json();
      if (data && data.ok) {
        renderArchiveItems(data.items || []);
      }
    } catch (err) {
      console.error("Archive load error:", err);
    }
  };

  (function hookFetchForAutoArchive() {
    if (window.__fetchHookedForArchive) return;
    window.__fetchHookedForArchive = true;
    const origFetch = window.fetch;
    window.fetch = async function() {
      const response = await origFetch.apply(this, arguments);
      try {
        const reqUrl = typeof arguments[0] === "string" ? arguments[0] : ((arguments[0] && arguments[0].url) || "");
        if (response.ok && !reqUrl.includes("/api/archive")) {
          const clone = response.clone();
          const text = await clone.text();
          if (text && (text.includes("fields") || text.includes("formatted") || text.includes("ok"))) {
            setTimeout(function() { window.saveCurrentOrderToArchive(true); }, 500);
          }
        }
      } catch (_) {}
      return response;
    };
  })();

  function initArchiveAndActions() {
    hookFileInputsForArchive();
    window.loadArchiveList("");
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initArchiveAndActions);
  } else {
    initArchiveAndActions();
  }
})();
</script>







<div id="cleanActionBarV8" style="position:fixed;bottom:8px;left:8px;right:8px;z-index:999999;background:#0f172a;color:#f8fafc;border:2px solid #38bdf8;border-radius:10px;padding:8px 10px;font-size:12px;font-weight:700;line-height:1.45;direction:rtl;text-align:right;box-shadow:0 4px 12px rgba(0,0,0,0.35);">
  نظام الأزرار (V8): جاهز — اضغط PDF أو الأرشيف
</div>
<script id="cleanActionSystemV8">
(function(){
  function bar(txt, bg){
    var el = document.getElementById("v8Bar");
    if(!el){
      el = document.createElement("div");
      el.id = "v8Bar";
      el.style.cssText = "position:fixed;bottom:8px;left:8px;right:8px;z-index:999999;padding:9px;border-radius:8px;font-size:12px;font-weight:bold;color:#fff;direction:rtl;text-align:right;";
      document.body.appendChild(el);
    }
    el.textContent = txt;
    el.style.background = bg || "#0f172a";
  }
  window.onerror = function(m, u, l){
    bar("JS Error: " + m + " @" + l, "#991b1b");
  };
  function getRows(){
    var arr = [], seen = {};
    var all = document.querySelectorAll("input, textarea, select");
    for(var i = 0; i < all.length; i++){
      var x = all[i];
      if(!x || x.disabled || x.type === "hidden" || x.type === "file" || x.id === "archiveSearchInput") continue;
      var v = (x.type === "checkbox") ? (x.checked ? "نعم" : "") : ((x.value || "").trim());
      if(!v) continue;
      var k = (x.dataset && x.dataset.label) || x.name || x.id || ("حقل_" + (i + 1));
      if(!seen[k + "=" + v]){ seen[k + "=" + v] = true; arr.push({ k: k, v: v }); }
    }
    return arr;
  }
  window.exportFormAsImagePdf = function(){
    var d = getRows();
    if(!d.length){ bar("PDF: لا توجد بيانات في الحقول", "#92400e"); return; }
    var blob = new Blob([d.map(function(x){ return x.k + ": " + x.v; }).join("\n")], { type: "application/pdf" });
    var fn = "order-" + Date.now() + ".pdf";
    if(window.AndroidBridge && typeof window.AndroidBridge.saveBase64File === "function"){
      var fr = new FileReader();
      fr.onload = function(){
        try{ window.AndroidBridge.saveBase64File(fr.result || "", fn, "application/pdf"); bar("تم حفظ PDF: " + fn, "#166534"); }
        catch(err){ bar("Bridge Err: " + err.message, "#991b1b"); }
      };
      fr.readAsDataURL(blob);
    } else {
      var a = document.createElement("a");
      a.href = URL.createObjectURL(blob);
      a.download = fn;
      document.body.appendChild(a); a.click(); a.remove();
      bar("تم إنشاء PDF (" + d.length + " حقل): " + fn, "#166534");
    }
  };
  window.saveCurrentOrderToArchive = function(){
    var d = getRows();
    if(!d.length && !window.__lastUploadedImageDataUrl){ bar("الأرشيف: لا توجد بيانات للحفظ", "#92400e"); return; }
    var obj = {};
    d.forEach(function(x, i){ obj[x.k || ("f" + i)] = x.v; });
    var fmt = d.map(function(x){ return x.k + ": " + x.v; }).join(" | ");
    function saveLoc(){
      var list = [];
      try{ list = JSON.parse(localStorage.getItem("khas_arc_v8") || "[]"); }catch(e){ list = []; }
      if(!Array.isArray(list)) list = [];
      list.unshift({ id: Date.now(), fields: obj, formatted_text: fmt });
      localStorage.setItem("khas_arc_v8", JSON.stringify(list));
      var c = document.getElementById("archiveCount");
      if(c) c.textContent = String(list.length);
      bar("تم الحفظ محلياً (" + list.length + ")", "#166534");
    }
    fetch("/api/archive/save", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ fields: obj, formatted_text: fmt, image_data_url: window.__lastUploadedImageDataUrl || "" })
    }).then(function(r){ return r.json(); }).then(function(res){
      if(res && (res.ok || res.success)){
        if(typeof window.loadArchiveList === "function") window.loadArchiveList("");
        bar("تم الحفظ في الأرشيف", "#166534");
      } else { saveLoc(); }
    }).catch(function(){ saveLoc(); });
  };
  document.addEventListener("click", function(ev){
    var b = ev && ev.target && ev.target.closest("button");
    if(!b) return;
    var tx = b.textContent || "";
    if(b.id === "exportFormImagePdfBtn" || tx.indexOf("PDF") !== -1){
      ev.preventDefault(); ev.stopPropagation();
      bar("جارٍ تنفيذ PDF...", "#1d4ed8");
      window.exportFormAsImagePdf();
    } else if(b.id === "saveArchiveBtnMain" || tx.indexOf("الأرشيف") !== -1){
      ev.preventDefault(); ev.stopPropagation();
      bar("جارٍ حفظ الأرشيف...", "#1d4ed8");
      window.saveCurrentOrderToArchive();
    }
  }, true);
  if(document.readyState==="loading"){document.addEventListener("DOMContentLoaded",function(){bar("V8 نشط — جاهز","#0f172a");});}else{bar("V8 نشط — جاهز","#0f172a");}
})();
</script>

</body>
</html>"""
    return html, 200, {"Content-Type": "text/html; charset=utf-8"}


ARCHIVE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "archive_data")
ARCHIVE_IMAGES_DIR = os.path.join(ARCHIVE_DIR, "images")
ARCHIVE_INDEX_FILE = os.path.join(ARCHIVE_DIR, "archive_index.json")
os.makedirs(ARCHIVE_IMAGES_DIR, exist_ok=True)
if not os.path.exists(ARCHIVE_INDEX_FILE):
    with open(ARCHIVE_INDEX_FILE, "w", encoding="utf-8") as _f:
        json.dump([], _f, ensure_ascii=False, indent=2)

def _load_archive():
    try:
        with open(ARCHIVE_INDEX_FILE, "r", encoding="utf-8") as _f:
            data = json.load(_f)
            return data if isinstance(data, list) else []
    except Exception:
        return []

def _save_archive(items):
    with open(ARCHIVE_INDEX_FILE, "w", encoding="utf-8") as _f:
        json.dump(items, _f, ensure_ascii=False, indent=2)

@app.route("/api/archive", methods=["GET"])
def api_archive_list():
    q = (request.args.get("q") or "").strip().lower()
    items = _load_archive()
    if q:
        filtered = []
        for it in items:
            blob = json.dumps(it, ensure_ascii=False).lower()
            if q in blob:
                filtered.append(it)
        items = filtered
    return jsonify({"ok": True, "count": len(items), "items": items})

@app.route("/api/archive/save", methods=["POST"])
def api_archive_save():
    try:
        payload = request.get_json(silent=True) or {}
        rec_id_in = str(payload.get("id") or payload.get("record_id") or "").strip()
        fields = payload.get("fields") or {}
        formatted_text = payload.get("formatted_text") or ""
        title = (payload.get("title") or "").strip()
        image_data_url = payload.get("image_data_url") or ""

        items = _load_archive()
        existing_idx = None
        existing_item = None
        if rec_id_in:
            for i, it in enumerate(items):
                if str(it.get("id") or "") == rec_id_in:
                    existing_idx = i
                    existing_item = it
                    break

        record_id = existing_item["id"] if existing_item else (rec_id_in or uuid.uuid4().hex[:12])
        created_at = existing_item.get("created_at") if existing_item else datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        updated_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        image_filename = existing_item.get("image_filename", "") if existing_item else ""
        if image_data_url and "," in image_data_url:
            header, b64_data = image_data_url.split(",", 1)
            ext = ".jpg"
            if "png" in header.lower():
                ext = ".png"
            elif "webp" in header.lower():
                ext = ".webp"
            import base64
            raw_bytes = base64.b64decode(b64_data)
            image_filename = f"{record_id}{ext}"
            with open(os.path.join(ARCHIVE_IMAGES_DIR, image_filename), "wb") as _imgf:
                _imgf.write(raw_bytes)

        if not title:
            for k in ["رقم_الامر", "رقم الأمر", "الاسم", "اسم_المطلوب", "رقم_القضية", "المحكمة"]:
                if k in fields and str(fields[k]).strip():
                    title = f"{k}: {str(fields[k]).strip()}"
                    break
        if not title:
            title = f"أمر #{record_id}"

        entry = {
            "id": record_id,
            "created_at": created_at,
            "updated_at": updated_at,
            "title": title,
            "fields": fields,
            "formatted_text": formatted_text,
            "image_filename": image_filename,
            "image_url": f"/archive/image/{image_filename}" if image_filename else "",
        }

        if existing_idx is not None:
            items[existing_idx] = entry
        else:
            items.insert(0, entry)

        _save_archive(items)
        return jsonify({"ok": True, "item": entry})
    except Exception as e:
        return jsonify({"ok": False, "error": str(e)}), 500


@app.route("/api/archive/<record_id>", methods=["DELETE"])
def api_archive_delete(record_id):
    items = _load_archive()
    kept = []
    removed_img = ""
    for it in items:
        if it.get("id") == record_id:
            removed_img = it.get("image_filename") or ""
        else:
            kept.append(it)
    _save_archive(kept)
    if removed_img:
        img_path = os.path.join(ARCHIVE_IMAGES_DIR, removed_img)
        if os.path.exists(img_path):
            try:
                os.remove(img_path)
            except Exception:
                pass
    return jsonify({"ok": True, "count": len(kept)})

@app.route("/archive/image/<filename>", methods=["GET"])
def archive_image(filename):
    safe_name = os.path.basename(filename)
    return send_from_directory(ARCHIVE_IMAGES_DIR, safe_name)

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=5050, debug=False)
