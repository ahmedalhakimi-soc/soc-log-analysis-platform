"""Interface language (Arabic default, RTL; English optional, LTR).

Display only: data files, models and the API keep the original English codes.
The chosen language lives in a cookie; nothing about it reaches the models.
"""
LANGS = ("ar", "en")
DEFAULT_LANG = "ar"
LANG_COOKIE = "lang"

CLASS_LABELS_EN = {
    "successful_login": "Successful login",
    "routine_connection": "Routine connection",
    "failed_login": "Failed login",
    "file_modification": "File modification",
    "password_guessing": "Password guessing",
    "port_scanning": "Port scanning",
    "sql_injection_attempt": "SQL injection attempt",
    "path_traversal_attempt": "Path traversal attempt",
}

PRIORITY_LABELS_EN = {"high": "High", "medium": "Medium", "low": "Low"}
VERDICT_LABELS_EN = {"useful": "useful", "not_useful": "not useful"}

# Strings used by static/js/*.js. Rendered once per page as JSON.
JS_STRINGS = {
    "ar": {
        "loading_chart": "جارٍ رسم المخطط…",
        "no_data": "لا توجد بيانات لعرضها.",
        "chart_error": "تعذّر رسم المخطط. البيانات متاحة في الجدول أدناه.",
        "click_filter": "اضغط للتصفية",
        "threshold": "عتبة التنبيه",
        "roc_x": "معدل الإنذار الكاذب (FPR)",
        "roc_y": "الاسترجاع (TPR)",
        "records": "سجل",
        "silhouette": "معامل التماسك والانفصال (Silhouette)",
        "selected": "القيمة المختارة",
        "cm_correct": "{n} من {total} سجل {actual} صُنّفت صحيحًا ({pct})",
        "cm_wrong": "{n} من {total} سجل {actual} صُنّفت {predicted} ({pct})",
        "empty_rows": "لا توجد سجلات تطابق هذه التصفية. جرّب مسح البحث أو تغيير الفلاتر.",
        "first": "الأولى", "prev": "السابقة", "next": "التالية", "last": "الأخيرة",
        "page_of": "صفحة {page} من {pages}",
        "matched": "السجلات المطابقة: {total} من {all} {unit}",
        "total": "{total} {unit}",
        "file_too_big": "الملف أكبر من الحد المسموح ({max} ميغابايت).",
        "file_not_csv": "اختر ملفًا بامتداد ‎.csv فقط.",
        "analyzing": "جارٍ تحليل الملف محليًا…",
    },
    "en": {
        "loading_chart": "Drawing chart…",
        "no_data": "No data to show.",
        "chart_error": "The chart could not be drawn. The data is in the table below.",
        "click_filter": "click to filter",
        "threshold": "alert threshold",
        "roc_x": "False positive rate (FPR)",
        "roc_y": "Recall (TPR)",
        "records": "records",
        "silhouette": "Silhouette",
        "selected": "selected value",
        "cm_correct": "{n} of {total} {actual} records classified correctly ({pct})",
        "cm_wrong": "{n} of {total} {actual} records classified as {predicted} ({pct})",
        "empty_rows": "No records match these filters. Clear the search or change the filters.",
        "first": "First", "prev": "Previous", "next": "Next", "last": "Last",
        "page_of": "Page {page} of {pages}",
        "matched": "Matching records: {total} of {all} {unit}",
        "total": "{total} {unit}",
        "file_too_big": "The file is larger than the limit ({max} MB).",
        "file_not_csv": "Choose a .csv file only.",
        "analyzing": "Analysing the file locally…",
    },
}


def clean_lang(value):
    return value if value in LANGS else DEFAULT_LANG


def tr(lang, ar, en):
    return en if lang == "en" else ar


def class_label(code, lang):
    from src.dashboard_data import CLASS_LABELS_AR
    table = CLASS_LABELS_EN if lang == "en" else CLASS_LABELS_AR
    return table.get(code, code)


def priority_label(key, lang):
    from src.dashboard_data import PRIORITY_LABELS
    table = PRIORITY_LABELS_EN if lang == "en" else PRIORITY_LABELS
    return table.get(key, key)


def verdict_label(key, lang):
    from src.dashboard_data import VERDICT_LABELS
    table = VERDICT_LABELS_EN if lang == "en" else VERDICT_LABELS
    return table.get(key, key or "")


def safe_next(path):
    """Only same-site relative paths may be used as a redirect target."""
    if not isinstance(path, str) or not path.startswith("/") or path.startswith("//"):
        return "/"
    if "\\" in path or any(ord(ch) < 32 for ch in path):
        return "/"
    return path
