# AI SOC Log Analyzer

**محلل سجلات مركز العمليات الأمنية بالذكاء الاصطناعي**

إعداد: **أحمد عبدالكريم عبده أحمد** · مشروع مقرر الذكاء الاصطناعي

أداة فرز محلية تساعد محلل مركز العمليات الأمنية (SOC) على مراجعة السجلات: تصنّف كل حدث، وتجمع الأحداث المتشابهة، وترتبها حسب أولوية المراجعة مع سبب مكتوب لكل أولوية. تُعرض النتائج في لوحة Flask بالعربية والإنجليزية تعمل دون إنترنت.

## مسارا البيانات

المساران منفصلان، ولا تُخلط أرقامهما.

| | السجلات الاصطناعية | بيانات BETH الحقيقية |
|---|---|---|
| **المصدر** | 3000 سجل مولّد بالكود: 2400 للتطوير و600 للاختبار المستقل | أحداث عمليات من أجهزة طُعم (honeypots) حقيقية |
| **المهمة** | تصنيف إلى 8 فئات، وتجميع، وأولوية | كشف الشذوذ |
| **النموذج** | Random Forest مع TF-IDF، و‏K-Means | Isolation Forest، دون تسميات أثناء التدريب |

## أهم النتائج

**السجلات الاصطناعية (600 سجل اختبار مستقل)**

| المقياس | النموذج | خط الأساس بالكلمات المفتاحية |
|---|---|---|
| Macro F1 | **0.7485** | 0.1142 |
| الدقة (Accuracy) | 0.7883 | 0.31 |

حقق النموذج 1.0 على مجموعة التحقق، والفجوة عن نتيجة الاختبار تدل على أنه لم يعمّم تمامًا على صياغات جديدة.

**بيانات BETH (مجموعة الاختبار)**

| AUROC | Precision | Recall | F1 | معدل الإنذار الكاذب |
|---|---|---|---|---|
| **0.8944** | 0.9754 | 0.9142 | 0.9438 | 0.1195 |

قاعدة بسيطة بلا تعلّم (`userId >= 1000`) حققت F1 = 0.9841، أي أعلى من النموذج عند العتبة المختارة.

## صور الواجهة

اضغط على أي صورة لفتحها بالحجم الكامل.

<table>
  <tr>
    <td align="center" width="50%"><a href="docs/screenshots/01-dashboard.png"><img src="docs/screenshots/preview/01-dashboard.png" alt="لوحة المعلومات"></a><br>لوحة المعلومات</td>
    <td align="center" width="50%"><a href="docs/screenshots/02-anomaly-beth.png"><img src="docs/screenshots/preview/02-anomaly-beth.png" alt="كشف الشذوذ على بيانات BETH"></a><br>كشف الشذوذ على بيانات BETH</td>
  </tr>
  <tr>
    <td align="center" width="50%"><a href="docs/screenshots/03-log-analyzer.png"><img src="docs/screenshots/preview/03-log-analyzer.png" alt="محلل السجلات: رفع ملف CSV"></a><br>محلل السجلات: رفع ملف CSV</td>
    <td align="center" width="50%"><a href="docs/screenshots/04-upload-result.png"><img src="docs/screenshots/preview/04-upload-result.png" alt="نتيجة تحليل test_logs.csv"></a><br>نتيجة تحليل test_logs.csv</td>
  </tr>
  <tr>
    <td align="center" width="50%"><a href="docs/screenshots/05-security-events.png"><img src="docs/screenshots/preview/05-security-events.png" alt="الأحداث الأمنية"></a><br>الأحداث الأمنية</td>
    <td align="center" width="50%"><a href="docs/screenshots/06-event-details.png"><img src="docs/screenshots/preview/06-event-details.png" alt="تفاصيل حدث وسبب أولويته"></a><br>تفاصيل حدث وسبب أولويته</td>
  </tr>
  <tr>
    <td align="center" width="50%"><a href="docs/screenshots/07-incident-groups.png"><img src="docs/screenshots/preview/07-incident-groups.png" alt="مجموعات الحوادث (K-Means)"></a><br>مجموعات الحوادث (K-Means)</td>
    <td align="center" width="50%"><a href="docs/screenshots/08-model-evaluation.png"><img src="docs/screenshots/preview/08-model-evaluation.png" alt="تقييم النموذج"></a><br>تقييم النموذج</td>
  </tr>
  <tr>
    <td align="center" width="50%"><a href="docs/screenshots/09-feature-importance.png"><img src="docs/screenshots/preview/09-feature-importance.png" alt="أهمية الميزات"></a><br>أهمية الميزات</td>
    <td align="center" width="50%"><a href="docs/screenshots/10-reports.png"><img src="docs/screenshots/preview/10-reports.png" alt="التقارير والتصدير"></a><br>التقارير والتصدير</td>
  </tr>
  <tr>
    <td align="center" width="50%"><a href="docs/screenshots/11-analyst-mode.png"><img src="docs/screenshots/preview/11-analyst-mode.png" alt="وضع المحلل: صفحة التأكيد"></a><br>وضع المحلل: صفحة التأكيد</td>
    <td align="center" width="50%"><a href="docs/screenshots/12-analyst-mode-events.png"><img src="docs/screenshots/preview/12-analyst-mode-events.png" alt="وضع المحلل مفعّلًا (بيانات اصطناعية)"></a><br>وضع المحلل مفعّلًا (بيانات اصطناعية)</td>
  </tr>
