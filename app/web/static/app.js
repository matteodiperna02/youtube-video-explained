// Progressive enhancement: every page also works without this file.
(() => {
  "use strict";

  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  const root = document.documentElement;
  const lang = root.lang || "en";
  // Texts in the page's language, sent by the server (templating.py JS_TEXTS).
  let texts = {};
  try {
    texts = JSON.parse(document.getElementById("i18n")?.textContent || "{}");
  } catch {
    texts = {};
  }
  const _ = (text) => texts[text] || text;

  // Preferences forms (theme, sidebar) are sent in the background: the page changes at once.
  const savePreference = (form) =>
    fetch(form.action, {
      method: "POST",
      body: new FormData(form),
      headers: { "X-Requested-With": "fetch" },
      credentials: "same-origin",
    }).catch(() => {});

  // HTMX requests carry the CSRF token in a header, like the API expects.
  document.body.addEventListener("htmx:configRequest", (event) => {
    if (csrf) event.detail.headers["X-CSRF-Token"] = csrf;
  });

  // Forms: optional confirmation, then a busy button that cannot be clicked twice.
  document.addEventListener("submit", (event) => {
    const form = event.target;
    if (form.dataset.confirm && !window.confirm(form.dataset.confirm)) {
      event.preventDefault();
      return;
    }
    if (form.hasAttribute("data-busy")) {
      const button = event.submitter || form.querySelector('button[type="submit"]');
      if (button) {
        button.setAttribute("aria-busy", "true");
        // After the submit has started, so the browser still sends the form.
        setTimeout(() => (button.disabled = true), 0);
      }
    }
  });

  // Dates are rendered in UTC by the server; show them in the visitor's time zone.
  const localizeTimes = (root) => {
    root.querySelectorAll("time[datetime]").forEach((el) => {
      const date = new Date(el.dateTime);
      if (!Number.isNaN(date.getTime())) {
        el.textContent = date.toLocaleString(lang, { dateStyle: "medium", timeStyle: "short" });
      }
    });
  };
  // Job page: time since the analysis was requested, so a long wait does not look stuck.
  let elapsedTimer;
  const startElapsed = (root) => {
    const el = root.querySelector("[data-elapsed]");
    clearInterval(elapsedTimer);
    if (!el) return;
    const start = new Date(el.dataset.elapsed).getTime();
    if (Number.isNaN(start)) return;
    const out = el.querySelector("span");
    const tick = () => {
      const s = Math.max(0, Math.round((Date.now() - start) / 1000));
      out.textContent = `${Math.floor(s / 60)}:${String(s % 60).padStart(2, "0")} ${_("elapsed")}`;
    };
    tick();
    el.hidden = false;
    elapsedTimer = setInterval(tick, 1000);
  };

  localizeTimes(document);
  startElapsed(document);
  document.body.addEventListener("htmx:afterSwap", (event) => {
    localizeTimes(event.detail.target);
    startElapsed(document);
  });

  // Password fields: a button to show what was typed (hidden without JavaScript).
  document.querySelectorAll("input[type=password][data-reveal]").forEach((input) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "reveal";
    const icons = {
      show: '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M2 12s3-7 10-7 10 7 10 7-3 7-10 7-10-7-10-7Z"/><circle cx="12" cy="12" r="3"/></svg>',
      hide: '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M9.88 9.88a3 3 0 1 0 4.24 4.24"/><path d="M10.73 5.08A10.43 10.43 0 0 1 12 5c7 0 10 7 10 7a13.16 13.16 0 0 1-1.67 2.68"/><path d="M6.61 6.61A13.53 13.53 0 0 0 2 12s3 7 10 7a9.74 9.74 0 0 0 5.39-1.61"/><path d="M2 2l20 20"/></svg>',
    };
    const update = () => {
      const shown = input.type === "text";
      button.innerHTML = shown ? icons.hide : icons.show;
      button.setAttribute("aria-label", _("Show password"));
      button.setAttribute("aria-pressed", String(shown));
    };
    button.addEventListener("click", () => {
      input.type = input.type === "password" ? "text" : "password";
      update();
    });
    // Never send or keep the password visible: back to dots before the form is submitted.
    input.form?.addEventListener("submit", () => (input.type = "password"));
    update();
    input.after(button);
  });

  // Home: recognize the pasted link and show the video's thumbnail before analyzing.
  const urlInput = document.querySelector("[data-url-preview]");
  const preview = urlInput && document.querySelector(urlInput.dataset.urlPreview);
  if (urlInput && preview) {
    const videoId = (text) => {
      const m = text
        .trim()
        .match(/(?:youtube\.com\/(?:watch\?(?:.*&)?v=|shorts\/|live\/|embed\/)|youtu\.be\/)([\w-]{11})/i);
      return m ? m[1] : null;
    };
    let shownId = null;
    const show = () => {
      const id = videoId(urlInput.value);
      if (id === shownId) return;
      shownId = id;
      if (!id) {
        preview.hidden = true;
        preview.replaceChildren();
        return;
      }
      const img = document.createElement("img");
      img.src = `https://i.ytimg.com/vi/${id}/mqdefault.jpg`;
      img.alt = "";
      img.width = 96;
      img.height = 54;
      const text = document.createElement("span");
      text.textContent = _("YouTube video recognized. Choose the language and press Analyze.");
      preview.replaceChildren(img, text);
      preview.hidden = false;
    };
    urlInput.addEventListener("input", show);
    show();
  }

  // Report: the player is a thumbnail until the user asks for the video, so YouTube
  // is contacted only then. Timestamps start the player at that point.
  const player = document.getElementById("player");
  if (player) {
    const play = (start) => {
      const iframe = document.createElement("iframe");
      const params = new URLSearchParams({ autoplay: "1" });
      if (start) params.set("start", String(start));
      iframe.src = `https://www.youtube-nocookie.com/embed/${player.dataset.video}?${params}`;
      iframe.title = player.dataset.title || "YouTube video";
      iframe.allow = "autoplay; encrypted-media; picture-in-picture; fullscreen";
      iframe.allowFullscreen = true;
      player.replaceChildren(iframe);
      // On wide screens the player stays beside the text: scroll only if it is out of sight.
      const box = player.getBoundingClientRect();
      if (box.top < 0 || box.bottom > window.innerHeight) {
        player.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "center" });
      }
      iframe.focus({ preventScroll: true });
    };
    player.querySelector("[data-play]")?.addEventListener("click", (event) => {
      event.preventDefault();
      play(0);
    });
    document.querySelectorAll("a[data-start]").forEach((link) => {
      link.addEventListener("click", (event) => {
        event.preventDefault();
        play(Number(link.dataset.start));
      });
    });
  }

  // Report: the contents list marks the part of the report being read.
  const tocLinks = [...document.querySelectorAll(".toc a[href^='#']")];
  if (tocLinks.length && "IntersectionObserver" in window) {
    const byId = new Map(tocLinks.map((a) => [a.hash.slice(1), a]));
    const targets = [...byId.keys()].map((id) => document.getElementById(id)).filter(Boolean);
    const visible = new Set();
    const mark = () => {
      const first = targets.find((el) => visible.has(el));
      if (!first) return;
      tocLinks.forEach((a) => a.removeAttribute("aria-current"));
      byId.get(first.id).setAttribute("aria-current", "true");
    };
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((e) => (e.isIntersecting ? visible.add(e.target) : visible.delete(e.target)));
        mark();
      },
      { rootMargin: "0px 0px -60% 0px" },
    );
    targets.forEach((el) => observer.observe(el));
  }

  // Download menu: close it once a format is chosen.
  document.querySelectorAll("details.dropdown a").forEach((link) => {
    link.addEventListener("click", () => link.closest("details")?.removeAttribute("open"));
  });

  // Copy the summary as Markdown. The button is hidden without JavaScript.
  document.querySelectorAll("[data-copy]").forEach((button) => {
    const source = document.querySelector(button.dataset.copy);
    const status = document.querySelector("[data-copy-status]");
    if (!source || !navigator.clipboard) return;
    button.hidden = false;
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(source.value);
        if (status) {
          status.textContent = _("Copied to the clipboard.");
          clearTimeout(button._clear);
          button._clear = setTimeout(() => (status.textContent = ""), 4000);
        }
      } catch {
        if (status) status.textContent = _("Copy not allowed by the browser: use Download.");
      }
    });
  });

  // --- Theme: light / dark ---------------------------------------------------------------
  const systemDark = window.matchMedia("(prefers-color-scheme: dark)");
  const isDark = () => (root.dataset.theme ? root.dataset.theme === "dark" : systemDark.matches);
  const syncThemeControls = () => {
    const dark = isDark();
    document.querySelectorAll("form[data-theme-form]").forEach((form) => {
      form.querySelector('[name="theme"]').value = dark ? "light" : "dark";
      form.querySelector('[role="switch"]')?.setAttribute("aria-checked", String(dark));
      form.querySelector(".theme-button")?.setAttribute("aria-pressed", String(dark));
    });
  };
  document.querySelectorAll("form[data-theme-form]").forEach((form) => {
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      root.dataset.theme = form.querySelector('[name="theme"]').value;
      savePreference(form);
      syncThemeControls();
    });
  });
  syncThemeControls(); // with no saved choice the system decides: show its real state

  // --- Sidebar: collapse to a rail of icons (desktop), drawer (phone) -----------------------
  const body = document.body;
  document.querySelectorAll("form[data-sidebar-toggle]").forEach((form) => {
    const button = form.querySelector("button");
    form.addEventListener("submit", (event) => {
      event.preventDefault();
      const collapsed = body.classList.toggle("sidebar-collapsed");
      savePreference(form); // sends the state just chosen (the field holds it)
      form.querySelector('[name="sidebar"]').value = collapsed ? "expanded" : "collapsed";
      const label = collapsed ? _("Expand the sidebar") : _("Collapse the sidebar");
      button.setAttribute("aria-expanded", String(!collapsed));
      button.setAttribute("aria-label", label);
      button.title = label;
    });
  });
  const drawerButton = document.querySelector("[data-sidebar-open]");
  const sidebar = document.getElementById("sidebar");
  if (drawerButton && sidebar) {
    const setDrawer = (open) => {
      body.classList.toggle("drawer-open", open);
      drawerButton.setAttribute("aria-expanded", String(open));
      if (open) sidebar.querySelector("a")?.focus();
    };
    drawerButton.addEventListener("click", () => setDrawer(!body.classList.contains("drawer-open")));
    document.querySelector("[data-sidebar-close]")?.addEventListener("click", () => setDrawer(false));
    document.addEventListener("keydown", (event) => {
      if (event.key === "Escape" && body.classList.contains("drawer-open")) {
        setDrawer(false);
        drawerButton.focus();
      }
    });
  }

  // --- Menus (account, download): close on a click outside or on Escape ------------------
  const menus = [...document.querySelectorAll("details[data-menu], details.dropdown")];
  document.addEventListener("click", (event) => {
    menus.forEach((menu) => {
      if (menu.open && !menu.contains(event.target)) menu.open = false;
    });
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Escape") return;
    menus.forEach((menu) => {
      if (menu.open) {
        menu.open = false;
        menu.querySelector("summary")?.focus();
      }
    });
  });

  // --- Settings: upload the picture as soon as it is chosen; save preferences on change ----
  document.querySelectorAll("form[data-avatar-form]").forEach((form) => {
    form.querySelector("[data-avatar-submit]")?.setAttribute("hidden", "");
    form.querySelector('input[type="file"]')?.addEventListener("change", (event) => {
      if (event.target.files?.length) form.requestSubmit();
    });
  });
  document.querySelectorAll("form[data-autosave]").forEach((form) => {
    form.querySelector("[data-autosave-hide]")?.setAttribute("hidden", "");
    form.addEventListener("change", () => form.requestSubmit());
  });
})();
