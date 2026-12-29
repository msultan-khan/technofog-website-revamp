// Public site behaviour. Progressive enhancement: every form also works without JavaScript.
(function () {
  "use strict";

  const header = document.getElementById("siteHeader");
  if (header) {
    const onScroll = () => header.classList.toggle("scrolled", window.scrollY > 8);
    onScroll();
    window.addEventListener("scroll", onScroll, { passive: true });
  }

  // Hero background media: if the uploaded/URL video or YouTube embed fails, hide it so the hero image shows.
  (function () {
    const media = document.querySelector(".hero-media");
    const section = media && media.closest(".section-hero-video");
    if (!media || !section) return;
    const fail = () => section.classList.add("hero-video-fallback");

    const video = media.querySelector(".hero-media-video");
    if (video) {
      let ok = false;
      const loaded = () => { ok = true; };
      video.addEventListener("loadeddata", loaded);
      video.addEventListener("canplay", loaded);
      video.addEventListener("playing", loaded);
      video.addEventListener("error", fail, true);
      media.querySelectorAll("source").forEach((source) => source.addEventListener("error", () => { if (!ok) fail(); }));
      setTimeout(() => { if (!ok) fail(); }, 8000);
      return;
    }


  })();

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
      const compact = btn && btn.classList.contains("footer-signup-submit");
      if (btn) { btn.disabled = true; btn.innerHTML = compact ? '<span class="spinner-border spinner-border-sm" aria-hidden="true"></span>' : '<span class="spinner-border spinner-border-sm me-2" aria-hidden="true"></span>Sending...'; }
      const data = new FormData(form);
      const params = new URLSearchParams(window.location.search);
      ["utm_source", "utm_medium", "utm_campaign"].forEach((k) => { if (params.get(k)) data.append(k, params.get(k)); });
      try {
        const res = await fetch(form.action, { method: "POST", body: data, headers: { "X-Requested-With": "XMLHttpRequest", Accept: "application/json" }, credentials: "same-origin" });
        const json = await res.json();
        if (json.ok) {
          if (json.redirect) { window.location.href = json.redirect; return; }
          [...form.elements].forEach((el) => { if (el.type !== "hidden" && el.tagName !== "BUTTON") el.closest("[data-field]")?.classList.add("d-none"); });
          if (btn) (btn.closest(".col-12") || btn.closest(".footer-email") || btn).classList.add("d-none");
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

(() => {
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)");
  const sections = [...document.querySelectorAll("[data-testimonial-scroll]")];
  if (!sections.length) return;
  let frame = 0;
  let easeFrame = 0;
  let lastScrollY = window.scrollY;
  const lastPeekStart = new WeakMap();
  const buttonLock = new WeakMap();
  const wasVisible = new WeakMap();
  const glide = new WeakMap();
  const peekOffset = (track) => {
    const cards = track.querySelectorAll(".testimonial-scroll-item");
    if (cards.length < 4 || !window.matchMedia("(min-width: 768px)").matches) return 0;
    return Math.round(cards[0].getBoundingClientRect().width / 2);
  };
  const sync = (section, track) => {
    const prev = section.querySelector("[data-testimonial-prev]");
    const next = section.querySelector("[data-testimonial-next]");
    const start = section.dataset.testimonialMode === "cards" ? peekOffset(track) : 0;
    const end = Math.max(start, track.scrollWidth - track.clientWidth);
    if (prev) prev.disabled = track.scrollLeft <= start + 2;
    if (next) next.disabled = track.scrollLeft >= end - 2;
  };
  const glideState = (section, track) => {
    let state = glide.get(section);
    if (!state) {
      state = { current: track.scrollLeft, target: track.scrollLeft };
      glide.set(section, state);
    }
    return state;
  };
  const ease = () => {
    easeFrame = 0;
    let moving = false;
    sections.forEach((section) => {
      const track = section.querySelector("[data-scroll-track]");
      const state = glide.get(section);
      if (!track || !state || buttonLock.get(section)) return;
      const diff = state.target - state.current;
      if (Math.abs(diff) < 0.4) state.current = state.target;
      else {
        state.current += diff * 0.18;
        moving = true;
      }
      track.scrollLeft = state.current;
      sync(section, track);
    });
    if (moving) easeFrame = window.requestAnimationFrame(ease);
  };
  const startEase = () => { if (!easeFrame) easeFrame = window.requestAnimationFrame(ease); };
  const update = () => {
    frame = 0;
    const scrollY = window.scrollY;
    const delta = scrollY - lastScrollY;
    lastScrollY = scrollY;
    sections.forEach((section) => {
      const track = section.querySelector("[data-scroll-track]");
      if (!track) return;
      const cardsMode = section.dataset.testimonialMode === "cards";
      const start = cardsMode ? peekOffset(track) : 0;
      const end = Math.max(start, track.scrollWidth - track.clientWidth);
      section.classList.remove("is-scroll-driven");
      section.style.removeProperty("height");
      section.style.removeProperty("--testimonial-shift");
      const rect = section.getBoundingClientRect();
      const visible = rect.bottom > 80 && rect.top < window.innerHeight - 40;
      const stayedVisible = visible && wasVisible.get(section);
      wasVisible.set(section, visible);
      const state = glideState(section, track);
      if (!reducedMotion.matches && visible && delta !== 0 && !buttonLock.get(section) && end - start > 2 && (stayedVisible || Math.abs(delta) < window.innerHeight)) {
        state.target = Math.max(start, Math.min(end, state.target + delta));
        startEase();
      } else if (cardsMode && track.scrollLeft < start) {
        track.scrollLeft = start;
        state.current = start;
        state.target = start;
      } else if (reducedMotion.matches && visible && delta !== 0 && !buttonLock.get(section)) {
        track.scrollLeft = Math.max(start, Math.min(end, track.scrollLeft + delta));
        state.current = track.scrollLeft;
        state.target = track.scrollLeft;
      }
      sync(section, track);
    });
  };
  const schedule = () => { if (!frame) frame = window.requestAnimationFrame(update); };
  sections.forEach((section) => {
    const track = section.querySelector("[data-scroll-track]");
    if (!track) return;
    const goTo = (value, smooth) => {
      const start = section.dataset.testimonialMode === "cards" ? peekOffset(track) : 0;
      const end = Math.max(start, track.scrollWidth - track.clientWidth);
      const target = Math.max(start, Math.min(end, value));
      const behavior = smooth && !reducedMotion.matches ? "smooth" : "instant";
      track.scrollTo({ left: target, behavior });
    };
    const placePeek = () => {
      if (section.dataset.testimonialMode !== "cards") return;
      const start = peekOffset(track);
      if (track.scrollLeft < start - 1) track.scrollLeft = start;
      lastPeekStart.set(track, start);
    };
    placePeek();
    const move = (direction) => {
      const cards = track.querySelectorAll(".testimonial-scroll-item");
      const step = cards.length > 1 ? cards[1].offsetLeft - cards[0].offsetLeft : track.clientWidth;
      const start = section.dataset.testimonialMode === "cards" ? peekOffset(track) : 0;
      const end = Math.max(start, track.scrollWidth - track.clientWidth);
      const target = Math.max(start, Math.min(end, track.scrollLeft + direction * step));
      const pageY = window.scrollY;
      buttonLock.set(section, true);
      goTo(target, true);
      const holdPage = () => {
        if (Math.abs(window.scrollY - pageY) > 1) window.scrollTo(0, pageY);
      };
      holdPage();
      window.requestAnimationFrame(holdPage);
      const release = () => {
        holdPage();
        lastScrollY = window.scrollY;
        const state = glideState(section, track);
        state.current = track.scrollLeft;
        state.target = track.scrollLeft;
        buttonLock.set(section, false);
        sync(section, track);
      };
      window.setTimeout(release, reducedMotion.matches ? 0 : 420);
    };
    const prevButton = section.querySelector("[data-testimonial-prev]");
    const nextButton = section.querySelector("[data-testimonial-next]");
    [prevButton, nextButton].forEach((button) => {
      button?.addEventListener("mousedown", (event) => event.preventDefault());
    });
    prevButton?.addEventListener("click", () => move(-1));
    nextButton?.addEventListener("click", () => move(1));
    track.addEventListener("scroll", () => sync(section, track), { passive: true });
    track.addEventListener("wheel", (event) => {
      if (!window.matchMedia("(hover: hover) and (pointer: fine)").matches) return;
      if (Math.abs(event.deltaX) > Math.abs(event.deltaY) || event.shiftKey) event.preventDefault();
    }, { passive: false });
    track.addEventListener("keydown", (event) => {
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        move(event.key === "ArrowLeft" ? -1 : 1);
      }
    });
  });
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", () => {
    sections.forEach((section) => {
      const track = section.querySelector("[data-scroll-track]");
      if (!track || section.dataset.testimonialMode !== "cards") return;
      const start = peekOffset(track);
      const previous = lastPeekStart.get(track) ?? 0;
      if (track.scrollLeft < start || Math.abs(track.scrollLeft - previous) <= 8) track.scrollLeft = start;
      lastPeekStart.set(track, start);
      lastScrollY = window.scrollY;
      const state = glide.get(section);
      if (state && Math.abs(track.scrollLeft - start) <= 8) {
        state.current = track.scrollLeft;
        state.target = track.scrollLeft;
      }
    });
    schedule();
  });
  reducedMotion.addEventListener("change", schedule);
  if ("ResizeObserver" in window) {
    const observer = new ResizeObserver(schedule);
    sections.forEach((section) => {
      const sticky = section.querySelector(".testimonial-scroll-sticky");
      if (sticky) observer.observe(sticky);
    });
  }
  schedule();
})();

