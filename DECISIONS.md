# DECISIONS

- 2026-12-10: scope fixed to course requirement, project 28.
- 2026-12-10: environment built from conda env smartlogin (Python 3.12.11).

## Day 1 decisions (2026-12-10)

- Seed: 28 for all random generation. Output must be identical on every run.
- Size: 3000 records total = 2400 development + 600 final test.
- Classes (8): successful_login, routine_connection, failed_login, file_modification, password_guessing, port_scanning, sql_injection_attempt, path_traversal_attempt.
- Template pools: test-set message templates are reserved BEFORE any development record is generated. Development and test pools must have zero shared templates.
- IP addresses: RFC 5737 documentation ranges (192.0.2.0/24, 198.51.100.0/24, 203.0.113.0/24) or RFC 1918 private ranges only.
- Leakage rule: record_id, source_ip, dest_ip, user, event_class, severity are never used as features for classification or clustering.
- Test set is evaluated ONCE, on Day 6, after all settings are frozen.
- Near-miss normal records (routine activity resembling suspicious activity) are included on purpose, to test the review stage.
- Feature text is event_text_masked (IPs -> <IP>, users -> <USER>, destinations -> <DEST>, numbers -> <NUM>). Raw event_text is kept for review only.
- Excluded from features: record_id, source_ip, dest_ip, user, event_class, severity, scenario.
- Template pools are small (2 per class). Generalization to unseen phrasing is the evaluated property; limitation to be stated in the report.
- Correction: entries dated 2026-12-10 above were written on 2026-12-15. Dates kept as written for traceability.
## Day 2 decisions (2026-12-15)
- Feature set: event_text_masked (text), proto_TCP/proto_UDP (one-hot), repetition_count, failed_login_count, hour.

## Day 3 decisions (2026-12-15)

- Development split: 80% training, 20% validation.
- Stratified split with random_state=28.
- TF-IDF fitted on training records only.
- Random Forest with 200 trees and balanced class weights.
- Model evaluation uses development validation only.
- Primary metric: unweighted macro F1.
- Final test dataset remains reserved until Day 6.
- Uniform IP masking and stronger leakage checks.
- Synthetic operational features may contain class-related biases.
- Limited template diversity may inflate validation performance.
- Generator uses a fixed seed and reserves test records first.

## Day 4 decisions (2026-12-15)

- K-Means trained on 2400 development records only.
- Candidate K values: 2 through 8.
- Selected K: 4.
- Silhouette score: 0.48885837946603866.
- Random state: 28.
- TF-IDF and TruncatedSVD with 8 components.
- StandardScaler for operational features.
- Manual review: 5 samples per cluster.
- Clusters 0 and 1: Not useful.
- Clusters 2 and 3: Useful.
- Existing feature extraction remains unchanged.
- Additional leakage tests remain pending.
- Final test remains reserved until Day 6.
- Baseline keywords were derived from development templates. Expected to generalize poorly to test templates; this is a measured limitation, not a tuning target.
- Correction: the leakage-tests-pending note above is outdated; tests/test_leakage.py exists and passes (5 tests).
- FROZEN at commit 5bdf68c (day 5). No setting may change after this line before the day 6 evaluation.
- Development split is random stratified 80/20 (seed 28). Validation scores are not evidence of generalization; the test set is.
- Manual cluster review (day 4): samples read by the student via PowerShell; verdicts and reasons were drafted with AI assistance and approved by the student. Not an independent review.
- Day 6 test result (run once): classifier macro F1 0.7485, accuracy 0.7883; keyword baseline macro F1 0.1142. Gap from validation (1.0) reported as a generalization limitation. No change made after the test run.
- dashboard_rows.csv uses predictions on all 2400 development records, including the 1920 used for training. These counts are in-sample and are for display only. They are not evaluation results. Test set not used.

## 2026-12-17: cluster wired into the dashboard

- Gap found: README listed the cluster as shown in the dashboard, but dashboard_rows.csv had no cluster column.
- Fix: build_dashboard_data.py loads the frozen models/cluster.joblib and calls predict only. No refit, cluster.py not re-run.
- Verified: predicted clusters equal the saved labels_ for all 2400 development records, sizes equal cluster_metrics.json (0:866, 1:1275, 2:113, 3:146), and all 20 records in cluster_samples.csv keep their reviewed cluster. Tests added.
- cluster_verdict (useful / not_useful) is read from reports/cluster_review.md.
- Existing dashboard columns are unchanged (same predicted_class, priority, reason for every row). Frozen models and test_evaluation.json untouched.
- .gitattributes added (text=auto, *.joblib binary) so CRLF-only changes stop showing as modifications.

## 2026-12-17: feature importance and alert detail page

