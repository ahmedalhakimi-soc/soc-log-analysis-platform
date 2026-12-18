/* Log Analyzer upload form: file checks before sending, drag and drop, and a
 * loading state. The server repeats every check; this script only gives faster
 * feedback. The file goes to this local Flask server only. */
(function () {
  "use strict";

  var T = {};

  function t(key, vars) {
    var text = T[key] || key;
    Object.keys(vars || {}).forEach(function (k) { text = text.split("{" + k + "}").join(vars[k]); });
    return text;
  }

  document.addEventListener("DOMContentLoaded", function () {
    var form = document.getElementById("upload-form");
    if (!form) return;
    try { T = JSON.parse(document.getElementById("i18n").textContent); } catch (e) { T = {}; }
    var input = document.getElementById("logfile");
    var label = form.querySelector(".dropzone");
    var shown = document.getElementById("dz-file");
    var errorBox = document.getElementById("upload-client-error");
    var loading = document.getElementById("upload-loading");
    var submit = document.getElementById("upload-submit");
    var maxBytes = Number(form.dataset.maxBytes) || 0;

    function fail(message) {
      errorBox.textContent = message;
      errorBox.hidden = false;
    }

    function check() {
      errorBox.hidden = true;
      var file = input.files && input.files[0];
      shown.textContent = file ? file.name + " · " + (file.size / 1024).toFixed(1) + " KB" : "";
      if (!file) return false;
      if (!/\.csv$/i.test(file.name)) { fail(t("file_not_csv")); return false; }
      if (maxBytes && file.size > maxBytes) {
        fail(t("file_too_big", { max: Math.round(maxBytes / 1048576) }));
        return false;
      }
      return true;
    }

    input.addEventListener("change", check);
    ["dragenter", "dragover"].forEach(function (name) {
      label.addEventListener(name, function (e) { e.preventDefault(); label.classList.add("drag"); });
    });
    ["dragleave", "drop"].forEach(function (name) {
      label.addEventListener(name, function () { label.classList.remove("drag"); });
    });
    label.addEventListener("drop", function (e) {
      e.preventDefault();
      if (e.dataTransfer && e.dataTransfer.files.length) {
        input.files = e.dataTransfer.files;
        check();
      }
    });
    form.addEventListener("submit", function (e) {
      if (!check()) { e.preventDefault(); return; }
      loading.hidden = false;
      submit.disabled = true;
    });
  });
})();
