"""Analyse an uploaded CSV of logs with the FROZEN models. Predict only.

Path of one upload:
  file name check -> temporary file (deleted in `finally`) -> UTF-8 decode ->
  column and value checks -> masking -> TF-IDF + operational features ->
  frozen Random Forest (class) -> frozen K-Means (group) -> src/priority.py rules.

Nothing is trained, refit or evaluated here, and nothing leaves the machine.
Raw IPs, user names and the raw event text are dropped right after masking; the
analysis keeps only masked text and operational columns, in memory. Only when the
user ticks "keep the original fields" at upload are they also kept in memory, for
the local analyst mode (see src/analyst.py); they are never written to disk.
"""
import io
import os
import re
import tempfile
import threading
import time
import uuid
from collections import OrderedDict
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pandas as pd

from src.features import build_feature_frame, mask_text
from src.priority import HIGH_RISK_CLASSES, MEDIUM_RISK_CLASSES, assign_priority

ROOT = Path(__file__).resolve().parents[1]
CLASSIFIER_PATH = ROOT / "models" / "classifier.joblib"
CLUSTER_PATH = ROOT / "models" / "cluster.joblib"
REVIEW_PATH = ROOT / "reports" / "cluster_review.md"

MAX_UPLOAD_MB = 5
MAX_UPLOAD_BYTES = MAX_UPLOAD_MB * 1024 * 1024
MAX_ROWS = 20000
MAX_TEXT_LENGTH = 2000
MAX_RUNS = 5

# Columns the frozen models and the priority rules need. They are not imputed:
# filling a missing column with a guess would silently change the predictions.
REQUIRED_COLUMNS = ("timestamp", "protocol", "service", "event_text",
                    "repetition_count", "failed_login_count")
# Used only when present. Identifier columns are read for masking, then dropped.
OPTIONAL_COLUMNS = ("record_id", "process")
IDENTIFIER_COLUMNS = ("source_ip", "dest_ip", "user")

SUSPICIOUS_CLASSES = HIGH_RISK_CLASSES | MEDIUM_RISK_CLASSES

_BAD_NAME_RE = re.compile(r"[\\/\x00-\x1f]|\.\.")
_SAFE_STEM_RE = re.compile(r"[^A-Za-z0-9_-]+")
_INT_RE = re.compile(r"^\d{1,9}$")
_PID_RE = re.compile(r"\[\d+\]")
_RAW_USER_RE = re.compile(r"\buser\d+\b|\banonymous\b", re.IGNORECASE)
_IPV4_RE = re.compile(r"\b\d{1,3}(?:\.\d{1,3}){3}\b")
_IPV6_RE = re.compile(
    r"(?<![\w:])(?:(?:[0-9A-Fa-f]{1,4}:){7}[0-9A-Fa-f]{1,4}"
    r"|(?:[0-9A-Fa-f]{1,4}:){1,6}:(?:[0-9A-Fa-f]{1,4}(?::[0-9A-Fa-f]{1,4}){0,5})?)(?![\w:])")
_REVIEW_RE = re.compile(r"^## Cluster (\d+)\s*\n- Verdict: (.+?)\s*$", re.MULTILINE)

UPLOAD_DIR = Path(tempfile.gettempdir()) / "soc_analyzer_uploads"


class UploadError(Exception):
    """A rejected upload. `code` selects the user-facing message; `details` fills it."""

    def __init__(self, code, **details):
        super().__init__(code)
        self.code = code
        self.details = details


ERROR_MESSAGES = {
    "no_file": ("لم يتم اختيار ملف.", "No file was chosen."),
    "bad_name": ("اسم الملف غير مقبول. استخدم اسمًا بسيطًا دون مسارات أو رموز خاصة.",
                 "The file name is not accepted. Use a plain name with no paths or special characters."),
    "bad_type": ("نوع الملف غير مدعوم. ارفع ملف ‎.csv فقط.", "Unsupported file type. Upload a .csv file only."),
    "too_large": (f"حجم الملف أكبر من الحد المسموح ({MAX_UPLOAD_MB} ميغابايت).",
                  f"The file is larger than the limit ({MAX_UPLOAD_MB} MB)."),
    "empty": ("الملف فارغ أو لا يحتوي على أي سجل.", "The file is empty or has no records."),
    "binary": ("الملف ليس نصًا. ارفع ملف CSV نصيًا.", "The file is not text. Upload a plain-text CSV file."),
    "encoding": ("ترميز الملف غير مدعوم. احفظ الملف بترميز UTF-8 ثم أعد رفعه.",
                 "Unsupported encoding. Save the file as UTF-8 and upload it again."),
    "parse": ("تعذّرت قراءة الملف كجدول CSV. تأكد من الفواصل وعلامات الاقتباس.",
              "The file could not be read as CSV. Check the commas and quotes."),
    "missing_columns": ("أعمدة مطلوبة غير موجودة: {columns}.", "Required columns are missing: {columns}."),
    "duplicate_columns": ("أسماء أعمدة مكررة: {columns}.", "Duplicate column names: {columns}."),
    "too_many_rows": (f"عدد السجلات أكبر من الحد المسموح ({MAX_ROWS} سجل).",
                      f"Too many records (limit {MAX_ROWS})."),
    "bad_values": ("قيم غير صالحة في الملف: {rows}.", "Invalid values in the file: {rows}."),
    "models_missing": ("ملفات النماذج المجمّدة غير موجودة في مجلد models/.",
                       "The frozen model files are missing from models/."),
}


