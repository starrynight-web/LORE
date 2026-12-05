# Design system

Universal visual and interaction language for product surfaces that combine a **dense, grouped sidebar** with a **soft bento dashboard**. Use this document as the source of truth when implementing UI on any branch or product line. Do not bind tokens or patterns to a single product name, route map, or repo path.

Reference composition (optional): `docs/design-demos/lore-solo-enterprise-hybrid.html`.

---

## Principles

1. **One shell, two roles.** The left rail is navigation and workspace context. The main pane is the working surface (dashboard, lists, detail, chat). Do not duplicate primary nav in the main pane on desktop.
2. **Soft structure, not chrome soup.** Prefer open gradient atmosphere + white/dark cards over nested panels, heavy borders, or dashboard “widget walls.”
3. **Two accents only.** Lavender for selection / brand emphasis. Sage for success, live, and positive telemetry. Neutrals carry the rest.
4. **Color is never the only signal.** Active nav also uses fill + weight. Status also uses label or icon shape. Icon wells are decoration.
5. **Light and dark from one token set.** Components reference roles (`--text-primary`, `--bg-card`), never raw hex in JSX/CSS modules except for the token definitions themselves.

---

## Typography

| Role | Guidance |
| --- | --- |
| UI / body | Geometric humanist sans (e.g. Plus Jakarta Sans, or Inter as fallback) |
| Code / commands | Monospace (e.g. IBM Plex Mono, JetBrains Mono) |
| Page title | ~30px, weight 700, tracking −0.03em |
| Card title | ~15px, weight 600, tracking −0.01em |
| Card / helper | ~12.5px, secondary color |
| Section label (sidebar) | 10px, weight 700, uppercase, letter-spacing 0.08em |
| Nav primary | ~12.5px, semibold |
| Nav secondary | ~12px, medium |

Line height ~1.45. Antialias UI text.

---

## Color tokens

### Brand accents

| Token | Light | Dark | Use |
| --- | --- | --- | --- |
| `--lavender` | `#a59bf3` | `#b4aaf7` | Soft fills, charts, icon wells |
| `--lavender-deep` | `#7c6fd6` | `#8b7fe0` | Gradients, badges |
| `--lavender-active` | `#5f52c4` | `#5f52c4` | **Active nav fill** (white text; meets contrast) |
| `--sage` | `#8fbc8f` | `#8fbc8f` | Bars, checks, positive marks |
| `--sage-deep` | `#5f8f6a` | `#a8d5a2` | Chart stroke, status dots, emphasis on sage |
| `--sage-soft` | `rgba(143,188,143,0.28)` | `rgba(143,188,143,0.22)` | Live badges, status glow |

Do not use saturated lime (`#c8eb5e`) as the success accent in this system—prefer sage.

### Surfaces & text

| Token | Light | Dark |
| --- | --- | --- |
| `--bg-canvas` | Lavender + sage radial washes over `#ececf2 → #e6e8ef` | Soft purple/sage radials over `#121319 → #181a22` |
| `--bg-card` | `#ffffff` | `#1d1f28` |
| `--bg-muted` | `#f2f2f6` | `#252834` |
| `--border` | `rgba(20,22,30,0.08)` | `rgba(255,255,255,0.08)` |
| `--shadow-card` | Soft cool shadow | Deep black soft shadow |
| `--text-primary` | `#18191d` | `#f3f4f8` |
| `--text-secondary` | `#686b75` | `#a1a5b4` |
| `--text-muted` | `#9295a0` | `#727788` |
| `--accent` (CTA) | `#1c1d21` | `#f3f4f8` |
| `--accent-fg` | `#ffffff` | `#14151a` |

### Canvas recipe (light)

```css
radial-gradient(circle at 8% 88%, rgba(165, 155, 243, 0.42) 0%, transparent 42%),
radial-gradient(circle at 94% 8%, rgba(143, 188, 143, 0.28) 0%, transparent 44%),
linear-gradient(135deg, #ececf2 0%, #e6e8ef 100%);
```

### Canvas recipe (dark)

```css
radial-gradient(circle at 8% 88%, rgba(124, 108, 210, 0.28) 0%, transparent 45%),
radial-gradient(circle at 94% 8%, rgba(95, 143, 106, 0.18) 0%, transparent 44%),
linear-gradient(135deg, #121319 0%, #181a22 100%);
```

---

## Layout shell

```
┌────────────┬──────────────────────────────────────┐
│  Sidebar   │  Main                                │
│  ~268px    │  max-width ~1280px, padded           │
│  sticky    │  page hero → bento / content         │
│  full vh   │                                      │
└────────────┴──────────────────────────────────────┘
```

- Desktop (`md+`): sticky sidebar + main column.
- Mobile: collapse sidebar; use a compact top nav or drawer. Keep the same destinations and `aria-current` behavior.
- Skip link to main content is required.

### Sidebar structure (top → bottom)

