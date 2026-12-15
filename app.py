from pathlib import Path
import json

import pandas as pd
from flask import Flask, render_template_string

ROOT = Path(__file__).resolve().parent
app = Flask(__name__)

PAGE = """
<!doctype html>
<html lang="ar" dir="rtl">
<head>
<meta charset="utf-8">
<title>لوحة تنبيه سجلات النظام</title>
<style>
body { font-family: sans-serif; margin: 24px; }
table { border-collapse: collapse; width: 100%; }
td, th { border: 1px solid #ccc; padding: 6px; font-size: 14px; }
.high { color: #b00020; font-weight: bold; }
.medium { color: #b26a00; }
.low { color: #2e7d32; }
.note { background: #fff7e0; padding: 10px; border-right: 4px solid #e0a800; }
</style>
</head>
<body>
<h1>لوحة تنبيه سجلات النظام (AI SOC)</h1>

<div class="note">
الجدول أدناه يعرض سجلات التطوير للعرض فقط، وهي داخل العينة ولا تمثل نتيجة تقييم.
</div>

<h2>نتيجة الاختبار المستقل (مجمّدة، تُعرض كما هي)</h2>
<ul>
<li>مصنّف Random Forest: macro F1 = {{ test.classifier.macro_f1|round(4) }}، الدقة = {{ test.classifier.accuracy|round(4) }}</li>
<li>الخط الأساس بالكلمات المفتاحية: macro F1 = {{ test.keyword_baseline.macro_f1|round(4) }}</li>
</ul>
<p>الفجوة بين دقة التحقق (1.0) ودقة الاختبار تدل على محدودية التعميم على صياغات جديدة.</p>

<h2>توزيع الأولويات (تطوير، للعرض)</h2>
<ul>
{% for p, n in counts.items() %}<li>{{ p }}: {{ n }}</li>{% endfor %}
</ul>

<h2>أعلى 50 تنبيهاً</h2>
<table>
<tr><th>المعرف</th><th>الفئة المتوقعة</th><th>الأولوية</th><th>السبب</th></tr>
{% for r in rows %}
<tr>
<td>{{ r.record_id }}</td>
<td>{{ r.predicted_class }}</td>
<td class="{{ r.priority }}">{{ r.priority }}</td>
<td>{{ r.reason }}</td>
</tr>
{% endfor %}
</table>
</body>
</html>
"""


@app.route("/")
def index():
    df = pd.read_csv(ROOT / "reports" / "dashboard_rows.csv")
    counts = df["priority"].value_counts().to_dict()

    order = {"high": 0, "medium": 1, "low": 2}
    top = (
        df.assign(_o=df["priority"].map(order))
        .sort_values(["_o", "record_id"])
        .head(50)
    )

    test = json.loads(
        (ROOT / "reports" / "test_evaluation.json").read_text(encoding="utf-8")
    )
    return render_template_string(
        PAGE, rows=top.to_dict("records"), counts=counts, test=test
    )


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000, debug=False)