- scripts/build_feature_importance.py reads the frozen classifier.joblib and writes reports/feature_importance.csv (263 features). No training, no prediction, test set not used.
- Finding: the top features are masking tokens (<DEST> 5.9%, <USER> 4.1%, <IP> 4.0%) plus failed_login_count (4.6%). Read as a post-freeze observation, not a cause.
- dashboard_rows.csv gains masked text and operational fields for the detail page /alerts/<record_id>. Raw IPs and user names are never written; a test checks this.
- Per-alert 'important words' = globally important text features present in the record. Labelled as a reading aid, not attribution.

## 2026-12-17: phase 5 dashboard redesign and walkthrough notebook

- Dashboard split into five pages (overview, evaluation, alerts, K-Means, features) with a sidebar. All values still read from reports/ and the frozen models; no training, no re-evaluation.
- Charts are local vanilla JavaScript (static/js/charts.js) with tooltips and click-to-filter; no CDN, works offline. Each chart has a data table fallback.
- /api/alerts serves the alerts table (search, filters, whitelisted sort on record_id, priority, predicted_class, cluster; 50 per page). Only fixed masked columns leave the server.
- Per-class precision, recall and F1 on the evaluation page are arithmetic on the frozen confusion matrix; their mean equals the frozen macro F1 (0.7485).
- notebooks/01_project_walkthrough.ipynb reads existing files only and checks SHA-256 of models/ and reports/ before and after. Executed once and saved with outputs.
- requirements-notebook.txt (ipykernel, jupyterlab) is optional and separate from requirements.txt.

## 2026-12-17: Arabic display localization (phase 5 review)

- Display only. Pages, charts, tables, the alert detail page and the notebook show Arabic first with the original English term or class code in parentheses, e.g. "port scanning" shown as its Arabic name followed by (port_scanning).
- Unchanged: data files, models, frozen results, numbers, routes and the /api/alerts JSON (class codes stay in English; the alerts table maps them to Arabic in the browser).
- Masked log text is never translated; a legend explains <IP>, <USER>, <DEST>, <NUM>.
- Priority reasons stored in English are shown with an Arabic translation beside them; the stored text is not changed.
- Wording: "records" for data counts, "alerts" only where priority is meant. The 600 high-priority alerts (25% of 2400 development records) are distinct from the 600 independent test records.

## 2026-12-18: phase 6, Log Analyzer upload, reports and bilingual interface

