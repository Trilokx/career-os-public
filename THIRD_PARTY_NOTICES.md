# Third-party notices

This project includes or depends on the following third-party material.

## Bundled code and prompts

| Component | Version | License | Source |
|---|---|---|---|
| [ats-scrapers](https://github.com/kalil0321/ats-scrapers) by Kalil Bouzigues | `>=0.2.0` | [MIT](https://github.com/kalil0321/ats-scrapers/blob/main/LICENSE) | Hosted ATS vacancy data contract for the radar |
| [humanizer](https://github.com/blader/humanizer) by Siqi Chen | bundled prompt | MIT, included as `careeros/prompts/humanizer.LICENSE` | Style pass that removes AI tells from letters (`careeros/prompts/humanizer.md`) |

Career OS integrates the ats-scrapers package and data contract; it does not claim authorship of its provider scrapers.

## Fonts, icons and media

| Item | License | Source |
|---|---|---|
| [Geist](https://vercel.com/font) typeface, bundled as `@fontsource-variable/geist` and `docs/assets/src/fonts/geist-latin-wght-normal.woff2` | [SIL Open Font License 1.1](docs/assets/src/fonts/LICENSE-Geist.txt) | Vercel / Fontsource |
| [Lucide](https://lucide.dev) icons via `lucide-react` | [ISC](https://lucide.dev/license) | Lucide |
| Career OS mark and mockup sources under `docs/assets/` | Same as repository (original work) | See [docs/assets/README.md](docs/assets/README.md) |

## Other dependencies

Python and Node.js dependencies are declared in `pyproject.toml` and `web/package.json`; each remains under its own license. Package licenses do not grant rights to redistribute vacancy datasets or employer content. Career OS fetches source data at runtime and ships only fictional demo and test data.

All product names, logos and brands are property of their respective owners. Use of these names, logos and brands does not imply endorsement.