def error_message(err, lang="ar"):
    ar, en = ERROR_MESSAGES.get(err.code, ERROR_MESSAGES["parse"])
    text = en if lang == "en" else ar
    details = dict(err.details)
    if "columns" in details:
        details["columns"] = "، ".join(details["columns"]) if lang != "en" else ", ".join(details["columns"])
    if "rows" in details:
        sep = "؛ " if lang != "en" else "; "
        word = "السطر" if lang != "en" else "line"
        details["rows"] = sep.join(f"{word} {n} ({col})" for n, col in details["rows"])
    return text.format(**details)


# ---------------------------------------------------------------------------
# File name and content checks
# ---------------------------------------------------------------------------
def check_filename(name):
    """Reject names that carry a path, traversal or control characters, and
    anything that is not .csv. The name is never used to build a path."""
    if not name or not str(name).strip():
        raise UploadError("no_file")
    name = str(name)
    if _BAD_NAME_RE.search(name) or len(name) > 255:
        raise UploadError("bad_name")
    stem, ext = os.path.splitext(name)
    if ext.lower() != ".csv" or not stem.strip(" ."):
        raise UploadError("bad_type")
    return name


def display_name(name):
    """A short, masked form of the file name for the page: no IPs, user names or
    long identifiers, only [A-Za-z0-9_-] characters."""
    stem = os.path.splitext(str(name))[0]
    stem = _SAFE_STEM_RE.sub("_", mask_text(stem)).strip("_")
    stem = _RAW_USER_RE.sub("USER", stem).replace("<", "").replace(">", "")
    if len(stem) <= 3:
        return "***.csv"
    return f"{stem[:3]}***.csv"


def decode_csv(data):
    if not data or not data.strip():
        raise UploadError("empty")
    if b"\x00" in data[:4096]:
        raise UploadError("binary")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise UploadError("encoding") from exc


def parse_csv(text):
    try:
        df = pd.read_csv(io.StringIO(text), dtype=str, keep_default_na=False,
                         skipinitialspace=True)
    except (pd.errors.ParserError, pd.errors.EmptyDataError, ValueError) as exc:
        raise UploadError("parse") from exc
    names = [str(c).strip().lower() for c in df.columns]
    dupes = sorted({n for n in names if names.count(n) > 1})
    if dupes:
        raise UploadError("duplicate_columns", columns=dupes)
    df.columns = names
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise UploadError("missing_columns", columns=missing)
    if df.empty:
        raise UploadError("empty")
    if len(df) > MAX_ROWS:
        raise UploadError("too_many_rows")
    keep = [c for c in REQUIRED_COLUMNS + OPTIONAL_COLUMNS + IDENTIFIER_COLUMNS if c in df.columns]
    return df[keep].reset_index(drop=True)


def parse_timestamps(values):
    """Parse upload timestamps without depending on the pandas version.

    `format="mixed"` exists only in pandas >= 2.0; on older pandas (for example a
    Python 3.8 environment) it turns every value into NaT, so every row was
    rejected. Here the common case ("2026-12-08 00:06:57") is parsed in one go,
    and only the leftovers are retried one by one, which accepts mixed formats
    on any pandas version. Values that are not dates stay NaT."""
    text = pd.Series(values, dtype=object).astype(str).str.strip()
    stamps = pd.to_datetime(text, errors="coerce", format="%Y-%m-%d %H:%M:%S")
    if not stamps.isna().any():
        return stamps
    values = []
    for value, raw in zip(stamps, text):
        if pd.isna(value) and raw:
            try:
                value = pd.Timestamp(raw)
            except (ValueError, TypeError, OverflowError):
                value = pd.NaT
        if pd.isna(value):
            values.append(pd.NaT)
        else:
            value = pd.Timestamp(value)
            values.append(value.tz_localize(None) if value.tzinfo is not None else value)
    return pd.Series(pd.to_datetime(values), index=text.index)


