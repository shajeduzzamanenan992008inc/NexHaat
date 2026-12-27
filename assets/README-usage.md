# NexHaat asset pack: copy-paste guide

Copy this folder into your repository as `assets/`. Use another name if you like, then change the paths below.

Every SVG is self-contained and animated with SMIL, so it plays inside an `<img>` tag on GitHub: no JavaScript,
no web fonts, no network requests. Decorative layers stop when the viewer prefers reduced motion.

## 1. Top of the README

```html
<p align="center">
  <img src="assets/banner.svg" alt="NexHaat: modular marketplace platform" width="100%">
</p>

<p align="center">
  <img src="assets/typing.svg" alt="Modular marketplace, built to evolve." width="720">
</p>

<p align="center">
  <img src="assets/badges.svg" alt="Python, Flask, modular, multi-surface clients, measure first" width="100%">
</p>

<img src="assets/divider.svg" alt="" width="100%">
```

The banner title is drawn with neon-tube strokes: the letters draw in one by one, shimmer, and glitch now and then.

## 2. Sections

Every section has a header. Pair it with a visual where one exists:

| Section | Header | Visual |
| --- | --- | --- |
| Features | `assets/headers/features.svg` | `assets/features.svg` |
| How it works | `assets/headers/how-it-works.svg` | `assets/architecture.svg`, `assets/radar.svg`, `assets/surfaces.svg` |
| Usage | `assets/headers/usage.svg` | |
| Installation | `assets/headers/installation.svg` | |
| Security | `assets/headers/security.svg` | |
| Roadmap | `assets/headers/roadmap.svg` | `assets/extras/roadmap.svg` |
| Contributing | `assets/headers/contributing.svg` | |
| License | `assets/headers/license.svg` | |

```html
<img src="assets/headers/features.svg" alt="Features" width="100%">

<p align="center">
  <img src="assets/features.svg" alt="NexHaat features" width="100%">
</p>
```

Dividers: `assets/divider.svg` (market-stall awning) and `assets/divider-pulse.svg` (heartbeat).
Footer: `assets/footer.svg`.

## 3. Logo

```html
<picture>
  <source media="(prefers-color-scheme: light)" srcset="assets/extras/logo-wordmark-light.svg">
  <img src="assets/logo-wordmark.svg" alt="NexHaat" width="420">
</picture>
```

`assets/logo.svg` is the emblem alone (avatar, organisation icon).

## 4. Website (Flask templates)

Copy `favicon.svg`, `favicon.ico`, `apple-touch-icon.png`, `icon-192.png`, `icon-512.png`, `site.webmanifest` and
`social-preview.png` into your `static/` folder, then:

```html
<link rel="icon" href="{{ url_for('static', filename='favicon.svg') }}" type="image/svg+xml">
<link rel="icon" href="{{ url_for('static', filename='favicon.ico') }}" sizes="48x48">
<link rel="apple-touch-icon" href="{{ url_for('static', filename='apple-touch-icon.png') }}">
<link rel="manifest" href="{{ url_for('static', filename='site.webmanifest') }}">
<meta name="theme-color" content="#060818">
<meta property="og:image" content="https://YOUR-DOMAIN/static/social-preview.png">
```

## 5. GitHub social preview

Repository Settings, then Social preview, then upload `social-preview.png` (1280x640).

## 6. Full README skeleton

````markdown
<p align="center"><img src="assets/banner.svg" alt="NexHaat" width="100%"></p>
<p align="center"><img src="assets/typing.svg" alt="Modular marketplace, built to evolve." width="720"></p>
<p align="center"><img src="assets/badges.svg" alt="Python, Flask, modular, multi-surface clients, measure first" width="100%"></p>

<img src="assets/divider.svg" alt="" width="100%">

NexHaat is a modular marketplace application with several client surfaces. It is not currently a set of independently scaled microservices, and it should not be described as a production-proven Amazon-scale platform. Its architecture and roadmap intentionally favor preserving the existing modular Flask foundation until measured operational requirements justify a separate migration.

<img src="assets/headers/features.svg" alt="Features" width="100%">

<p align="center"><img src="assets/features.svg" alt="NexHaat features" width="100%"></p>

<img src="assets/divider-pulse.svg" alt="" width="100%">

<img src="assets/headers/how-it-works.svg" alt="How it works" width="100%">

<p align="center"><img src="assets/architecture.svg" alt="Client surfaces talk to a modular Flask core, which uses data and services" width="100%"></p>
<p align="center"><img src="assets/radar.svg" alt="One core, several surfaces" width="100%"></p>
<p align="center"><img src="assets/surfaces.svg" alt="Several client surfaces, one marketplace application" width="100%"></p>

> The dashed "future service" is an option, not a plan of record. It only happens when measured operational requirements justify it.

<img src="assets/headers/installation.svg" alt="Installation" width="100%">

<!-- TODO: install steps -->

<img src="assets/headers/usage.svg" alt="Usage" width="100%">

<!-- TODO: how to run and use it -->

<img src="assets/headers/security.svg" alt="Security" width="100%">

<!-- TODO: security notes -->

<img src="assets/headers/roadmap.svg" alt="Roadmap" width="100%">

<p align="center"><img src="assets/extras/roadmap.svg" alt="Roadmap: foundation, measure, evolve" width="100%"></p>

<img src="assets/headers/contributing.svg" alt="Contributing" width="100%">

<!-- TODO: contribution guidelines -->

<img src="assets/headers/license.svg" alt="License" width="100%">

<!-- TODO: license -->

<p align="center"><img src="assets/footer.svg" alt="NexHaat: a modular marketplace, built on Flask." width="100%"></p>
````

## 7. Extras

- `extras/roadmap.svg`: animated Today, Next, Later roadmap
- `extras/logo-wordmark-light.svg`, `extras/logo-wordmark.png`: lockup for light backgrounds, PNG lockup
- `extras/favicon-maskable.svg`: full-bleed app icon source
- `extras/divider-wave.svg`, `divider-circuit.svg`, `divider-hex.svg`: more dividers
- `extras/headers/about.svg`, `architecture.svg`, `tech-stack.svg`: three more section headers
- `extras/icons/`: six animated feature icons
- `extras/loader.svg`, `extras/bullet-pulse.svg`, `extras/hex-grid-bg.svg`

Open `preview.html` in a browser to see every animation.

## 8. Change the text

Edit the CONFIG block at the top of `generator/generate_assets.py` (name, tagline, typing lines, badges, card text,
module names, roadmap) and run:

```bash
python3 generator/generate_assets.py
```

Copy in the cards, radar, architecture and roadmap only states what the project description says. The module names
(`MODULES`) are placeholders: put your real ones there.
