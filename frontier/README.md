# Frontier profile

The animated images on the profile README.

- `templates/` — one SVG per section, with `{{placeholders}}` for live numbers.
- `build.py` — reads live GitHub numbers (contributions, longest streak, public repos, latest push), saves them to `data.json`, fills the templates, embeds the fonts and writes `svg/`.
- `svg/` — the rendered images the README shows. Don't edit these by hand.
- `.github/workflows/frontier.yml` runs `build.py` every day and commits the result.

Run locally with `python frontier/build.py`. Without `GITHUB_TOKEN` it re-renders from `data.json`.

## Fonts

All under the SIL Open Font License 1.1 (`fonts/OFL.txt`), subset to Latin and embedded in the SVGs:

- Alfa Slab One — JM Solé
- Oswald — Vernon Adams, Kalapi Gajjar, Cyreal
- IM Fell English and IM Fell English SC — Igino Marini
- Cedarville Cursive — Kimberly Geswein

The look is an original frontier style; it uses no artwork, logos or fonts from any game.
