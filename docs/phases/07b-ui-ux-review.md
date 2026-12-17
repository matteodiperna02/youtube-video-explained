# Phase 7b: UI/UX review

**Status: implemented and tested** (234 green tests, `ruff` clean). The pages were checked visually as WebKit snapshots in the light and dark themes. Left to the author: a check in a real browser with JavaScript, at phone width and with the keyboard only (section 5).

## 1. Goal

Phase 7 gave the app working, accessible pages built on plain Pico.css. This review gives them a consistent visual identity and fixes the weak points of the experience. The stack stays the same: Jinja2, Pico.css and HTMX, with no CDN and pages that still work without JavaScript.

The review used the [ui-ux-pro-max](https://github.com/nextlevelbuilder/ui-ux-pro-max-skill) skill, installed locally in `.claude/skills/` (ignored by git). It generated the design system and was queried on specific problems: errors next to their field, progress indicators, confirmation of destructive actions, password visibility, target size and visible focus.

## 2. Design system

| Choice | Value | Why |
| --- | --- | --- |
| Style | Minimalism / Swiss: white space, thin borders, a grid, one accent colour | The skill's pick for productivity tools; it reads well and is cheap to render |
| Accent | Teal: `#0f766e` in the light theme (5.5:1 on white), `#2dd4bf` in the dark theme with dark text on buttons | The skill suggested `#0D9488`. I made it darker because white text on it reached only 3.7:1 |
| Red | The logo only | Red stays free for errors and removals, so it is not mixed up with primary actions |
| Typeface | The system font (`system-ui`) | The skill proposed Inter from Google Fonts. The project loads nothing from CDNs and contacts third parties as little as possible |
| Icons | Inline SVG drawn after Lucide (ISC license) in [_icons.html](../../app/web/templates/_icons.html) | Replaces the `▶` glyph and the emoji-like icons. They are decorative (`aria-hidden`) and a text label always names the action |
| Motion | 150 ms transitions, the progress dot pulses; everything is off with `prefers-reduced-motion` | The skill's GSAP snippet was not used: it would add a library only for decoration |
| Tokens | Pico variables plus `--yve-*` ones (surface, border, success/warning/danger), defined for both themes in [app.css](../../app/web/static/app.css) | Components never use raw colours, so contrast holds in both themes |

## 3. What changed, page by page

- **Every page:**
  - header with an SVG logo; Analyze and History links with icons; the current page marked as a pill;
  - on phones the links shrink to icons, and their names stay readable by screen readers;
  - footer at the bottom of the screen;
  - one visible focus ring for links and custom controls; small buttons at least 40 px high (44 px on touch screens).
- **Landing:** two columns: the promise with the calls to action, then a static preview of a report (the "product demo" pattern suggested by the skill). Below are three steps with icons and a final call to action. The daily limit shown comes from the settings.
- **Home:**
  - the link field and the Analyze button sit on one line, and on phones the button goes full width;
  - the language is chosen with two large pills;
  - when a YouTube link is recognised, the video's thumbnail appears before the analysis starts;
  - analyses left today are shown as a meter next to the text;
  - errors appear under the field, with an icon;
  - empty states have an icon.
- **Video lists (home, history):** each video is a row with a border, the duration over the thumbnail (as on YouTube), the title cut at two lines and an arrow.
- **History:** "Analyze a video" button next to the heading; empty states with icons; confirmation after a removal.
- **Job:**
  - three-step indicator (in the queue → reading and summarizing → report ready) with `aria-current="step"`. It shows only the real states of the job: no invented percentages;
  - a timer shows the time since the request, so a long wait does not look stuck. It is hidden from screen readers so they do not announce it every second;
  - an error shows an icon and a "Try again" button.
- **Report:**
  - on screens of 1024 px or more the player and a contents list stay on the right while the text scrolls. A timestamp starts the video without scrolling the page; on phones the page scrolls only if the player is out of sight;
  - the contents list marks the part being read;
  - the summary is highlighted, key points have checkmarks and timestamps look like "pills" with a play symbol;
  - the actions are at the top: copy, a Download menu (.md, JSON) and the other language. "Remove from history" is set apart at the bottom, in red, with its explanation;
  - the description, which matters less, has moved to the end.
- **Login / sign-up:**
  - a button to show the password. JavaScript adds it, and the password is hidden again before the form is sent;
  - in sign-up the error appears under the field it refers to (skill: *Error Placement*);
  - in login the message stays a single one for both fields, so it does not reveal who has an account.
- **Exported HTML report (CLI):** the same palette, with light and dark themes and the same timestamp pills.

## 4. Decisions

1. **I kept Pico and rewrote nothing.** The overrides use Pico's own variables, so Pico's components (fields, dropdown, `aria-busy`, `aria-invalid`) keep working in both themes.
2. **The facts the tests depend on stay the same:** the `report` article with `lang`, the plain `<h1>`, the HTMX polling, the meta refresh without JS, labels on every field and the CSRF fields. The Phase 7 tests pass without changes.
3. **No `role="group"` on the report toolbar.** Pico turns it into a group of buttons stretched to the full width.
4. **The contents list is hidden on screens narrower than 1024 px.** On a phone it would push the text down; the sections follow right after the player.
5. **Thumbnail preview on the home page:** it uses `i.ytimg.com`, the same server the lists already use for thumbnails. Nothing is sent to YouTube's player or API.

## 5. Checks

- `pytest`: 234 green tests. That includes the new `test_ui_review_details`: the daily limit on the landing, the sign-up error under its field and the report's contents list and anchors.
- `ruff check` and `ruff format`: clean. `node --check app/web/static/app.js`: OK.
- Pages rendered from the test client (fake data) and captured with `qlmanage`: landing, home, history, job, sign-up with an error and report, in the dark theme and partly in the light one. These snapshots helped me fix three problems:
  - the brand name took the colour of links;
  - the Analyze button wrapped onto its own line;
  - the report toolbar was stretched.

  The snapshots do not run JavaScript.

**Left to the author:**

- check in a browser with JavaScript:
  - thumbnail preview while pasting;
  - show/hide password;
  - timer on the job page;
  - contents list marking the part being read;
  - Download menu;
  - player beside the text on a wide screen;
- phone width (375 px) and keyboard only;
- `ASSET_VERSION` is now `8`.
