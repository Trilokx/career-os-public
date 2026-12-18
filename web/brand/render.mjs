// Renders the brand mark to the PNG icons the PWA and iOS home screen need. Run: npm run icons
import { readFileSync, writeFileSync } from 'node:fs'
import { Resvg } from '@resvg/resvg-js'

const svg = readFileSync(new URL('./mark.svg', import.meta.url), 'utf8')
// Maskable icons get a full-bleed background so Android's mask never shows a transparent corner.
const maskable = svg.replace(/rx="9"/, 'rx="0"')
const out = (name, source, size) =>
  writeFileSync(new URL(`../public/${name}`, import.meta.url), new Resvg(source, { fitTo: { mode: 'width', value: size } }).render().asPng())

out('icon-192.png', svg, 192)
out('icon-512.png', svg, 512)
out('icon-maskable-512.png', maskable, 512)
out('apple-touch-icon.png', maskable, 180) // iOS rounds the corners itself
writeFileSync(new URL('../public/favicon.svg', import.meta.url), svg)
console.log('icons written')
