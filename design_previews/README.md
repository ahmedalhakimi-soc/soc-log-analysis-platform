# نماذج التصميم المؤقتة (design_previews)

ثلاثة نماذج للمعاينة فقط. **لم يُطبَّق أي منها على المشروع**، والواجهة الحالية لم تُحذف أو تُعدَّل.
كل نموذج ملفات HTML وCSS وJavaScript مستقلة، والأرقام تُقرأ من `shared/data.js` الذي يُبنى من ملفات `reports/` الحقيقية:

```powershell
.\.venv\Scripts\python.exe design_previews\build_data.py
```

افتح أي ملف بالنقر المزدوج (يعمل دون خادم ودون إنترنت):

| النموذج | الرئيسية | صفحة BETH |
|---|---|---|
| 1 · حبر وعاج (Ink & Ivory) | `option1_ink_ivory/index.html` | `option1_ink_ivory/beth.html` |
| 2 · أزرق خزفي (Porcelain Blue) | `option2_porcelain_blue/index.html` | `option2_porcelain_blue/beth.html` |
| 3 · رمل ونحاس (Sand & Copper) | `option3_sand_copper/index.html` | `option3_sand_copper/beth.html` |

الخطوط عربية مفتوحة المصدر (SIL OFL) مضمّنة في `shared/fonts.css`. روابط الصفحات الأخرى في القائمة للمعاينة فقط.
بعد اختيار نموذج يُطبَّق على قوالب المشروع الحقيقية، ثم يُحذف هذا المجلد.
