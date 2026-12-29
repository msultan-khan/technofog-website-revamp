// Template / page section builder. The server validates and sanitises every save; this file only edits JSON.
(function () {
  "use strict";
  const root = document.querySelector("[data-builder]");
  if (!root) return;
  const DATA = JSON.parse(document.getElementById("builder-data").textContent);
  const REG = Object.fromEntries(DATA.registry.map((s) => [s.key, s]));
  const L = DATA.lookups;
  const csrf = document.querySelector("[name=csrfmiddlewaretoken]").value;
  let config = JSON.parse(JSON.stringify(DATA.config || { sections: [] }));
  config.sections = (config.sections || []).filter((s) => REG[s.type]);
  config.sections.forEach((sec) => {
    const spec = REG[sec.type];
    sec.settings = sec.settings || {};
    spec.settings.forEach((st) => {
      if (sec.settings[st.key] === undefined) sec.settings[st.key] = JSON.parse(JSON.stringify(st.default));
    });
  });
  let selected = config.sections.length ? 0 : -1;
  let dirty = false;

  const listEl = root.querySelector("[data-section-list]");
  const settingsEl = root.querySelector("[data-settings]");
  const titleEl = root.querySelector("[data-settings-title]");
  const dirtyBadge = document.querySelector("[data-dirty]");
  const unpubBadge = document.querySelector("[data-unpublished]");
  const warningsEl = document.querySelector("[data-warnings]");

  function el(tag, attrs = {}, ...children) {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") e.className = v;
      else if (k === "text") e.textContent = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (v === true) e.setAttribute(k, "");
      else if (v !== false && v !== null && v !== undefined) e.setAttribute(k, v);
    }
    children.flat().forEach((c) => c && e.append(c));
    return e;
  }
  function markDirty() { dirty = true; dirtyBadge.classList.remove("d-none"); }
  function uid() { return "s" + Math.random().toString(36).slice(2, 8); }
  function summary(sec) {
    const s = sec.settings || {};
    if (sec.type === "service_groups") return s.heading || `${(s.groups || []).length} groups`;
    return s.heading || s.content_type || s.lead_form || (sec.bindings && sec.bindings.title ? `Title as ${sec.bindings.title.element.toUpperCase()}` : "") || "";
  }

  function newSection(type) {
    const spec = REG[type];
    const sec = { id: uid(), type, enabled: true, settings: {}, bindings: {} };
    spec.settings.forEach((st) => (sec.settings[st.key] = JSON.parse(JSON.stringify(st.default))));
    spec.slots.forEach((sl) => (sec.bindings[sl.key] = { source: sl.default_source, element: sl.default_element, visible: sl.default_visible }));
    return sec;
  }

  // ------------------------------------------------------------ section list
  function renderList() {
    listEl.replaceChildren();
    if (!config.sections.length) listEl.append(el("p", { class: "text-muted small", text: "No sections yet. Use Add to start." }));
    config.sections.forEach((sec, i) => {
      const spec = REG[sec.type];
      const row = el("div", { class: `section-row${i === selected ? " selected" : ""}${sec.enabled ? "" : " disabled-section"}`, draggable: "true", "data-index": i, tabindex: "0", role: "button", "aria-label": `Edit ${spec.label}` },
        el("i", { class: "bi bi-grip-vertical drag", "aria-hidden": "true" }),
        el("i", { class: `bi bi-${spec.icon} text-primary` }),
        el("span", { class: "name" }, spec.label, el("small", { text: summary(sec) })),
        el("div", { class: "form-check form-switch m-0", title: sec.enabled ? "Visible" : "Hidden" },
          el("input", { class: "form-check-input", type: "checkbox", checked: sec.enabled, "aria-label": "Show section",
            onclick: (e) => e.stopPropagation(), onchange: (e) => { sec.enabled = e.target.checked; markDirty(); renderList(); } })),
        el("button", { class: "btn btn-sm btn-light", type: "button", title: "Move up", "aria-label": "Move up", onclick: (e) => { e.stopPropagation(); move(i, -1); } }, el("i", { class: "bi bi-arrow-up" })),
        el("button", { class: "btn btn-sm btn-light", type: "button", title: "Move down", "aria-label": "Move down", onclick: (e) => { e.stopPropagation(); move(i, 1); } }, el("i", { class: "bi bi-arrow-down" })),
        el("button", { class: "btn btn-sm btn-light text-danger", type: "button", title: "Remove", "aria-label": "Remove section", onclick: (e) => { e.stopPropagation(); remove(i); } }, el("i", { class: "bi bi-x-lg" })),
      );
      row.addEventListener("click", () => { selected = i; renderList(); renderSettings(); });
      row.addEventListener("keydown", (e) => { if (e.key === "Enter") row.click(); });
      row.addEventListener("dragstart", (e) => { e.dataTransfer.setData("text/plain", String(i)); row.classList.add("dragging"); });
      row.addEventListener("dragend", () => row.classList.remove("dragging"));
      row.addEventListener("dragover", (e) => { e.preventDefault(); row.classList.add("drop-target"); });
      row.addEventListener("dragleave", () => row.classList.remove("drop-target"));
      row.addEventListener("drop", (e) => {
        e.preventDefault();
        const from = parseInt(e.dataTransfer.getData("text/plain"), 10);
        const [moved] = config.sections.splice(from, 1);
        config.sections.splice(i, 0, moved);
        selected = i; markDirty(); renderList(); renderSettings();
      });
      listEl.append(row);
    });
  }
  function move(i, d) {
    const j = i + d;
    if (j < 0 || j >= config.sections.length) return;
    [config.sections[i], config.sections[j]] = [config.sections[j], config.sections[i]];
    selected = j; markDirty(); renderList(); renderSettings();
  }
  function remove(i) {
    if (!window.confirm(`Remove the ${REG[config.sections[i].type].label} section?`)) return;
    config.sections.splice(i, 1);
    selected = Math.min(selected, config.sections.length - 1);
    markDirty(); renderList(); renderSettings();
  }

  const addMenu = root.querySelector("[data-add-menu]");
  DATA.registry.forEach((spec) => {
    addMenu.append(el("li", {}, el("button", { class: "dropdown-item", type: "button", onclick: () => {
      const insertAt = selected >= 0 ? selected + 1 : config.sections.length;
      config.sections.splice(insertAt, 0, newSection(spec.key));
      selected = insertAt; markDirty(); renderList(); renderSettings();
    } }, el("i", { class: `bi bi-${spec.icon} me-2 text-primary` }), spec.label, el("div", { class: "small text-muted text-wrap", style: "max-width:280px", text: spec.description }))));
  });

  // ------------------------------------------------------------ settings panel
  function options(select, pairs, value, allowEmpty) {
    if (allowEmpty) select.append(el("option", { value: "", text: allowEmpty }));
    pairs.forEach(([v, l]) => select.append(el("option", { value: v, text: l, selected: String(v) === String(value ?? "") })));
    return select;
  }
  function field(label, input, help) {
    const id = "bf-" + Math.random().toString(36).slice(2, 8);
    input.id = input.id || id;
    return el("div", { class: "mb-3" }, el("label", { class: "form-label small fw-medium", for: input.id, text: label }), input, help ? el("div", { class: "form-text", text: help }) : null);
  }

  function control(st, sec) {
    const s = sec.settings;
    const set = (v) => { s[st.key] = v; markDirty(); renderListLabels(); };
    const t = st.type;
    if (t === "color") {
      const input = el("input", { type: "color", class: "form-control form-control-color form-control-sm", value: s[st.key] || "#0B0F14", "aria-label": st.label, oninput: e => { set(e.target.value); } });
      const swatches = el("div", { class: "d-flex flex-wrap gap-1 align-items-center" });
      (st.choices || []).forEach(([value, label]) => swatches.append(el("button", {
        type: "button", class: "btn btn-sm p-0 border rounded-circle", style: `width:22px;height:22px;background:${value}`,
        title: `${label} ${value}`, "aria-label": `${st.label} ${label}`,
        onclick: () => { input.value = value; set(value); }
      })));
      swatches.append(el("button", { type: "button", class: "btn btn-sm btn-light", onclick: () => { set(""); } }, "Default"));
      return field(st.label, el("div", { class: "d-flex flex-column gap-2" }, input, swatches), st.help || "Select a palette color or a custom color.");
    }
    if (t === "bool") {
      const id = "bb-" + Math.random().toString(36).slice(2, 8);
      return el("div", { class: "form-check form-switch mb-2" },
        el("input", { class: "form-check-input", type: "checkbox", id, checked: !!s[st.key], onchange: (e) => set(e.target.checked) }),
        el("label", { class: "form-check-label small", for: id, text: st.label }));
    }
    if (t === "text" || t === "url") return field(st.label, el("input", { class: "form-control form-control-sm", type: "text", value: s[st.key] ?? "", oninput: (e) => set(e.target.value) }), st.help || (t === "url" ? "Start with / for pages on this site." : ""));
    if (t === "textarea") return field(st.label, el("textarea", { class: "form-control form-control-sm", rows: 3, oninput: (e) => set(e.target.value) }, s[st.key] ?? ""), st.help);
    if (t === "richtext") return field(st.label, el("textarea", { class: "form-control form-control-sm font-monospace", rows: 6, oninput: (e) => set(e.target.value) }, s[st.key] ?? ""), "Basic HTML: <p>, <h2>, <h3>, <ul>, <li>, <a>, <strong>, <em>. Scripts and styles are removed on save.");
    if (t === "int") return field(st.label, el("input", { class: "form-control form-control-sm", type: "number", min: st.min, max: st.max || null, value: s[st.key] ?? st.default, oninput: (e) => set(parseInt(e.target.value || st.default, 10)) }), st.help);
    if (t === "element" || t === "choice") {
      const pairs = t === "element" ? [["h1", "H1"], ["h2", "H2"], ["h3", "H3"], ["h4", "H4"], ["h5", "H5"], ["h6", "H6"], ["p", "Paragraph"], ["hidden", "Hidden"]] : st.choices;
      return field(st.label, options(el("select", { class: "form-select form-select-sm", onchange: (e) => set(e.target.value) }), pairs, s[st.key]), st.help);
    }
    if (t === "multichoice") {
      const wrap = el("div", { class: "mb-3" }, el("div", { class: "form-label small fw-medium", text: st.label }));
      st.choices.forEach(([v, l]) => {
        const id = "bm-" + Math.random().toString(36).slice(2, 8);
        wrap.append(el("div", { class: "form-check form-check-inline" },
          el("input", { class: "form-check-input", type: "checkbox", id, checked: (s[st.key] || []).includes(v), onchange: (e) => {
            const cur = new Set(s[st.key] || []); e.target.checked ? cur.add(v) : cur.delete(v); set([...cur]);
          } }), el("label", { class: "form-check-label small", for: id, text: l })));
      });
      return wrap;
    }
    if (t === "content_type") return field(st.label, options(el("select", { class: "form-select form-select-sm", onchange: (e) => set(e.target.value) }), L.content_types, s[st.key]), st.help);
    if (t === "lead_form") return field(st.label, options(el("select", { class: "form-select form-select-sm", onchange: (e) => set(e.target.value) }), L.lead_forms, s[st.key], "Choose a form"), st.help);
    if (t === "lead_magnet") return field(st.label, options(el("select", { class: "form-select form-select-sm", onchange: (e) => set(e.target.value ? parseInt(e.target.value, 10) : null) }), L.lead_magnets, s[st.key], "Choose a lead magnet"), st.help);
    if (t === "category") return field(st.label, options(el("select", { class: "form-select form-select-sm", onchange: (e) => set(e.target.value ? parseInt(e.target.value, 10) : null) }), L.categories, s[st.key], "Any category"), st.help);
    if (t === "fields") {
      if (!L.fields.length) return el("p", { class: "small text-muted", text: `${st.label}: this template has no content type with custom fields.` });
      if (st.max === 1) return field(st.label, options(el("select", { class: "form-select form-select-sm", onchange: (e) => set(e.target.value ? [e.target.value] : []) }), L.fields, (s[st.key] || [])[0], "Choose a field"), st.help);
      const wrap = el("div", { class: "mb-3" }, el("div", { class: "form-label small fw-medium", text: st.label }));
      L.fields.forEach(([k, l]) => {
        const id = "bfl-" + Math.random().toString(36).slice(2, 8);
        wrap.append(el("div", { class: "form-check" }, el("input", { class: "form-check-input", type: "checkbox", id, checked: (s[st.key] || []).includes(k), onchange: (e) => {
          const cur = (s[st.key] || []).filter((x) => x !== k); if (e.target.checked) cur.push(k); set(cur);
        } }), el("label", { class: "form-check-label small", for: id, text: l })));
      });
      return wrap;
    }
    if (t === "media") {
      const kind = st.media_kind || "image";
      const icon = kind === "video" ? "bi-camera-video" : "bi-image";
      const assetIcon = (a) => a.kind === "video" ? "bi-file-earmark-play" : "bi-file-earmark-text";
      const preview = el("div", { class: "media-picker-preview" }, el("i", { class: `bi ${icon} fs-4 text-muted` }));
      const name = el("div", { class: "small mb-1", text: s[st.key] ? `Media #${s[st.key]}` : "None selected" });
      const own = sec.type === "content_media";
      return el("div", { class: "mb-3", role: own ? "group" : null, "aria-label": own ? st.label : null }, el("div", { class: "form-label small fw-medium", text: st.label }),
        el("div", { class: "d-flex gap-2 align-items-center" }, preview, el("div", {}, name,
          el("button", { class: "btn btn-sm btn-outline-primary me-1", type: "button", "aria-label": own ? `Choose ${st.label}` : null, onclick: () => window.MediaLibrary.open(kind, (a) => {
            set(a.id); name.textContent = a.title;
            preview.replaceChildren(a.thumb && a.kind !== "video" ? el("img", { src: a.thumb, alt: "" }) : el("i", { class: `bi ${assetIcon(a)} fs-4 text-muted` }));
          }) }, "Choose"),
          el("button", { class: "btn btn-sm btn-light", type: "button", "aria-label": own ? `Remove ${st.label}` : null, onclick: () => { set(null); name.textContent = "None selected"; preview.replaceChildren(el("i", { class: `bi ${icon} fs-4 text-muted` })); } }, "Remove"))),
        st.help ? el("div", { class: "form-text", text: st.help }) : null);
    }
    if (t === "items") return repeater(st, sec);
    if (t === "service_groups") return serviceGroups(st, sec);
    return null;
  }

  function repeater(st, sec) {
    const iconList = st.columns.some((c) => c[2] === "icon_picker");
    const wrap = el("div", { class: "mb-3", role: iconList ? "group" : null, "aria-label": iconList ? st.label : null }, el("div", { class: "form-label small fw-medium", text: st.label }));
    const rows = el("div");
    const focusRow = (i, selector) => {
      if (!iconList) return;
      const target = rows.children[i] && rows.children[i].querySelector(selector);
      if (target) target.focus();
    };
    const draw = () => {
      rows.replaceChildren();
      (sec.settings[st.key] || []).forEach((row, i) => {
        const box = el("div", { class: "repeater-row", role: iconList ? "group" : null, "aria-label": iconList ? `${st.label} item ${i + 1}` : null });
        st.columns.forEach(([key, label, type]) => {
          if (type === "icon_picker") {
            const id = "bi-" + Math.random().toString(36).slice(2, 8);
            const choices = [...st.choices];
            if (row[key] && !choices.some(([v]) => v === row[key])) choices.push([row[key], row[key]]);
            const preview = el("i", { class: `bi bi-${row[key] || "check2-circle"} fs-5 text-primary`, "aria-hidden": "true" });
            const select = options(el("select", { class: "form-select form-select-sm", id, onchange: (e) => {
              row[key] = e.target.value; preview.className = `bi bi-${row[key] || "check2-circle"} fs-5 text-primary`; markDirty();
            } }), choices, row[key] || "check2-circle");
            box.append(el("label", { class: "form-label small mb-0 mt-1 text-muted", for: id, text: label }),
              el("div", { class: "d-flex align-items-center gap-2" }, preview, select));
            return;
          }
          if (type === "media") {
            const name = el("span", { class: "small", text: row[key] ? `Media #${row[key]}` : "None selected" });
            box.append(el("label", { class: "form-label small mb-0 mt-1 text-muted", text: label }),
              el("div", { class: "d-flex align-items-center gap-2" }, name,
                el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => window.MediaLibrary.open("image", a => { row[key] = a.id; name.textContent = a.title; markDirty(); }) }, "Choose"),
                el("button", { class: "btn btn-sm btn-light", type: "button", onclick: () => { row[key] = ""; name.textContent = "None selected"; markDirty(); } }, "Clear")));
            return;
          }
          const input = type === "textarea"
            ? el("textarea", { class: "form-control form-control-sm", rows: 2, oninput: (e) => { row[key] = e.target.value; markDirty(); } }, row[key] || "")
            : el("input", { class: "form-control form-control-sm", value: row[key] || "", placeholder: type === "icon" ? "e.g. lightning-charge" : "", oninput: (e) => { row[key] = e.target.value; markDirty(); } });
          if (iconList) input.id = "br-" + Math.random().toString(36).slice(2, 8);
          box.append(el("label", { class: "form-label small mb-0 mt-1 text-muted", for: iconList ? input.id : null, text: label + (type === "icon" ? " (Bootstrap Icons name)" : "") }), input);
        });
        const moveRow = (d, selector) => {
          const a = sec.settings[st.key]; const j = i + d;
          if (j < 0 || j >= a.length) return;
          [a[j], a[i]] = [a[i], a[j]]; markDirty(); draw(); focusRow(j, selector);
        };
        box.append(el("div", { class: "d-flex gap-1 mt-2" },
          el("button", { class: "btn btn-sm btn-light", type: "button", "aria-label": "Move up", "data-move": iconList ? "up" : null, onclick: () => moveRow(-1, "[data-move=up]") }, el("i", { class: "bi bi-arrow-up", "aria-hidden": iconList ? "true" : null })),
          iconList ? el("button", { class: "btn btn-sm btn-light", type: "button", "aria-label": "Move down", "data-move": "down", onclick: () => moveRow(1, "[data-move=down]") }, el("i", { class: "bi bi-arrow-down", "aria-hidden": "true" })) : null,
          el("button", { class: "btn btn-sm btn-light text-danger ms-auto", type: "button", "aria-label": iconList ? `Remove item ${i + 1}` : null, onclick: () => {
            sec.settings[st.key].splice(i, 1); markDirty(); draw(); if (iconList) addBtn.focus();
          } }, "Remove")));
        rows.append(box);
      });
    };
    draw();
    const addBtn = el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => {
      const max = st.max || 50; sec.settings[st.key] = sec.settings[st.key] || [];
      if (sec.settings[st.key].length >= max) return;
      sec.settings[st.key].push(Object.fromEntries(st.columns.map(([k, , type]) => [k, type === "icon_picker" ? "check2-circle" : ""]))); markDirty(); draw();
      focusRow(sec.settings[st.key].length - 1, "input");
    } }, el("i", { class: "bi bi-plus-lg me-1", "aria-hidden": iconList ? "true" : null }), "Add item");
    wrap.append(rows, addBtn);
    if (iconList && st.help) wrap.append(el("div", { class: "form-text", text: st.help }));
    return wrap;
  }

  function serviceGroups(st, sec) {
    const s = sec.settings;
    s[st.key] = Array.isArray(s[st.key]) ? s[st.key] : [];
    const open = new WeakSet();
    const listId = "sg-icons-" + Math.random().toString(36).slice(2, 8);
    const body = el("div");
    const input = (obj, key, label, opts = {}) => {
      const id = "sg-" + Math.random().toString(36).slice(2, 8);
      const oninput = (e) => { obj[key] = e.target.value; markDirty(); if (opts.after) opts.after(e.target.value); };
      const ctl = opts.area
        ? el("textarea", { class: "form-control form-control-sm", id, rows: 2, oninput }, obj[key] || "")
        : el("input", { class: "form-control form-control-sm", id, value: obj[key] || "", placeholder: opts.placeholder || "", list: opts.list || null, oninput });
      return el("div", { class: "mb-2" }, el("label", { class: "form-label small mb-0 text-muted", for: id, text: label }), opts.wrap ? opts.wrap(ctl) : ctl);
    };
    const actions = (arr, i, noun) => {
      const move = (d) => { const j = i + d; if (j < 0 || j >= arr.length) return; [arr[i], arr[j]] = [arr[j], arr[i]]; markDirty(); draw(); };
      return el("div", { class: "d-flex gap-1 mt-2" },
        el("button", { class: "btn btn-sm btn-light", type: "button", "aria-label": `Move ${noun} up`, onclick: () => move(-1) }, el("i", { class: "bi bi-arrow-up", "aria-hidden": "true" })),
        el("button", { class: "btn btn-sm btn-light", type: "button", "aria-label": `Move ${noun} down`, onclick: () => move(1) }, el("i", { class: "bi bi-arrow-down", "aria-hidden": "true" })),
        el("button", { class: "btn btn-sm btn-light text-danger ms-auto", type: "button", onclick: () => {
          if (noun === "group" && !window.confirm("Remove this group and its cards?")) return;
          arr.splice(i, 1); markDirty(); draw();
        } }, `Remove ${noun}`));
    };
    const fold = (obj, fallback, children) => {
      const title = el("span", { text: obj.title || fallback });
      const box = el("details", { class: "repeater-row", open: open.has(obj), ontoggle: (e) => { e.target.open ? open.add(obj) : open.delete(obj); } },
        el("summary", { class: "small fw-medium" }, title), el("div", { class: "pt-2" }, children((v) => { title.textContent = v || fallback; }).flat()));
      return box;
    };
    const cardBox = (cards, card, i) => fold(card, `Card ${i + 1}`, (rename) => {
      const preview = el("i", { class: `bi bi-${card.icon || "layers"} fs-5 text-primary`, "aria-hidden": "true" });
      const imageName = el("span", { class: "small", text: card.image ? `Media #${card.image}` : "None selected" });
      return [
        input(card, "title", "Card title", { after: rename }),
        input(card, "text", "Card description", { area: true }),
        input(card, "icon", "Icon (Bootstrap Icons name)", { list: listId, placeholder: "layers",
          after: (v) => { preview.className = `bi bi-${v.trim().replace(/^bi-/, "") || "layers"} fs-5 text-primary`; },
          wrap: (ctl) => el("div", { class: "d-flex align-items-center gap-2" }, preview, ctl) }),
        el("div", { class: "mb-2" }, el("div", { class: "form-label small mb-1 text-muted", text: "Image (optional, replaces the icon)" }),
          el("div", { class: "d-flex flex-wrap align-items-center gap-2" }, imageName,
            el("button", { class: "btn btn-sm btn-outline-primary", type: "button", "aria-label": "Choose card image", onclick: () => window.MediaLibrary.open("image", (a) => { card.image = String(a.id); imageName.textContent = a.title; markDirty(); }) }, "Choose"),
            el("button", { class: "btn btn-sm btn-light", type: "button", "aria-label": "Clear card image", onclick: () => { card.image = ""; imageName.textContent = "None selected"; markDirty(); } }, "Clear"))),
        input(card, "url", "Card link (optional)", { placeholder: "/services/" }),
        actions(cards, i, "card"),
      ];
    });
    const groupBox = (group, i) => fold(group, `Group ${i + 1}`, (rename) => {
      group.cards = Array.isArray(group.cards) ? group.cards : [];
      return [
        input(group, "title", "Group heading", { after: rename }),
        input(group, "description", "Group description", { area: true }),
        input(group, "url", "Group link (optional)", { placeholder: "/services/" }),
        el("div", { class: "form-label small fw-medium mt-2 mb-1", text: `Cards (${group.cards.length})` }),
        group.cards.map((card, j) => cardBox(group.cards, card, j)),
        el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => {
          if (group.cards.length >= 24) return;
          const card = { icon: "layers", image: "", title: "", text: "", url: "" };
          group.cards.push(card); open.add(card); markDirty(); draw();
        } }, el("i", { class: "bi bi-plus-lg me-1", "aria-hidden": "true" }), "Add card"),
        actions(s[st.key], i, "group"),
      ];
    });
    const draw = () => body.replaceChildren(...s[st.key].map(groupBox));
    draw();
    const imported = L.service_groups || [];
    return el("div", { class: "mb-3" },
      el("div", { class: "form-label small fw-medium", text: st.label }),
      el("datalist", { id: listId }, st.choices.map(([v, l]) => el("option", { value: v, label: l }))),
      body,
      el("div", { class: "d-flex flex-wrap gap-2" },
        el("button", { class: "btn btn-sm btn-outline-primary", type: "button", onclick: () => {
          if (s[st.key].length >= (st.max || 20)) return;
          const group = { title: "", description: "", url: "", cards: [] };
          s[st.key].push(group); open.add(group); markDirty(); draw();
        } }, el("i", { class: "bi bi-plus-lg me-1", "aria-hidden": "true" }), "Add group"),
        imported.length ? el("button", { class: "btn btn-sm btn-light", type: "button", onclick: () => {
          if (s[st.key].length && !window.confirm("Replace these groups with the current services?")) return;
          s[st.key] = JSON.parse(JSON.stringify(imported)); markDirty(); draw();
        } }, "Load from services") : null),
      el("div", { class: "form-text", text: "Open a group or card to edit it. This content is saved with this widget only." }));
  }

  function bindingsPanel(spec, sec) {
    const box = el("div", {}, el("div", { class: "settings-group", text: "Field bindings" }),
      el("p", { class: "small text-muted", text: "Choose which field fills each slot, which HTML element renders it, and whether it shows." }));
    spec.slots.forEach((slot) => {
      const b = sec.bindings[slot.key] = sec.bindings[slot.key] || { source: slot.default_source, element: slot.default_element, visible: true };
      const id = "bv-" + Math.random().toString(36).slice(2, 8);
      box.append(el("div", { class: "binding-row" },
        el("div", { class: "d-flex justify-content-between align-items-center mb-2" }, el("strong", { class: "small", text: slot.label }),
          el("div", { class: "form-check form-switch m-0" }, el("input", { class: "form-check-input", type: "checkbox", id, checked: b.visible, onchange: (e) => { b.visible = e.target.checked; markDirty(); } }),
            el("label", { class: "form-check-label small", for: id, text: "Visible" }))),
        el("div", { class: "row g-2" },
          el("div", { class: "col-7" }, options(el("select", { class: "form-select form-select-sm", "aria-label": `${slot.label} source`, onchange: (e) => { b.source = e.target.value; markDirty(); } }), L.sources, b.source)),
          el("div", { class: "col-5" }, options(el("select", { class: "form-select form-select-sm", "aria-label": `${slot.label} element`, onchange: (e) => { b.element = e.target.value; markDirty(); renderListLabels(); } }),
            [["h1", "H1"], ["h2", "H2"], ["h3", "H3"], ["h4", "H4"], ["h5", "H5"], ["h6", "H6"], ["p", "Paragraph"], ["hidden", "Hidden"]], b.element)))));
    });
    return box;
  }

  function renderSettings() {
    settingsEl.replaceChildren();
    const sec = config.sections[selected];
    if (!sec) { titleEl.textContent = "Section settings"; settingsEl.append(el("p", { class: "text-muted small", text: "Select a section to configure it." })); return; }
    const spec = REG[sec.type];
    titleEl.textContent = spec.label;
    settingsEl.append(el("p", { class: "small text-muted", text: spec.description }));
    if (spec.slots.length) settingsEl.append(bindingsPanel(spec, sec));
    let group = null;
    const conditional = [];
    const syncConditional = () => conditional.forEach(([st, c]) => {
      c.hidden = !st.show_if.values.includes(String(sec.settings[st.show_if.key]));
    });
    spec.settings.forEach((st) => {
      if (st.group !== group) { group = st.group; settingsEl.append(el("div", { class: "settings-group", text: group })); }
      const c = control(st, sec);
      if (!c) return;
      settingsEl.append(c);
      if (st.show_if && st.show_if.key) conditional.push([st, c]);
      if (spec.settings.some((o) => o.show_if && o.show_if.key === st.key)) c.addEventListener("change", syncConditional);
    });
    syncConditional();
  }
  function renderListLabels() {
    listEl.querySelectorAll(".section-row").forEach((row) => {
      const sec = config.sections[parseInt(row.dataset.index, 10)];
      if (sec) row.querySelector(".name small").textContent = summary(sec);
    });
  }

  // ------------------------------------------------------------ save / publish / preview
  async function save(action) {
    if (action === "publish" && !window.confirm("Publish these sections? Every page that uses this layout will update immediately.")) return;
    const btn = document.querySelector(`[data-action=${action}]`);
    btn.disabled = true;
    try {
      const res = await fetch(DATA.urls.save, { method: "POST", credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrf }, body: JSON.stringify({ action, config }) });
      const json = await res.json();
      if (!json.ok) { toast(json.error || "Could not save.", "danger"); return; }
      config = json.config;
      dirty = false; dirtyBadge.classList.add("d-none");
      unpubBadge.classList.toggle("d-none", !json.unpublished);
      document.querySelector("[data-version]").textContent = "v" + json.version;
      warningsEl.replaceChildren(...json.warnings.map((w) => el("div", { text: w })));
      warningsEl.classList.toggle("d-none", !json.warnings.length);
      toast(action === "publish" ? "Published. The live site now uses this layout." : "Draft saved.", "success");
      renderList(); renderSettings(); preview();
    } catch (e) { toast("Network error. Your changes are still here; try again.", "danger"); }
    finally { btn.disabled = false; }
  }
  function preview() {
    const form = document.querySelector("[data-preview-form]");
    form.elements.config.value = JSON.stringify(config);
    form.elements.sample.value = document.querySelector("[data-sample]").value;
    form.submit();
  }
  function toast(message, variant) {
    let c = document.querySelector(".toast-container");
    if (!c) { c = el("div", { class: "toast-container position-fixed top-0 end-0 p-3" }); document.body.append(c); }
    const t = el("div", { class: `toast align-items-center border-0 text-bg-${variant}`, role: "status" }, el("div", { class: "d-flex" }, el("div", { class: "toast-body", text: message })));
    c.append(t); bootstrap.Toast.getOrCreateInstance(t, { delay: 4000 }).show();
  }

  document.querySelector("[data-action=draft]").addEventListener("click", () => save("draft"));
  document.querySelector("[data-action=publish]").addEventListener("click", () => save("publish"));
  document.querySelector("[data-action=preview]").addEventListener("click", preview);
  document.querySelector("[data-sample]").addEventListener("change", preview);
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });

  renderList(); renderSettings(); preview();
})();
