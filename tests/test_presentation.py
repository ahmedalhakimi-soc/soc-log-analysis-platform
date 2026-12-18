"""The final presentation is rendered from the real result files, never typed by hand."""
import importlib.util
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def load_builder():
    spec = importlib.util.spec_from_file_location("build_presentation", ROOT / "scripts" / "build_presentation.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_slides_show_the_numbers_in_the_result_files():
    html = load_builder().render(load_builder().collect())
    test = json.loads((ROOT / "reports" / "test_evaluation.json").read_text(encoding="utf-8"))
    assert "%.4f" % test["classifier"]["macro_f1"] in html
    assert "%.4f" % test["classifier"]["accuracy"] in html
    assert "%.4f" % test["keyword_baseline"]["macro_f1"] in html
    beth_path = ROOT / "reports" / "beth_evaluation.json"
    if beth_path.exists():
        beth = json.loads(beth_path.read_text(encoding="utf-8"))
        evil = beth["test"]["evil"]
        for key in ("auroc", "recall", "f1", "false_positive_rate"):
            assert "%.4f" % evil[key] in html
        assert "{:,}".format(evil["tp"]) in html
        assert "%.4f" % beth["baseline_non_system_user"]["evil"]["f1"] in html
    assert html.count('class="slide') >= 12


def test_template_has_no_typed_result_numbers():
    text = (ROOT / "templates" / "presentation" / "final.html").read_text(encoding="utf-8")
    assert not re.search(r"0\.\d{3,}", text), "a metric was typed into the slides template"


def test_no_purple_in_the_presentation_style():
    css = (ROOT / "static" / "css" / "presentation.css").read_text(encoding="utf-8").lower()
    for purple in ("purple", "violet", "#8b5cf6", "#7c3aed", "#a855f7", "#6d28d9"):
        assert purple not in css