</table>

صور إضافية: [الواجهة بالإنجليزية](docs/screenshots/13-dashboard-english.png) · [عرض الجوال](docs/screenshots/14-mobile.png)

## التثبيت والتشغيل

المتطلبات: Windows 10 أو 11، وPython 3.12.

```powershell
git clone https://github.com/ahmedalhakimi08-del/ai-soc-log-analyzer.git
cd ai-soc-log-analyzer
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe app.py
```

ثم افتح <http://127.0.0.1:5000>. النماذج المدرّبة والبيانات الاصطناعية مرفقة، فلا حاجة إلى التدريب. للإيقاف اضغط `Ctrl+C`.

## تجربة ملف `test_logs.csv`

1. شغّل اللوحة وافتح <http://127.0.0.1:5000/analyze>.
2. اختر الملف [`data/generated/test_logs.csv`](data/generated/test_logs.csv) واضغط «تحليل الملف».
3. بعد انتهاء التحليل تظهر 600 سجل: 331 حدثًا مشبوهًا، و112 بأولوية مرتفعة. افتح «الأحداث الأمنية» لرؤية فئة كل حدث وأولويته وسببها.

## صيغة ملف CSV

ملف `.csv` بترميز UTF-8، بحد أقصى 5 ميغابايت و20000 سجل.

| الأعمدة | |
|---|---|
| **مطلوبة** | `timestamp`، `protocol`، `service`، `event_text`، `repetition_count`، `failed_login_count` |
| **اختيارية** | `record_id`، `process` |
| **للإخفاء فقط** | `source_ip`، `dest_ip`، `user` |

```csv
timestamp,protocol,service,event_text,repetition_count,failed_login_count
2026-12-15 00:28:44,UDP,ssh,file /var/www/config.php modified by user12 size changed,2,0
```

## بيانات BETH

الملفات الخام غير مرفوعة لأن أحدها يتجاوز حد GitHub ‏(100 ميغابايت). **لا تحتاجها لتشغيل اللوحة أو عرض نتائج BETH**، بل لإعادة التدريب فقط:

1. حمّل الملفات الثلاثة من [صفحة BETH على Kaggle](https://www.kaggle.com/datasets/katehighnam/beth-dataset): `labelled_training_data.csv` و`labelled_validation_data.csv` و`labelled_testing_data.csv`.
2. ضعها في المجلد `data/beth/` (أنشئه إن لم يكن موجودًا).
3. شغّل الأمر التالي في نسخة منفصلة من المشروع، لأن `--force` يستبدل النموذج والنتيجة المحفوظين:

```powershell
.\.venv\Scripts\python.exe scripts\run_beth.py --force
```

## الاختبارات

```powershell
.\.venv\Scripts\python.exe -m pytest -q
```

النتيجة: `203 passed` (203 اختبارًا ناجحًا).

## الوثائق

- [التقرير الكامل](reports/REPORT.md)، ويشمل الإفصاح عن استخدام الذكاء الاصطناعي
- [ملف شرح المشروع (PDF)](reports/project_explanation_ar.pdf)
- [دفتر Notebook](notebooks/01_project_walkthrough.ipynb)
- العرض النهائي: [PDF](presentation/final_presentation.pdf) · [HTML](presentation/final_presentation.html)

## القيود والخصوصية

السجلات الاصطناعية محدودة التنوع (قالبان لكل فئة في التطوير) ولا تمثل شبكة إنتاجية، وبيانات BETH من بيئة واحدة وهجوم الاختبار فيها متركز في عملية واحدة، لذلك لا تُعمَّم النتائج خارج هذا النطاق. النظام يساعد المحلل ولا يحسم وقوع أي هجوم. تعمل اللوحة على `127.0.0.1` فقط، وتُخفي عناوين IP وأسماء المستخدمين افتراضيًا، ولا ترسل الملفات المرفوعة إلى الإنترنت ولا تحتفظ بها على القرص بعد التحليل.
