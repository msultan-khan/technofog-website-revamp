// Dashboard behaviour: mobile sidebar, toasts, confirmation modal, select-all helpers. No dependencies beyond Bootstrap.
(function () {
  "use strict";

  // Mobile sidebar
  const sidebar = document.getElementById("dashSidebar");
  const backdrop = document.getElementById("dashBackdrop");
  function setSidebar(open) {
    if (!sidebar) return;
    sidebar.classList.toggle("show", open);
    if (backdrop) backdrop.classList.toggle("show", open);
    document.querySelectorAll("[data-sidebar-toggle]").forEach((b) => b.setAttribute("aria-expanded", String(open)));
  }
  document.querySelectorAll("[data-sidebar-toggle]").forEach((btn) =>
    btn.addEventListener("click", () => setSidebar(!sidebar.classList.contains("show")))
  );
  if (backdrop) backdrop.addEventListener("click", () => setSidebar(false));
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") setSidebar(false); });

  // Toasts from Django messages
  document.querySelectorAll(".toast").forEach((el) => bootstrap.Toast.getOrCreateInstance(el, { delay: 5000 }).show());

  // Confirmation modal: any <form data-confirm="message"> asks before submitting.
  const modalEl = document.getElementById("confirmModal");
  let pendingForm = null;
  if (modalEl) {
    const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
    document.querySelectorAll("form[data-confirm]").forEach((form) => {
      form.addEventListener("submit", (e) => {
        if (form.dataset.confirmed === "1") return;
        e.preventDefault();
        pendingForm = form;
        modalEl.querySelector("[data-confirm-message]").textContent = form.dataset.confirm;
        const okBtn = modalEl.querySelector("[data-confirm-ok]");
        okBtn.textContent = form.dataset.confirmLabel || "Confirm";
        okBtn.className = "btn " + (form.dataset.confirmVariant === "primary" ? "btn-primary" : "btn-danger");
        modal.show();
      });
    });
    modalEl.querySelector("[data-confirm-ok]").addEventListener("click", () => {
      if (!pendingForm) return;
      pendingForm.dataset.confirmed = "1";
      modal.hide();
      pendingForm.requestSubmit ? pendingForm.requestSubmit() : pendingForm.submit();
    });
  }

  // Permission groups: select all / none within a group
  document.querySelectorAll("[data-perm-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const group = btn.closest(".perm-group");
      const on = btn.dataset.permToggle === "all";
      group.querySelectorAll("input[type=checkbox]:not(:disabled)").forEach((cb) => (cb.checked = on));
    });
  });

  // Permission filter
  const permFilter = document.getElementById("permFilter");
  if (permFilter) {
    permFilter.addEventListener("input", () => {
      const q = permFilter.value.trim().toLowerCase();
      document.querySelectorAll(".perm-item").forEach((item) => {
        item.classList.toggle("d-none", q && !item.textContent.toLowerCase().includes(q));
      });
      document.querySelectorAll(".perm-group").forEach((g) => {
        g.classList.toggle("d-none", !g.querySelector(".perm-item:not(.d-none)"));
      });
    });
  }

  // Client-side validation styling (server-side validation remains authoritative)
  document.querySelectorAll("form.needs-validation").forEach((form) => {
    form.addEventListener("submit", (e) => {
      if (!form.checkValidity()) { e.preventDefault(); e.stopPropagation(); }
      form.classList.add("was-validated");
    });
  });

  // Auto-submit filters
  document.querySelectorAll("[data-autosubmit]").forEach((el) => el.addEventListener("change", () => el.form.submit()));
})();

