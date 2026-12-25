# `apps/web/public/demo/` — screencast assets

This directory is the **canonical home** for the Prahari product tour recording
and the preview loop cut from it. The README, the documentation portal and the
onboarding hero link to the paths below; treat them as a stable contract.

| Asset | What it is | Size |
|---|---|---|
| `demo.mp4` | The 90-second product tour — 1 min 30 s, 1920×1080, H.264, no audio | ~2.7 MB |
| `hero.gif` | README preview loop, 10 s, 720px wide, cut from the Investigation Rail shot | ~1.4 MB |
| `demo-poster.png` | 1920×1080 still of the dashboard, used as a thumbnail | ~0.3 MB |

## What the recording shows, and what is real in it

The console of this tree (`v24.5.0`), built for production and recorded on
**2026-12-25** at real speed with no cuts: sign-in through the real login form,
the alert queue, the Investigation Rail opening on a critical alert, that
alert's own page with the local model's verdict, the entity queue fusion scored,
three cases, the live CISA KEV catalogue (1,867 indicators), and the dashboard
as the closing frame.

It is the same deployment, on the same day, as the still captures. What was real
in it and what was authored is set out once, in
[`../screenshots/README.md`](../screenshots/README.md): the services, the KEV
entries and the AI verdicts are real; the twelve security events and the three
cases were written for the purpose. Demo mode was off and no alert was inserted
into the database.

## How it was produced

- **Recorder** — `apps/web/e2e/demo/screencast.spec.ts` (Playwright, Chromium,
  1920×1080, video on), following
  [`docs/demo/SCREENCAST_SHOTLIST.md`](../../../../docs/demo/SCREENCAST_SHOTLIST.md)
  shot for shot, signed in as an administrator that exists only on the
  throwaway capture deployment. The password never appears on screen — the
  form masks it.
- **Transcode** — `ffmpeg`: H.264/AAC `demo.mp4` (crf 22, faststart), and
  `hero.gif` cut from the Investigation Rail shot (window 16 s +10 s,
  palettegen, 720 px, 15 fps).
- **Verification** — frames were extracted from both the webm and the
  rendered gif and inspected before committing; the gif's window was chosen
  from those frames. The previous cut shipped ten seconds of 404 page because
  nobody looked.

## Re-recording

`pnpm prahari:demo --record` reproduces the whole path against the seeded demo
stack (with the `visuals` compose profile, so the threat-intel shot shows the
live KEV catalogue) and writes all three assets here — anything captured that
way is demo-stack output and this file must say so if it is committed.
`.github/workflows/screencast.yml` records the same spec on manual trigger
and uploads the result as a workflow artifact; it commits nothing. For a
recording like the current one, point the recorder at a real stack:
`PRAHARI_SCREENCAST_URL` plus the `PRAHARI_SCREENCAST_EMAIL` /
`PRAHARI_SCREENCAST_PASSWORD` overrides, then the same ffmpeg steps (the gif
window is `PRAHARI_HERO_GIF_START` / `PRAHARI_HERO_GIF_DURATION`).

Keep the budget in mind if you replace them: these files are committed, so
every byte is cloned by everybody. `demo.mp4` under 8 MB and `hero.gif` under
5 MB are the ceilings; the current files are well inside both.
