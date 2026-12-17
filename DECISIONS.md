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
