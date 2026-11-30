// Public site behaviour. Progressive enhancement: every form also works without JavaScript.
(function () {
  "use strict";

  const header = document.getElementById("siteHeader");
  if (header) {
    const onScroll = () => header.classList.toggle("scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Reveal on scroll (respects reduced motion via CSS)
  const reveals = document.querySelectorAll(".reveal");
  if ("IntersectionObserver" in window && reveals.length) {
    const io = new IntersectionObserver((entries) => {
      entries.forEach((e) => { if (e.isIntersecting) { e.target.classList.add("in"); io.unobserve(e.target); } });
    }, { rootMargin: "0px 0px -40px 0px" });
    reveals.forEach((el) => io.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add("in"));
  }

  if (window.bootstrap) document.querySelectorAll(".toast").forEach((el) => bootstrap.Toast.getOrCreateInstance(el, { delay: 6000 }).show());

  // Copy link
  document.querySelectorAll("[data-copy-url]").forEach((btn) => {
    btn.addEventListener("click", async () => {
      try { await navigator.clipboard.writeText(btn.dataset.copyUrl); btn.innerHTML = '<i class="bi bi-check2"></i>'; }
      catch (e) { window.prompt("Copy this link:", btn.dataset.copyUrl); }
    });
  });

  // Comment replies
  const commentForm = document.querySelector("[data-comment-form]");
  if (commentForm) {
    const parent = commentForm.querySelector("input[name=parent]");
    const box = commentForm.querySelector("[data-replying]");
    document.querySelectorAll("[data-reply-to]").forEach((btn) => btn.addEventListener("click", () => {
      parent.value = btn.dataset.replyTo;
      box.querySelector("[data-replying-name]").textContent = btn.dataset.replyName;
      box.classList.remove("d-none");
      commentForm.querySelector("textarea").focus();
    }));
    const cancel = commentForm.querySelector("[data-cancel-reply]");
    if (cancel) cancel.addEventListener("click", () => { parent.value = ""; box.classList.add("d-none"); });
  }

  // AJAX submission for lead and comment forms, with inline server-side errors.
  document.querySelectorAll("form[data-ajax-form]").forEach((form) => {
    form.addEventListener("submit", async (e) => {
      if (!window.fetch) return;
      e.preventDefault();
      const btn = form.querySelector("button[type=submit]");
      const alertBox = form.querySelector(".form-alert");
      const success = form.querySelector(".form-success");
      form.querySelectorAll("[data-error-for]").forEach((el) => (el.textContent = ""));
      form.querySelectorAll(".is-invalid").forEach((el) => el.classList.remove("is-invalid"));
      if (alertBox) alertBox.classList.add("d-none");
      const original = btn ? btn.innerHTML : "";
      if (btn) { btn.disabled = true; btn.innerHTML = '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Sending...'; }
      const data = new FormData(form);
      const params = new URLSearchParams(window.location.search);
      ["utm_source", "utm_medium", "utm_campaign"].forEach((k) => { if (params.get(k)) data.append(k, params.get(k)); });
      try {
        const res = await fetch(form.action, { method: "POST", body: data, headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" }, credentials: "same-origin" });
        const json = await res.json();
        if (json.ok) {
          if (json.redirect) { window.location.href = json.redirect; return; }
          [...form.elements].forEach((el) => { if (el.type !== "hidden" && el.tagName !== "BUTTON") el.closest("[data-field]")?.classList.add("d-none"); });
          if (btn) btn.closest(".col-12")?.classList.add("d-none");
          if (success) { success.textContent = json.message; success.classList.remove("d-none"); success.focus(); }
          if (json.comment && !json.pending) {
            const list = document.querySelector("[data-comment-list]");
            document.querySelector("[data-no-comments]")?.remove();
            const art = document.createElement("article");
            art.className = "comment";
            const name = document.createElement("div"); name.className = "fw-semibold text-dark"; name.textContent = json.comment.name;
            const body = document.createElement("div"); body.textContent = json.comment.body;
            art.append(name, body); list.appendChild(art);
          }
          if (window.gtag) window.gtag("event", "generate_lead", { form: form.action });
        } else {
          const errors = json.errors || {};
          Object.entries(errors).forEach(([field, msgs]) => {
            const slot = form.querySelector(`[data-error-for="${field}"]`);
            if (slot) {
              slot.textContent = msgs.join(" ");
              form.querySelectorAll(`[name="${field}"]`).forEach((input) => input.classList.add("is-invalid"));
            } else if (alertBox) { alertBox.textContent = msgs.join(" "); alertBox.classList.remove("d-none"); }
          });
          const first = form.querySelector(".is-invalid");
          if (first) first.focus();
        }
      } catch (err) {
        form.submit(); // network or parse problem: fall back to a normal POST
        return;
      } finally {
        if (btn) { btn.disabled = false; btn.innerHTML = original; }
      }
    });
  });
})();