- New page /analyze: a CSV upload analysed on the local machine with the FROZEN models (predict only, nothing refit). Same masking and features as training; a test runs 400 development records through the upload path and gets exactly the frozen predicted_class, cluster, priority, reason and masked text.
- Required columns are not imputed (timestamp, protocol, service, event_text, repetition_count, failed_login_count): a guessed value would silently change the predictions. A file with missing columns or invalid values is rejected with the column names and line numbers.
- Upload safety: .csv only, 5 MB and 20000 rows, UTF-8 only, no NUL bytes; names with paths, "..", backslashes or control characters rejected; the client file name is never used in a path; the upload goes to a random temporary file that is deleted in a finally block; form token against cross-site posts; Content-Security-Policy limited to this server.
- Extra masking for uploads after the training masking: values from the file's own source_ip/dest_ip/user columns, any user<digits> token, and IPv6 addresses. Identifier columns are dropped after masking. Results live in memory only (last 5 analyses).
- Anomaly detection: the project has no saved, evaluated anomaly model and the data has no anomaly labels to validate one. A count would be unverifiable, so the dashboard shows "not available" instead of a number. Adding an unsupervised detector later would need its own development-only fitting and a documented evaluation.
- "Suspicious" = predicted class in the classes src/priority.py already treats as security-relevant (high-risk + medium-risk); "normal" = successful_login and routine_connection. No new threshold was introduced.
- Analysis time is measured for uploads only; for the frozen development rows it was never recorded, so the card says "not recorded".
- Timeline uses the development timestamps (only record_id and timestamp are read from dev_logs.csv). There is no process column in the data, so the dashboard shows the most frequent services and says so; a process chart appears only when an uploaded file has a process column.
- Detail page shows the share of the 200 trees voting for each class (predict_proba of the frozen model). Labelled as an uncalibrated confidence signal, not a probability.
- Reports page: CSV export (UTF-8 BOM, formula-injection prefix ') and an Arabic RTL PDF drawn with matplotlib, which the project already uses; no new dependency.
- Interface language: Arabic default (RTL) with an English (LTR) switch stored in a cookie. Display only; data, models and API codes unchanged. One existing test was updated because the sidebar labels changed by request (Dashboard, Log Analyzer, Security Events, Incident Groups, Model Evaluation, Reports); its page keys are unchanged.
- samples/sample_upload.csv is a demo input from the project generator with seed 2026 and development templates only; it is never used to train, tune or score.

## 2026-12-18: real-data anomaly detection on BETH (separate track)

- Reason: the syslog data is synthetic (allowed by the course table: public or generated logs). To add a measurement on real data without touching the frozen syslog model, BETH (Highnam et al., 2021) was added as a separate track. Loghub was tried first in a scratch copy and dropped: it has no security labels, so its labels would have come from our own text rules.
- BETH is kernel process events, not syslog text, so the Random Forest is not applied to it. Unsupervised Isolation Forest (100 trees, seed 28) on seven per-event features following the dataset authors' preprocessing; sus/evil are never features.
- Splits as published: fit on train only, threshold on validation only (95th percentile of scores, 5% alert budget), test scored once. scripts/run_beth.py refuses to overwrite reports/beth_evaluation.json without --force. Run once on the student's machine on 2026-12-18.
- Test result (evil): AUROC 0.8944, precision 0.9754, recall 0.9142, F1 0.9438, false positive rate 0.1195. Reported as is. Evil share in test is 83.8%, so precision is not the headline metric; AUROC is.
- A no-learning rule (userId >= 1000) is shown next to it and scores higher at the threshold (F1 0.9841). Kept on the page and in the report rather than hidden.
- data/beth/ added to .gitignore (about 300 MB); models/beth_iforest.joblib is under the already ignored models/.
- The syslog dashboard's anomaly card stays "not available": the BETH detector does not apply to syslog rows. The card links to the new /anomaly page.

## 2026-12-18: visual redesign "Porcelain Blue" (interface only)

- The dark green "RASD" design was rejected by the student. Three static previews were built in design_previews/ (option1_ink_ivory, option2_porcelain_blue, option3_sand_copper) and option 2 was chosen.
- Only the look changed: static/css/theme.css, layout.css, components.css, pages.css, responsive.css and presentation.css were rewritten with the same class names, so templates, JavaScript, routes, models, frozen results and the analyst mode work as before. The previous templates and static files are kept in design_previews/_backup_dark_ui/.
- Light page (#F2F5F9), white panels separated by soft shadows instead of borders, deep-blue navigation column (#15365E) with line icons, no grid background, no black, green or purple. Blue = synthetic syslog track, amber = real BETH track, red/orange/light blue = high/medium/low priority. Each track on the overview leads with one large number (AUROC for BETH, Macro F1 for syslog).
- The page has a single scrollbar: the navigation column is sticky and hides its own scrollbar; on phones it becomes a top bar whose menu opens in place.
- The name RASD was dropped everywhere; the official name is recorded in the 2026-12-20 entry below. New logo: shield with a pulse line.
- IBM Plex Sans Arabic (SIL OFL 1.1, static/fonts/OFL.txt) is bundled so the dashboard renders the same offline; the presentation inlines it. tests/test_dashboard_ui.py now skips the binary font folder when scanning static files for remote URLs.

## 2026-12-18: final version (interface, analyst mode, presentation)

- First visual identity (dark, replaced by the redesign above): own logo, no purple. Colour carries meaning: amber = real BETH data, teal = synthetic syslog model, sky = uploaded file, red = analyst mode and high priority. The sidebar groups pages by track so the two sets of numbers are never mixed.
- CSS split by role: theme (tokens), layout (shell), components, pages, responsive. dashboard.css and soc.css were merged into these and deleted; no template loaded them any more.
- BETH display files: scripts/build_beth_views.py reads the saved detector and threshold and writes reports/beth_views.json (score histograms, 51-point ROC, events per event name) and reports/beth_alert_samples.csv (10 random test events per confusion cell, seed 28). No fitting; it refuses to write unless the saved model reproduces the saved TP count exactly. beth_evaluation.json is unchanged.
- Hand-typed numbers removed from templates (tree count, top confusion, missed attacks, K range, ROC knee): they are now read from models and reports.
- Local analyst mode: masked view stays the default. Switching on needs a tick on /analyst, a valid form token and a request from 127.0.0.1/::1; one button hides everything again. Uploaded files keep original fields only with two explicit ticks, in memory only. Unmasked export is CSV only, POST with token and a tick per download, otherwise 403; the PDF always stays masked. Reason: the user asked for a useful investigation view without weakening the default privacy.
- Final presentation is generated (scripts/build_presentation.py) from reports/ and the frozen models; the slide template holds no result numbers (tested).
- Notebook: section 13 added for BETH, reading the JSON files only; the frozen-file fingerprint check still passes.
- No model, data or frozen result changed. Tests: 201 passed.

## 2026-12-20: final product name

- The official name is now "SOC Log Analysis Platform" (منصة تحليل سجلات مركز العمليات الأمنية). Only the product name changed, in the interface, page titles, logo label, report, notebook, presentation and documentation. The machine-learning explanations and the AI-use disclosure are unchanged.
- No model, data or frozen result changed. The presentation was rebuilt from the same result files with new screenshots.
- README.md is now in English, with final English screenshots in docs/screenshots/. Tests: 203 passed.
