// Progressive enhancement: every page also works without this file.
(() => {
  "use strict";

  const csrf = document.querySelector('meta[name="csrf-token"]')?.content;
  const reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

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
        el.textContent = date.toLocaleString(undefined, { dateStyle: "medium", timeStyle: "short" });
      }
    });
  };
  localizeTimes(document);
  document.body.addEventListener("htmx:afterSwap", (event) => localizeTimes(event.detail.target));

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
      player.scrollIntoView({ behavior: reducedMotion ? "auto" : "smooth", block: "center" });
      iframe.focus();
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

  // Copy the summary as Markdown. The button is hidden without JavaScript.
  document.querySelectorAll("[data-copy]").forEach((button) => {
    const source = document.querySelector(button.dataset.copy);
    const status = document.querySelector("[data-copy-status]");
    if (!source || !navigator.clipboard) return;
    button.hidden = false;
    button.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(source.value);
        if (status) status.textContent = "Copied to the clipboard.";
      } catch {
        if (status) status.textContent = "Copy not allowed by the browser: use Download .md.";
      }
    });
  });
})();