// Load a YouTube player when its selected preview image is activated.
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-text-video-youtube]");
  if (!button) return;
  const id = button.dataset.textVideoYoutube;
  if (!/^[A-Za-z0-9_-]{6,20}$/.test(id)) return;
  const frame = document.createElement("iframe");
  frame.src = `https://www.youtube-nocookie.com/embed/${id}?autoplay=1&rel=0`;
  frame.title = button.dataset.videoTitle || "Section video";
  frame.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
  frame.allowFullscreen = true;
  button.replaceWith(frame);
  frame.focus();
});

// Fill each process column's line as the section enters the viewport.
(() => {
  const groups = [...document.querySelectorAll(".section-process .process-steps:not(.process-vertical)")];
  if (!groups.length || window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  let pending = false;
  const update = () => {
    pending = false;
    const viewport = window.innerHeight;
    groups.forEach((group) => {
      const top = group.getBoundingClientRect().top;
      const lines = [...group.querySelectorAll(".process-progress-line")];
      const progress = Math.max(0, Math.min(1, (viewport * .88 - top) / (viewport * .48)));
      lines.forEach((line, index) => {
        const offset = lines.length > 1 ? (index / (lines.length - 1)) * .25 : 0;
        const fill = Math.max(0, Math.min(1, (progress - offset) / .75));
        line.style.setProperty("--line-progress", fill);
      });
    });
  };
  const schedule = () => {
    if (!pending) { pending = true; window.requestAnimationFrame(update); }
  };
  window.addEventListener("scroll", schedule, { passive: true });
  window.addEventListener("resize", schedule);
  schedule();
})();

// Use a responsive preview for YouTube on tablets and phones.
(() => {
  const frames = [...document.querySelectorAll("iframe[data-video-src]")];
  const small = window.matchMedia("(max-width: 991.98px)");
  const sync = () => frames.forEach(frame => {
    if (small.matches) {
      frame.removeAttribute("src");
    } else if (!frame.hasAttribute("src")) {
      frame.setAttribute("src", frame.dataset.videoSrc);
    }
  });
  sync();
  small.addEventListener("change", sync);
})();