// ---------------------------------------------------------------- media library modal (shared by pickers, editor and builder)
window.MediaLibrary = (function () {
  "use strict";
  const modalEl = document.getElementById("mediaModal");
  if (!modalEl) return { open() {} };
  const modal = bootstrap.Modal.getOrCreateInstance(modalEl);
  const grid = modalEl.querySelector("[data-media-grid]");
  const search = modalEl.querySelector("[data-media-search]");
  const status = modalEl.querySelector("[data-media-status]");
  const upload = modalEl.querySelector("[data-media-upload]");
  const csrf = (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || (document.querySelector("[name=csrfmiddlewaretoken]") || {}).value || "";
  let state = { kind: "", page: 1, pages: 1, onPick: null, q: "" };

  function tile(a) {
    const col = document.createElement("div");
    col.className = "col-4 col-md-3 col-xl-2";
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "media-tile";
    const thumb = document.createElement("div");
    thumb.className = "thumb";
    if (a.thumb) { const img = document.createElement("img"); img.src = a.thumb; img.alt = ""; img.loading = "lazy"; thumb.appendChild(img); }
    else if (a.kind === "video") { thumb.innerHTML = '<i class="bi bi-file-earmark-play fs-2 text-muted"></i>'; }
    else { thumb.innerHTML = '<i class="bi bi-file-earmark-text fs-2 text-muted"></i>'; }
    const meta = document.createElement("div");
    meta.className = "meta";
    meta.textContent = a.title;
    btn.append(thumb, meta);
    btn.addEventListener("click", () => { if (state.onPick) state.onPick(a); modal.hide(); });
    col.appendChild(btn);
    return col;
  }

  async function load() {
    const url = new URL(modalEl.dataset.api, window.location.origin);
    if (state.kind) url.searchParams.set("kind", state.kind);
    if (state.q) url.searchParams.set("q", state.q);
    url.searchParams.set("page", state.page);
    status.textContent = "Loading...";
    const res = await fetch(url, { credentials: "same-origin" });
    const data = await res.json();
    state.pages = data.pages;
    grid.replaceChildren(...data.results.map(tile));
    if (!data.results.length) grid.innerHTML = '<p class="text-muted">No files yet. Upload one above.</p>';
    status.textContent = `Page ${data.page} of ${data.pages}`;
    modalEl.querySelector("[data-media-upload-label]").classList.toggle("d-none", !data.can_upload);
  }

  let t;
  search.addEventListener("input", () => { clearTimeout(t); t = setTimeout(() => { state.q = search.value; state.page = 1; load(); }, 250); });
  modalEl.querySelector("[data-media-prev]").addEventListener("click", () => { if (state.page > 1) { state.page--; load(); } });
  modalEl.querySelector("[data-media-next]").addEventListener("click", () => { if (state.page < state.pages) { state.page++; load(); } });
  upload.addEventListener("change", async () => {
    const fd = new FormData();
    [...upload.files].forEach((f) => fd.append("files", f));
    status.textContent = "Uploading...";
    const res = await fetch(modalEl.dataset.upload, { method: "POST", body: fd, headers: { "X-CSRFToken": csrf, "X-Requested-With": "XMLHttpRequest" }, credentials: "same-origin" });
    const data = await res.json();
    upload.value = "";
    if (data.errors && data.errors.length) status.textContent = data.errors.join(" ");
    state.page = 1;
    await load();
    if (data.assets && data.assets.length === 1 && state.onPick) { state.onPick(data.assets[0]); modal.hide(); }
  });

  return {
    open(kind, onPick) { state = { kind: kind || "", page: 1, pages: 1, onPick, q: "" }; search.value = ""; modal.show(); load(); },
  };
})();

// ---------------------------------------------------------------- media picker widgets
document.querySelectorAll("[data-media-picker]").forEach((picker) => {
  const input = picker.querySelector("[data-media-value]");
  const preview = picker.querySelector("[data-media-preview]");
  const name = picker.querySelector("[data-media-name]");
  const clear = picker.querySelector("[data-media-clear]");
  picker.querySelector("[data-media-choose]").addEventListener("click", () => {
    window.MediaLibrary.open(picker.dataset.kind, (a) => {
      input.value = a.id;
      preview.innerHTML = a.thumb ? `<img src="${a.thumb}" alt="">` : '<i class="bi bi-file-earmark-text fs-3 text-muted"></i>';
      name.textContent = a.title;
      clear.classList.remove("d-none");
    });
  });
  clear.addEventListener("click", () => { input.value = ""; preview.innerHTML = '<i class="bi bi-image fs-3 text-muted"></i>'; name.textContent = "None selected"; clear.classList.add("d-none"); });
});

// ---------------------------------------------------------------- rich text (Quill); HTML is sanitised again on the server
document.querySelectorAll("[data-richtext-wrap]").forEach((wrap) => {
  if (!window.Quill) return;
  const holder = wrap.querySelector("[data-richtext-editor]");
  const input = wrap.querySelector("[data-richtext-input]");
  const full = holder.dataset.toolbar !== "basic";
  const toolbar = full
    ? [[{ header: [2, 3, 4, false] }], ["bold", "italic", "underline", "strike"], [{ list: "ordered" }, { list: "bullet" }], ["blockquote", "code-block", "link"], [{ align: [] }], ["image", "video"], ["clean"]]
    : [["bold", "italic", "underline"], [{ list: "ordered" }, { list: "bullet" }], ["link"], ["clean"]];
  const quill = new Quill(holder, { theme: "snow", modules: { toolbar: { container: toolbar, handlers: {
    image() {
      const range = quill.getSelection(true);
      window.MediaLibrary.open("image", (a) => quill.insertEmbed(range ? range.index : 0, "image", a.url, "user"));
    },
  } } } });
  quill.clipboard.dangerouslyPasteHTML(input.value || "");
  if (input.disabled) quill.enable(false);
  const sync = () => { input.value = quill.root.innerHTML === "<p><br></p>" ? "" : quill.root.innerHTML; };
  quill.on("text-change", sync);
  input.form && input.form.addEventListener("submit", sync);
});

// ---------------------------------------------------------------- inline formsets
document.querySelectorAll("[data-formset]").forEach((fs) => {
  const prefix = fs.dataset.prefix;
  const total = document.getElementById(`id_${prefix}-TOTAL_FORMS`);
  const rows = fs.querySelector("[data-formset-rows]");
  const tpl = fs.querySelector("[data-formset-empty]");
  fs.querySelector("[data-formset-add]").addEventListener("click", () => {
    const idx = parseInt(total.value, 10);
    const html = tpl.innerHTML.replace(/__prefix__/g, idx);
    const div = document.createElement("div");
    div.innerHTML = html.trim();
    const row = div.firstElementChild;
    rows.appendChild(row);
    total.value = idx + 1;
    row.querySelectorAll("[data-media-picker]").forEach(() => {});
    const first = row.querySelector("input:not([type=hidden]),select,textarea");
    if (first) first.focus();
  });
  fs.addEventListener("change", (e) => {
    if (e.target.matches("[data-delete-toggle]")) e.target.closest("[data-formset-row]").classList.toggle("to-delete", e.target.checked);
  });
});

// Auto-slug: fill slug from title/name until the slug is edited by hand
(function () {
  const slug = document.querySelector("input[name=slug]");
  const src = document.querySelector("input[name=title], input[name=name]");
  if (!slug || !src || slug.value) return;
  let touched = false;
  slug.addEventListener("input", () => (touched = true));
  src.addEventListener("input", () => {
    if (touched) return;
    slug.value = src.value.toLowerCase().normalize("NFKD").replace(/[̀-ͯ]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 120);
  });
})();