def validate_values(df):
    """Every row must be usable by the frozen model as-is; nothing is guessed."""
    bad = []
    stamps = parse_timestamps(df["timestamp"])
    for i in range(len(df)):
        line = i + 2  # header is line 1
        if pd.isna(stamps.iloc[i]):
            bad.append((line, "timestamp"))
        for col in ("repetition_count", "failed_login_count"):
            if not _INT_RE.match(df.at[i, col].strip()):
                bad.append((line, col))
        text = df.at[i, "event_text"]
        if not text.strip() or len(text) > MAX_TEXT_LENGTH:
            bad.append((line, "event_text"))
        if not df.at[i, "protocol"].strip():
            bad.append((line, "protocol"))
        if len(bad) >= 5:
            break
    if bad:
        raise UploadError("bad_values", rows=bad[:5])
    return stamps


# ---------------------------------------------------------------------------
# Masking
# ---------------------------------------------------------------------------
def _known_values(df, column, min_len=3):
    if column not in df.columns:
        return []
    values = {v.strip() for v in df[column] if v and len(v.strip()) >= min_len}
    return sorted(values, key=len, reverse=True)


def mask_identifier(value, users=(), ips=()):
    """Masking for short identifier-like fields (record id, service, process):
    addresses and user names only, so ordinary numbers in an id stay readable."""
    value = _IPV4_RE.sub("<IP>", _IPV6_RE.sub("<IP>", str(value)))
    for ip in ips:
        value = value.replace(ip, "<IP>")
    for user in users:
        value = re.sub(rf"(?<![\w<]){re.escape(user)}(?![\w>])", "<USER>", value)
    return _RAW_USER_RE.sub("<USER>", value)


def mask_upload_text(text, users=(), ips=()):
    """The training masking first (identical tokens to the frozen model), then a
    safety pass for identifiers the regular expressions do not cover: user names
    and addresses listed in the file's own identifier columns, other user-like
    tokens, and IPv6 addresses."""
    text = mask_text(_IPV6_RE.sub("<IP>", str(text)))
    for value in ips:
        text = text.replace(value, "<IP>")
    for value in users:
        text = re.sub(rf"(?<![\w<]){re.escape(value)}(?![\w>])", "<USER>", text)
    return _RAW_USER_RE.sub("<USER>", text)


# ---------------------------------------------------------------------------
# Frozen models (loaded once, never refit)
# ---------------------------------------------------------------------------
@lru_cache(maxsize=1)
def load_models():
    import joblib
    if not CLASSIFIER_PATH.exists() or not CLUSTER_PATH.exists():
        raise UploadError("models_missing")
    return joblib.load(CLASSIFIER_PATH), joblib.load(CLUSTER_PATH)


@lru_cache(maxsize=1)
def load_cluster_verdicts():
    text = REVIEW_PATH.read_text(encoding="utf-8").replace("\r\n", "\n")
    return {int(k): v.strip().lower().replace(" ", "_") for k, v in _REVIEW_RE.findall(text)}


def class_probabilities(features, top=3):
    """Random Forest vote shares for each row (not calibrated probabilities)."""
    clf, _ = load_models()
    proba = clf.predict_proba(features)
    classes = list(clf.classes_)
    out = []
    for row in proba:
        order = row.argsort()[::-1][:top]
        out.append([(classes[j], float(row[j])) for j in order])
    return out