1. **Brand row (minimal)** — mark/logo + product name only. No subtitle, role line, or tier pill in the default chrome.
2. **Search / commands** — rounded field or button; keyboard hint (e.g. ⌘K) is secondary text, not the accessible name.
3. **Primary actions** — 1–2 high-frequency destinations (overview, primary workflow). Active item uses `--lavender-active` + white label/icon.
4. **Grouped nav** — uppercase section labels + secondary rows with colorful icon wells.
5. **Footer** — theme control only. Do not pin an operational status card in the default sidebar.

Sidebar background (light): peach → lavender → sage vertical gradient. Dark: muted plum → violet → forest charcoal gradient. Sidebar label/nav text stays **darker than body secondary** in light mode for legibility on the wash.

### Main / dashboard structure

1. **Hero row** — page title, one short subtitle, optional stats, one primary CTA.
2. **Bento grid** — prefer `0.95fr / 1.55fr` for top and bottom rows (not equal thirds). Gap ~18px. Card radius ~22–24px.
3. Typical dashboard cards: connect/onboarding, ranking/usage bars, entity list with status marks, summary/telemetry chart.

---

## Components

### Cards

- Background `--bg-card`, border `--border`, shadow `--shadow-card`, radius 22–24px, padding ~20–22px.
- Header: title + optional description left; circular icon action right (36px).

### Buttons

- Pill radius (`9999px`).
- Primary: `--accent` / `--accent-fg`.
- Secondary / ghost: card or transparent + border.
- One primary CTA per hero or dialog.

### Icon wells (sidebar)

Tinted rounded squares (~28–30px) behind stroke icons. Palette:

| Tone | Light well / glyph |
| --- | --- |
| Lavender | `rgba(165,155,243,0.28)` / `#6b5fd4` |
| Sage | `rgba(143,188,143,0.32)` / `#3f7a4a` |
| Peach | `rgba(255,176,140,0.32)` / `#c45f2e` |
| Sky | `rgba(125,184,220,0.32)` / `#2a7aa8` |
| Rose | `rgba(232,150,180,0.3)` / `#b04572` |
| Mint | `rgba(120,200,180,0.3)` / `#2a8a72` |
| Amber | `rgba(240,190,110,0.34)` / `#a86b12` |

On active primary nav, wells invert to white translucent + white glyph. Wells are `aria-hidden`; the control’s name is the text label (or explicit `aria-label` on icon-only mobile controls).

### Segmented tabs

Muted track + pill active segment (card fill + light shadow). Used for alternate modes inside a card.

### Charts

- Horizontal ranking bars: alternate sage / lavender (optional muted third).
- Telemetry line: sage stroke + soft sage area fill; tooltip uses primary CTA colors.
- Axis labels: muted; tabular nums for counts.

### Status

- Success / stable: sage filled circle + check (or “Live” pill with sage soft fill).
- Warning: amber well / amber text—never rely on color alone.
- Operational status (optional, in-page only): sage status dot with soft ring + short plain-language line—not in the default sidebar footer.

### Theme toggle

Segmented moon/sun control. Accessible names describe the option (`Dark theme` / `Light theme`) with `aria-pressed`, or a single button that names the *next* action—pick one pattern and keep it consistent.

---

## Interaction & accessibility

- Primary destinations are real links (or framework `Link`), not clickable divs.
- Exactly one `aria-current="page"` (or equivalent) for the current route.
- Visible `:focus-visible` rings with ≥3:1 contrast. On lavender/active fills, use a deeper ring and an opaque offset (e.g. white / dark card)—do not reuse the same lavender for fill and ring.
- Active primary text on `--lavender-active` must meet **4.5:1** for labels and **3:1** for icons.
- Touch targets ≥44×44px where practical; nav rows should not shrink to the icon well alone.
- Prefer `<nav>` landmarks with clear labels over `menubar` / `menuitem` for site navigation.
- Grouped sections expose a visible heading (or `aria-labelledby`).

---

## Motion

Keep motion quiet:

- 120–160ms ease for hover/active background and color.
- 200–300ms for chart bar width.
- Prefer opacity/transform on cards sparingly; no continuous glow noise.

---

## Do / don’t

| Do | Don’t |
| --- | --- |
| Lavender + sage as the only accents | Default purple-on-white SaaS kits or random rainbow accents |
| Soft canvas gradients + floating cards | Flat gray admin chrome or heavy multi-shadow stacks |
| Wide labeled sidebar with groups | Icon-only rail without text on desktop for complex IA |
| One bento composition per viewport section | Equal card grids stuffed with stats and chips |
| Tokenized light/dark | Hand-flipped dark styles that drift from light |
| Contrast-safe active lavender (`#5f52c4`) | Light lavender fills with white text |

---

## Adoption checklist

When applying this system to a new surface or branch:

1. Define CSS variables for light and dark (table above).
2. Implement the shell: sidebar width ~268px, canvas background, card primitives.
3. Map product destinations into **primary** + **named groups**; assign icon tones without encoding meaning in color alone.
4. Build the main view as hero + bento (or single-purpose detail), not a second nav.
5. Verify Tab order, `aria-current`, focus rings on active items, and contrast in both themes.
6. Keep product copy and feature names out of the design tokens—tokens stay universal.
