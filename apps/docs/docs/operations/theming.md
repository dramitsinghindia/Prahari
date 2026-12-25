# Theming (light & dark)

The console opens in the **light** theme: a navy menu, an orange accent, one
blue for actions, and white cards on a pale page. The button in the top bar
cycles **light → system → dark → light**. **System** follows the operating
system and changes with it. The dark theme keeps the same navy.

This page is for operators and contributors who want to know how the themes
work and how to write a component that suits both.

## How it fits together

| Layer | File | Purpose |
| --- | --- | --- |
| Palette | `apps/web/src/app/palette.css` | What every Tailwind shade means in each theme. **Generated** |
| Generator | `apps/web/scripts/generate-palette.mjs` | Edit this, then run it. `--check` fails if the file is stale |
| Tokens | `apps/web/src/app/globals.css` | The semantic names: `--surface-*`, `--fg-*`, `--accent` |
| Tailwind | `apps/web/tailwind.config.ts` | Maps `bg-surface-*`, `text-fg-*`, `bg-accent` onto the tokens |
| Provider | `apps/web/src/components/theme/ThemeProvider.tsx` | Holds the choice, saves it, follows the operating system |
| Bootstrap | `apps/web/src/components/theme/themeScript.ts` | Sets the theme before the first paint, so there is no flash |

Everything keys off `<html data-theme="light">` or `"dark"`.

### Why the palette is generated

Much of the console was written for a dark background, with classes such as
`text-gray-300` and `bg-red-950/40`. Tailwind compiles each to a CSS variable,
so the shade is redefined per theme in one place. In the light theme the ramps
run the other way: the class that meant "readable on a dark card" means
readable on a white one. `text-white` means the strongest text on a card, and
literal white on a filled button; the palette handles both.

## Colours

| Role | Value |
| --- | --- |
| Menu | `#0b2d5b`, with `#08244b` for its header and footer |
| Accent: current page, top line, sign-in button | `#ff8a00` |
| Actions and links | `#1a5fe0` |
| Page and card, light | `#f2f5fa` and `#ffffff` |
| Page and card, dark | `#071833` and `#0d274f` |

Severity looks the same in both themes and on every page. Use the class, never
a colour of your own:

| Class | Fill | Text |
| --- | --- | --- |
| `sev-critical` | `#dc2626` | white |
| `sev-high` | `#fb923c` | near-black |
| `sev-medium` | `#fde047` | near-black |
| `sev-low` | `#dbe7fe` | blue |

## Writing a component

1. Prefer the semantic names: `bg-surface-card`, `bg-surface-subtle` for
   something inset, `border-surface-border`, `text-fg-primary`,
   `text-fg-secondary`, `text-fg-muted`, and `text-fg-heading` for headings.
2. Raw shades follow the theme too, but read them as they would look in the
   dark theme: `text-gray-300` is secondary text, not pale grey.
3. Do not write a hex colour on a surface that has to follow the theme.
4. Text on the orange accent is navy. White on it fails the contrast
   requirement.
5. Look at both themes before you finish.

A surface tuned for dark, such as the graph canvas or the code editors, sits
inside a `data-theme="dark"` element with `text-fg-primary` on it, so its
contents take the dark shades wherever it appears.

## Your organisation's own brand

A white-labelled organisation sets its name, logo and two colours under
**Settings → Branding**. Those replace the name and mark at the top of the menu;
the rest of the scheme stays.

## Accessibility

Text is held to **WCAG AA**. The component tests under
`apps/web/src/test/a11y.test.tsx` run axe on every pull request. They cannot
measure contrast, because the test environment does not compute colours, so
check contrast in a browser when you change the palette.
