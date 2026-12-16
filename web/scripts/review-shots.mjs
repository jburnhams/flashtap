// Screenshots for the round review kit (docs/round-review.md): one PNG of each sampled round as the board draws it.
//   node scripts/review-shots.mjs <base url of a running server> <kit folder>...
// Reads each folder's kit.json and writes its `shot` path. Uses the local Chromium Playwright finds (or the one named
// by CHROMIUM_PATH). Nothing is recorded by the page: it is /review/round, which only draws a round.
import { readFileSync, mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { chromium } from 'playwright'

const [base, ...kits] = process.argv.slice(2)
if (!base || kits.length === 0) {
  console.error('usage: review-shots.mjs <base url> <kit folder>...')
  process.exit(2)
}
const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined })
const page = await browser.newPage({ viewport: { width: 1100, height: 800 }, deviceScaleFactor: 1 })
let made = 0
for (const kit of kits) {
  const doc = JSON.parse(readFileSync(join(kit, 'kit.json'), 'utf8'))
  for (const r of doc.rounds) {
    await page.goto(new URL(r.url, base.endsWith('/') ? base : `${base}/`).toString())
    await page.getByTestId('review-round').waitFor({ timeout: 15000 })
    await page.waitForTimeout(400) // pictures and the board's own settling
    const file = join(kit, r.shot)
    mkdirSync(dirname(file), { recursive: true })
    await page.screenshot({ path: file, fullPage: true })
    made += 1
  }
}
await browser.close()
console.log(`${made} screenshots`)
