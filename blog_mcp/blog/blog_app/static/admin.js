// Editor behavior: live preview, image upload (button, paste, drag and drop), Ctrl/Cmd+S,
// unsaved-changes warning, and confirmation prompts. No libraries; served from /static
// so the page's Content-Security-Policy can forbid inline script.
(function () {
  "use strict";

  // Ask before any form marked data-confirm (delete buttons).
  document.addEventListener("submit", function (event) {
    var message = event.target.getAttribute && event.target.getAttribute("data-confirm");
    if (message && !window.confirm(message)) {
      event.preventDefault();
    }
  });

  var form = document.getElementById("editor");
  if (!form) {
    return;
  }
  var csrf = form.getAttribute("data-csrf");
  var body = document.getElementById("body");
  var preview = document.getElementById("preview");
  var status = document.getElementById("upload-status");
  var fileInput = document.getElementById("image-file");
  var dirty = false;
  var submitting = false;

  // --- live preview: the server renders it with the same renderer the blog uses ---
  var timer = null;
  var latest = 0;
  function renderPreview() {
    var ticket = ++latest;
    fetch("/admin/preview", {
      method: "POST",
      headers: { "Content-Type": "text/plain; charset=utf-8", "X-CSRF-Token": csrf },
      credentials: "same-origin",
      body: body.value
    }).then(function (response) {
      return response.ok ? response.text() : "";
    }).then(function (html) {
      if (ticket === latest) {
        preview.innerHTML = html;
      }
    }).catch(function () { /* keep the last good preview */ });
  }
  function schedulePreview() {
    window.clearTimeout(timer);
    timer = window.setTimeout(renderPreview, 250);
  }
  // --- word count and the unsaved-changes marker ---
  var wordCount = document.getElementById("word-count");
  var dirtyMark = document.getElementById("dirty");
  function countWords() {
    if (!wordCount) { return; }
    var words = body.value.replace(/[#*_`>\[\]()!-]/g, " ").split(/\s+/).filter(Boolean).length;
    wordCount.textContent = words + (words === 1 ? " word" : " words") + " · " + Math.max(1, Math.ceil(words / 200)) + " min read";
  }
  function markDirty() {
    dirty = true;
    if (dirtyMark) { dirtyMark.hidden = false; }
  }
  body.addEventListener("input", function () { markDirty(); countWords(); schedulePreview(); });
  form.addEventListener("input", markDirty);
  countWords();
  renderPreview();

  // --- formatting toolbar and shortcuts: wrap the selection, or insert a placeholder ---
  var toolbar = form.querySelector(".toolbar");
  function wrap(before, after, placeholder) {
    var start = body.selectionStart;
    var end = body.selectionEnd;
    var chosen = body.value.slice(start, end) || placeholder;
    body.setRangeText(before + chosen + after, start, end, "end");
    body.selectionStart = start + before.length;
    body.selectionEnd = start + before.length + chosen.length;
  }
  function prefixLines(prefix, numbered) {
    var value = body.value;
    var start = value.lastIndexOf("\n", body.selectionStart - 1) + 1;
    var end = body.selectionEnd;
    var lines = value.slice(start, end).split("\n");
    var text = lines.map(function (line, i) { return (numbered ? (i + 1) + ". " : prefix) + line; }).join("\n");
    body.setRangeText(text, start, end, "end");
  }
  var formats = {
    bold: function () { wrap("**", "**", "bold text"); },
    italic: function () { wrap("*", "*", "italic text"); },
    code: function () { wrap("`", "`", "code"); },
    link: function () { wrap("[", "](https://)", "link text"); },
    heading: function () { prefixLines("## "); },
    quote: function () { prefixLines("> "); },
    list: function () { prefixLines("- "); },
    ordered: function () { prefixLines("", true); },
    codeblock: function () { wrap("\n```\n", "\n```\n", "code"); }
  };
  function applyFormat(name) {
    body.focus();
    formats[name]();
    markDirty();
    countWords();
    schedulePreview();
  }
  if (toolbar) {
    toolbar.hidden = false; // only useful with JavaScript, so it is hidden in the HTML
    toolbar.addEventListener("click", function (event) {
      var button = event.target.closest && event.target.closest("button[data-md]");
      if (button) { applyFormat(button.getAttribute("data-md")); }
    });
  }
  body.addEventListener("keydown", function (event) {
    if (!(event.ctrlKey || event.metaKey) || event.altKey) { return; }
    var name = { b: "bold", i: "italic", k: "link" }[event.key.toLowerCase()];
    if (name) {
      event.preventDefault();
      applyFormat(name);
    }
  });

  // --- images ---
  function insertAtCursor(text) {
    var start = body.selectionStart;
    var end = body.selectionEnd;
    body.value = body.value.slice(0, start) + text + body.value.slice(end);
    body.selectionStart = body.selectionEnd = start + text.length;
    body.focus();
    markDirty();
    countWords();
    schedulePreview();
  }
  function upload(file) {
    if (!file || file.type.indexOf("image/") !== 0) {
      status.textContent = "That is not an image.";
      return;
    }
    status.textContent = "Uploading…";
    var data = new FormData();
    data.append("file", file);
    fetch("/admin/upload", {
      method: "POST",
      headers: { "X-CSRF-Token": csrf },
      credentials: "same-origin",
      body: data
    }).then(function (response) {
      return response.json().then(function (json) { return { ok: response.ok, json: json }; });
    }).then(function (result) {
      if (!result.ok) {
        status.textContent = result.json.error || "Upload failed.";
        return;
      }
      var alt = file.name.replace(/\.[^.]+$/, "").replace(/[\[\]]/g, "");
      insertAtCursor("![" + alt + "](" + result.json.url + ")\n");
      status.textContent = "Image added.";
    }).catch(function () {
      status.textContent = "Upload failed.";
    });
  }
  fileInput.addEventListener("change", function () {
    if (fileInput.files.length) { upload(fileInput.files[0]); }
    fileInput.value = "";
  });
  body.addEventListener("paste", function (event) {
    var items = (event.clipboardData && event.clipboardData.files) || [];
    if (items.length && items[0].type.indexOf("image/") === 0) {
      event.preventDefault();
      upload(items[0]);
    }
  });
  body.addEventListener("dragover", function (event) {
    event.preventDefault();
    body.parentNode.classList.add("dragging");
  });
  body.addEventListener("dragleave", function () { body.parentNode.classList.remove("dragging"); });
  body.addEventListener("drop", function (event) {
    body.parentNode.classList.remove("dragging");
    var files = (event.dataTransfer && event.dataTransfer.files) || [];
    if (files.length) {
      event.preventDefault();
      upload(files[0]);
    }
  });

  // --- attachments: choosing files uploads them in place (no reload, so unsaved text is safe) ---
  var attachForm = document.getElementById("attach-form");
  var attachList = document.getElementById("attachment-list");
  if (attachForm && attachList) {
    var attachInput = document.getElementById("attach-input");
    var attachStatus = document.getElementById("attach-status");
    attachForm.querySelector("button[type=submit]").hidden = true; // without JavaScript the button is the way to upload
    attachInput.removeAttribute("required");

    var sendOne = function (file) {
      var data = new FormData();
      data.append("file", file);
      return fetch(attachForm.getAttribute("action"), {
        method: "POST",
        headers: { "X-CSRF-Token": csrf, "Accept": "application/json" },
        credentials: "same-origin",
        body: data
      }).then(function (response) {
        return response.text().then(function (text) {
          var json = null;
          try { json = JSON.parse(text); } catch (ignored) { /* not JSON: a size or proxy error */ }
          return { status: response.status, json: json };
        });
      }).then(function (result) {
        if (result.json && result.json.html) { attachList.innerHTML = result.json.html; }
        if (result.json) { return result.json.error || ""; }
        return result.status === 413 ? "That file is too large." : "Upload failed.";
      }).catch(function () { return "Upload failed."; });
    };

    attachInput.addEventListener("change", function () {
      var files = Array.prototype.slice.call(attachInput.files);
      attachInput.value = "";
      var done = 0;
      var firstError = "";
      files.reduce(function (chain, file) {
        return chain.then(function () {
          attachStatus.textContent = "Uploading " + file.name + "…";
          return sendOne(file).then(function (error) {
            if (error) { firstError = firstError || file.name + ": " + error; } else { done += 1; }
          });
        });
      }, Promise.resolve()).then(function () {
        attachStatus.textContent = firstError || (done === 1 ? "File attached." : done + " files attached.");
      });
    });

    attachList.addEventListener("click", function (event) {
      var button = event.target.closest && event.target.closest("button[data-insert]");
      if (button) { insertAtCursor(button.getAttribute("data-insert")); }
    });
  }

  // --- save shortcut and leaving with unsaved edits ---
  document.addEventListener("keydown", function (event) {
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "s") {
      event.preventDefault();
      submitting = true;
      var save = form.querySelector('button[name="action"][value="save"]');
      if (save) { save.click(); } else { form.submit(); }
    }
  });
  form.addEventListener("submit", function () { submitting = true; });
  window.addEventListener("beforeunload", function (event) {
    if (dirty && !submitting) {
      event.preventDefault();
      event.returnValue = "";
    }
  });
})();
