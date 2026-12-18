# Assets

All images, diagrams and recordings used in this repository's documentation, with source and license.

> **Illustrative mockups, not screenshots.** The product images in this folder are illustrative mockups rendered from the HTML/CSS sources under `src/`. They show fictional demo data: the candidate (Alex Morgan) and every employer (including Northwind Logistics, Harbor Health, Brightline Media, Summit Software, Rivermark Retail and Lakeside Systems) are invented. They are not real screenshots of a live account, they do not describe a real person or company, and they imply no partnership, sponsorship or endorsement.

## Inventory

| File | Dimensions | Description | Type | Source / author | License | Modifications |
|---|---|---|---|---|---|---|
| `banner-light.webp` | 2400×1200 | README banner, light theme | Illustrative mockup banner | Creative Studio (original) | Same as repository | WebP encoded from `src/html/banner-light.html` |
| `banner-dark.webp` | 2400×1200 | README banner, dark theme | Illustrative mockup banner | Creative Studio (original) | Same as repository | WebP encoded from `src/html/banner-dark.html` |
| `today-light.webp` | 2400×1500 | Today screen, light theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/today-light.html` |
| `today-dark.webp` | 2400×1500 | Today screen, dark theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/today-dark.html` |
| `board-light.webp` | 2400×1500 | Board screen, light theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/board-light.html` |
| `board-dark.webp` | 2400×1500 | Board screen, dark theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/board-dark.html` |
| `vacancy-light.webp` | 2400×1500 | Vacancy detail screen, light theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/vacancy-light.html` |
| `vacancy-dark.webp` | 2400×1500 | Vacancy detail screen, dark theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/vacancy-dark.html` |
| `insights-light.webp` | 2400×1500 | Insights screen, light theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/insights-light.html` |
| `insights-dark.webp` | 2400×1500 | Insights screen, dark theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/insights-dark.html` |
| `profile-light.webp` | 2400×1500 | Profile screen, light theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/profile-light.html` |
| `profile-dark.webp` | 2400×1500 | Profile screen, dark theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/profile-dark.html` |
| `phones-light.webp` | 2400×1500 | Today and Insights on phone screens, light theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/phones-light.html` |
| `phones-dark.webp` | 2400×1500 | Today and Insights on phone screens, dark theme | Illustrative mockup | Creative Studio (original) | Same as repository | WebP encoded from `src/html/phones-dark.html` |
| `social-preview.png` | 1280×640 | GitHub social preview | Illustrative mockup banner | Creative Studio (original) | Same as repository | Rendered from `src/html/social-preview.html` |
| `logo.svg` | 32×32 viewBox | Career OS project mark (copy of `src/brand/mark.svg`) | Original mark | Career OS maintainers | Same as repository | None |
| `logo-512.png` | 512×512 | Career OS project mark, raster export (copy of `src/brand/icon-512.png`) | Original mark | Career OS maintainers | Same as repository | None |
| `src/build.py` | — | Generator for the HTML pages and PNG/WebP renders | Source | Creative Studio (original) | Same as repository | None |
| `src/html/*.html` | — | HTML/CSS/SVG sources for the images above | Source | Creative Studio (original) | Same as repository | Inline fonts and mark; no external assets |
| `src/brand/mark.svg`, `src/brand/icon-512.png` | — | Career OS mark used in the mockups | Original mark | Career OS maintainers | Same as repository | None |
| `src/fonts/geist-latin-wght-normal.woff2`, `src/fonts/LICENSE-Geist.txt` | — | Geist typeface used to render the mockups | Third-party font | [Geist](https://vercel.com/font) via Fontsource / Vercel | SIL Open Font License 1.1 (full text in `src/fonts/LICENSE-Geist.txt`) | Subset for Latin glyphs; unmodified otherwise |

## Brand attribution

- **Career OS mark:** `src/brand/mark.svg` and `src/brand/icon-512.png` are original Career OS assets, identical to the mark used in `web/brand/mark.svg` and the app icons. No third-party marks appear in any asset.
- **Typeface:** Geist, licensed under the SIL Open Font License 1.1 (`src/fonts/LICENSE-Geist.txt`).
- **Layout:** the mockups follow the visual language of the Career OS interface; they do not contain real screenshots, real user data or real employer logos. Employer icons are simple initials monograms.

## Trademarks

All product names, logos and brands are property of their respective owners. Use of these names, logos and brands does not imply endorsement.

## Regenerating

- Diagrams: Mermaid source lives in the Markdown files; no binary export is needed.
- Mockups: run `python3 src/build.py` from this folder to regenerate the HTML sources and render PNGs; WebP files are encoded from the PNG renders with `cwebp -q 88`. The generator expects headless Google Chrome and `cwebp` on the local machine. The committed HTML and font files are the reproducible sources; the binary renders are not edited by hand.
