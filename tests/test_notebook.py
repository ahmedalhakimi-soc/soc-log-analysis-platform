"""The walkthrough notebook is read-only, privacy-safe and saved with its outputs."""
import json
import re
from pathlib import Path

import pytest

from src.dashboard_data import RAW_IP_RE, RAW_USER_RE

NOTEBOOK = Path(__file__).resolve().parents[1] / "notebooks" / "01_project_walkthrough.ipynb"


@pytest.fixture(scope="module")
def nb():
    return json.loads(NOTEBOOK.read_text(encoding="utf-8"))


def _code(nb):
    return [c for c in nb["cells"] if c["cell_type"] == "code"]


def _source(cell):
    return "".join(cell["source"]) if isinstance(cell["source"], list) else cell["source"]


def test_notebook_covers_required_sections(nb):
    text = "\n".join(_source(c) for c in nb["cells"] if c["cell_type"] == "markdown")
    for n in range(1, 13):
        assert re.search(rf"^## {n}\. ", text, re.M), f"section {n} missing"
    for phrase in ("الغابة العشوائية (Random Forest)",
                   "التجميع بخوارزمية المتوسطات K (K-Means)",
                   "ترميز أهمية الكلمات (TF-IDF)",
                   "مقياس F1 الكلي المتوازن (Macro F1)",
                   "معامل للتماسك والانفصال (Silhouette)",
                   "اختزال الأبعاد (TruncatedSVD)",
                   "خط معالجة موحّد (Pipeline)",
                   "قيم أهمية الميزات (feature_importances_)",
                   "بيانات التطوير (Development Data)",
                   "الاختبار المستقل (Independent Test)",
                   "مجموعة التحقق (Validation Set)",
                   "وليست تفسيرًا لقرار سجل واحد", "K=4",
                   "النتائج مجمّدة، وليست بيانات لحظية"):
        assert phrase in text, phrase
    for token, meaning in (("<IP>", "عنوان شبكة مخفي"), ("<USER>", "مستخدم مخفي"),
                           ("<DEST>", "وجهة مخفية"), ("<NUM>", "رقم مخفي")):
        assert f"| `{token}` | {meaning} |" in text


def test_every_code_cell_ran_and_saved_outputs(nb):
    cells = _code(nb)
    counts = [c["execution_count"] for c in cells]
    assert all(counts), "a code cell was not executed"
    assert counts == sorted(counts), "cells were not run top to bottom"
    for c in cells:
        assert c["outputs"], "a code cell has no saved output"
        assert not any(o["output_type"] == "error" for o in c["outputs"])
    images = sum("image/png" in o.get("data", {}) for c in cells for o in c["outputs"])
    assert images >= 6


def test_notebook_never_trains_or_writes(nb):
    code = "\n".join(_source(c) for c in _code(nb))
    for banned in (".fit(", "fit_transform(", "partial_fit(", "joblib.dump", "to_csv(",
                   "write_text(", "write_bytes(", "savefig(", "evaluate.py", "classify.py"):
        assert banned not in code, banned
    assert not re.search(r"open\([^)]*['\"][wa]b?['\"]", code)
    assert "assert AFTER == BEFORE" in code


def test_notebook_shows_no_raw_identifiers(nb):
    raw = NOTEBOOK.read_text(encoding="utf-8")
    texts = []
    for c in _code(nb):
        for o in c["outputs"]:
            texts.append("".join(o.get("text", "")))
            for key in ("text/plain", "text/html"):
                value = o.get("data", {}).get(key, "")
                texts.append("".join(value) if isinstance(value, list) else value)
    shown = "\n".join(texts)
    assert not RAW_IP_RE.search(shown)
    assert not RAW_USER_RE.search(shown)
    assert "source_ip" not in shown and "dest_ip" not in shown
    assert not RAW_IP_RE.search(raw.replace("\\\\d{1,3}", ""))


def test_notebook_shows_frozen_numbers(nb):
    shown = "\n".join("".join(o.get("data", {}).get("text/plain", "")) + "".join(o.get("text", ""))
                      for c in _code(nb) for o in c["outputs"])
    for value in ("0.7883", "0.7485", "0.1142", "0.4889", "2400", "600", "1396", "404"):
        assert value in shown, value
    assert "frozen files (models and reports) are unchanged" in shown


def test_notebook_tables_use_arabic_class_names_with_codes(nb):
    from src.dashboard_data import CLASS_LABELS_AR

    shown = "\n".join("".join(o.get("data", {}).get("text/html", ""))
                      for c in _code(nb) for o in c["outputs"])
    for code, ar in CLASS_LABELS_AR.items():
        assert f"{ar} ({code})" in shown, code
    # The masked log text itself is shown unchanged (not translated).
    assert "invalid credentials for &lt;USER&gt; on vpn" in shown
