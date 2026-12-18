# Career OS web app

The Career OS interface: React 19, TypeScript, Vite and Tailwind CSS 4, installable as a PWA.

```bash
npm ci
npm run lint      # oxlint
npm run build     # strict type check + production bundle in dist/
```

The API (`careeros serve`) serves `dist/` at `/` and the JSON API at `/api`.

| Path | Contents |
|---|---|
| `src/App.tsx` | Shell: sidebar on desktop, floating dock on the phone |
| `src/pages/` | Today, board, vacancy detail, insights, profile and mail screens |
| `src/ui.tsx` | Shared components (Button, Card, Segmented, Pill, Monogram, Row, Section, Page) |
| `src/api.ts` | Typed API client, labels and formatting helpers |
| `src/index.css` | Design tokens for light and dark, utilities (`glass`, `pressable`, `hoverable-row`) |
| `public/` | Manifest, service worker, icons and the pre-paint theme script |
| `brand/` | Logo mark and the script that renders the app icons |

See [architecture](../docs/architecture.md#web-app-web) and [development](../docs/development.md).