def analyze_frame(df, stamps=None):
    """Predict class, cluster and priority for validated rows. Returns a frame in
    the dashboard's row format plus timestamp, confidence and optional process."""
    if stamps is None:
        stamps = parse_timestamps(df["timestamp"])
    users = _known_values(df, "user", 2)
    ips = _known_values(df, "source_ip", 7) + _known_values(df, "dest_ip", 7)

    def m(value):
        return mask_upload_text(value, users, ips)

    def mid(value):
        return mask_identifier(value, users, ips)

    masked = df["event_text"].map(m)
    model_input = pd.DataFrame({
        "event_text": masked,
        "protocol": df["protocol"].str.strip().str.upper(),
        "repetition_count": df["repetition_count"].str.strip().astype(int),
        "failed_login_count": df["failed_login_count"].str.strip().astype(int),
        "timestamp": stamps,
    })
    features = build_feature_frame(model_input)
    clf, km = load_models()
    predicted = clf.predict(features)
    proba = clf.predict_proba(features).max(axis=1)
    clusters = km.predict(features)
    verdicts = load_cluster_verdicts()

    services = df["service"].map(lambda v: mid(v.strip())[:64] or "unknown")
    rows = []
    for i in range(len(df)):
        priority, reason = assign_priority(predicted[i], int(model_input.at[i, "repetition_count"]),
                                           int(model_input.at[i, "failed_login_count"]), services.iloc[i])
        cluster = int(clusters[i])
        row = {
            "record_id": f"UP-{i + 1:05d}",
            "source_id": mid(df.at[i, "record_id"].strip())[:64] if "record_id" in df.columns else "",
            "timestamp": stamps.iloc[i].strftime("%Y-%m-%d %H:%M:%S"),
            "predicted_class": predicted[i],
            "confidence": round(float(proba[i]), 4),
            "cluster": cluster,
            "cluster_verdict": verdicts.get(cluster, ""),
            "priority": priority,
            "reason": reason,
            "event_text_masked": features.at[i, "event_text_masked"],
            "service": services.iloc[i],
            "protocol": model_input.at[i, "protocol"],
            "repetition_count": int(model_input.at[i, "repetition_count"]),
            "failed_login_count": int(model_input.at[i, "failed_login_count"]),
            "hour": int(features.at[i, "hour"]),
            "source": "uploaded_file",
        }
        if "process" in df.columns:
            row["process"] = mid(_PID_RE.sub("", df.at[i, "process"]).strip())[:64] or "unknown"
        rows.append(row)
    return pd.DataFrame(rows)


# ---------------------------------------------------------------------------
# One upload, end to end
# ---------------------------------------------------------------------------
def _save_to_temp(stream):
    """Copy the upload to a private temporary file, enforcing the size limit while
    reading. The random temp name is the only path used; the client name is not."""
    UPLOAD_DIR.mkdir(mode=0o700, parents=True, exist_ok=True)
    fd, path = tempfile.mkstemp(prefix="upload_", suffix=".csv", dir=UPLOAD_DIR)
    size = 0
    try:
        with os.fdopen(fd, "wb") as out:
            while True:
                chunk = stream.read(64 * 1024)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise UploadError("too_large")
                out.write(chunk)
    except BaseException:
        Path(path).unlink(missing_ok=True)
        raise
    return Path(path)


def raw_identifiers(df, rows):
    """Original identifier fields per analysed row, for the local analyst mode only.
    Kept in memory with the run when the user explicitly asks for it at upload."""
    raw = {}
    for i, rid in enumerate(rows["record_id"]):
        item = {c: str(df.at[i, c]).strip()[:200] for c in IDENTIFIER_COLUMNS if c in df.columns}
        item["event_text"] = str(df.at[i, "event_text"])[:MAX_TEXT_LENGTH]
        raw[rid] = item
    return raw


def process_upload(filename, stream, keep_raw=False):
    """Validate and analyse one uploaded file. Returns a run dict. The temporary
    file is deleted whether the analysis succeeds or fails. With keep_raw the
    original identifiers stay in memory (never on disk) for the analyst mode."""
    check_filename(filename)
    started = time.perf_counter()
    path = _save_to_temp(stream)
    try:
        text = decode_csv(path.read_bytes())
        df = parse_csv(text)
        stamps = validate_values(df)
        rows = analyze_frame(df, stamps)
        raw = raw_identifiers(df, rows) if keep_raw else None
    finally:
        path.unlink(missing_ok=True)
    duration = time.perf_counter() - started
    return {
        "rows": rows,
        "display_name": display_name(filename),
        "records": int(len(rows)),
        "duration": round(duration, 3),
        "created": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "has_process": "process" in rows.columns,
        "raw": raw,
    }


class RunStore:
    """The last few analyses, in memory only (lost on restart, never written to disk)."""

    ID_RE = re.compile(r"^[0-9a-f]{32}$")

    def __init__(self, limit=MAX_RUNS):
        self.limit = limit
        self._runs = OrderedDict()
        self._lock = threading.Lock()

    def add(self, run):
        run_id = uuid.uuid4().hex
        run = dict(run, id=run_id)
        with self._lock:
            self._runs[run_id] = run
            while len(self._runs) > self.limit:
                self._runs.popitem(last=False)
        return run_id

    def get(self, run_id):
        if not isinstance(run_id, str) or not self.ID_RE.match(run_id):
            return None
        with self._lock:
            return self._runs.get(run_id)

    def clear(self):
        with self._lock:
            self._runs.clear()


RUNS = RunStore()
