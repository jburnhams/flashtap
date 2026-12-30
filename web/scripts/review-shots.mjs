// Screenshots and headless render checks for the round review kit (docs/round-review.md, verification.md §3):
//   node scripts/review-shots.mjs [--warn-only] <base url of a running server> <kit folder>...
// Reads each folder's kit.json, writes each round's `shot` path, and emits `<kit>/render-report.json`.
// Uses the local Chromium Playwright finds (or the one named by CHROMIUM_PATH). Nothing is recorded by the page.
import { readFileSync, writeFileSync, mkdirSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { chromium } from 'playwright'

const rawArgs = process.argv.slice(2)
const warnOnly = rawArgs.includes('--warn-only')
const positional = rawArgs.filter(a => a !== '--warn-only')
const [base, ...kits] = positional
if (!base || kits.length === 0) {
  console.error('usage: review-shots.mjs [--warn-only] <base url> <kit folder>...')
  process.exit(2)
}

async function runRenderChecks(page) {
  return page.evaluate(() => {
    const issues = []
    const root = document.querySelector('[data-testid="review-round"]')
    if (!root) {
      return [{ code: 'MISSING_ROOT', severity: 'error', message: 'Missing [data-testid="review-round"] container.' }]
    }

    const isVisible = el => {
      const style = window.getComputedStyle(el)
      if (style.display === 'none' || style.visibility === 'hidden' || Number(style.opacity) === 0) return false
      if (el.closest('.sr-only, [aria-hidden="true"]')) return false
      return true
    }

    // 1. Zero-size or failed <img> elements.
    for (const img of root.querySelectorAll('img')) {
      const rect = img.getBoundingClientRect()
      if (!img.complete || img.naturalWidth === 0) {
        issues.push({
          code: 'IMAGE_LOAD_FAILED',
          severity: 'error',
          message: `Image failed to load: ${img.getAttribute('src') || '(no src)'}`,
        })
      } else if (rect.width === 0 || rect.height === 0) {
        issues.push({
          code: 'IMAGE_ZERO_SIZE',
          severity: 'error',
          message: `Image rendered with zero size (${rect.width}x${rect.height}): ${img.getAttribute('src') || '(no src)'}`,
        })
      }
    }

    // 2. Zero-size visible <svg> elements.
    for (const svg of root.querySelectorAll('svg')) {
      const style = window.getComputedStyle(svg)
      if (style.display === 'none' || style.visibility === 'hidden') continue
      if (svg.closest('.sr-only')) continue
      const rect = svg.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) {
        issues.push({
          code: 'SVG_ZERO_SIZE',
          severity: 'error',
          message: `SVG rendered with zero size (${rect.width}x${rect.height}).`,
        })
      }
    }

    // 3. Horizontal viewport overflow and clipped text/tile overflow.
    if (document.documentElement.scrollWidth > window.innerWidth + 1) {
      issues.push({
        code: 'VIEWPORT_OVERFLOW',
        severity: 'error',
        message: `Document horizontal overflow: scrollWidth=${document.documentElement.scrollWidth} > innerWidth=${window.innerWidth}.`,
      })
    }
    const vw = window.innerWidth
    for (const el of root.querySelectorAll('button, [role="button"], a[href], h1, h2, p, span')) {
      if (!isVisible(el)) continue
      const rect = el.getBoundingClientRect()
      if (rect.width === 0 || rect.height === 0) continue
      if (rect.right > vw + 2 || rect.left < -2) {
        issues.push({
          code: 'ELEMENT_CLIPPED_VIEWPORT',
          severity: 'error',
          message: `Element extends outside viewport [${Math.round(rect.left)}, ${Math.round(rect.right)}] vs [0, ${vw}]: ${(el.textContent || '').trim().slice(0, 60)}`,
        })
      }
      const style = window.getComputedStyle(el)
      if (
        (style.overflowX === 'hidden' || style.overflowX === 'clip') &&
        el.scrollWidth > el.clientWidth + 2 &&
        el.clientWidth > 0
      ) {
        issues.push({
          code: 'TEXT_OR_TILE_CLIPPED',
          severity: 'error',
          message: `Clipped horizontal content (scrollWidth=${el.scrollWidth} > clientWidth=${el.clientWidth}): ${(el.textContent || '').trim().slice(0, 60)}`,
        })
      }
    }

    // 4. Overlapping interactive hit targets and unclickable Hotspots regions.
    const controls = Array.from(root.querySelectorAll('button, [role="button"], a[href]')).filter(el => {
      if (el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true') return false
      if (el.closest('[inert]')) return false
      if (!isVisible(el)) return false
      const rect = el.getBoundingClientRect()
      return rect.width > 1 && rect.height > 1
    })

    const isClipped = el => window.getComputedStyle(el).clipPath !== 'none'
    for (let i = 0; i < controls.length; i += 1) {
      const a = controls[i]
      const ra = a.getBoundingClientRect()
      for (let j = i + 1; j < controls.length; j += 1) {
        const b = controls[j]
        if (a.contains(b) || b.contains(a)) continue
        // Clipped Hotspots polygons share bounding-box corners while remaining disjoint; occlusion is checked below.
        if (isClipped(a) || isClipped(b)) continue
        const rb = b.getBoundingClientRect()
        const ox = Math.min(ra.right, rb.right) - Math.max(ra.left, rb.left)
        const oy = Math.min(ra.bottom, rb.bottom) - Math.max(ra.top, rb.top)
        if (ox > 4 && oy > 4) {
          const area = ox * oy
          const minArea = Math.min(ra.width * ra.height, rb.width * rb.height)
          if (area / minArea > 0.2) {
            issues.push({
              code: 'OVERLAPPING_HIT_TARGETS',
              severity: 'error',
              message: `Interactive targets overlap (${Math.round((area / minArea) * 100)}%): "${(a.getAttribute('aria-label') || a.textContent || '').trim().slice(0, 40)}" vs "${(b.getAttribute('aria-label') || b.textContent || '').trim().slice(0, 40)}".`,
            })
          }
        }
      }
    }

    // Check clickable Hotspots regions: some point of the box must reach the region. A sea or a country in parts
    // is often hollow or bent, so the average of its corners can lie outside it; hit testing honours clip-path.
    const STEPS = 48
    const reaches = (btn, rect) => {
      for (let i = 0; i < STEPS; i += 1) {
        for (let j = 0; j < STEPS; j += 1) {
          const hit = document.elementFromPoint(
            rect.left + ((i + 0.5) / STEPS) * rect.width,
            rect.top + ((j + 0.5) / STEPS) * rect.height,
          )
          if (hit && (hit === btn || btn.contains(hit))) return true
        }
      }
      return false
    }

    for (const btn of root.querySelectorAll('[data-hotspot], button[style*="clip-path"]')) {
      if (btn.closest('[inert]') || btn.hasAttribute('disabled') || !isVisible(btn)) continue
      const rect = btn.getBoundingClientRect()
      if (rect.width <= 1 || rect.height <= 1) continue
      if (!reaches(btn, rect)) {
        issues.push({
          code: 'UNCLICKABLE_HOTSPOT',
          severity: 'error',
          message: `Hotspot region "${(btn.getAttribute('aria-label') || '').trim()}" is covered everywhere (box at ${Math.round(rect.left)},${Math.round(rect.top)}).`,
        })
      }
    }

    return issues
  })
}

const browser = await chromium.launch({ executablePath: process.env.CHROMIUM_PATH || undefined })
const page = await browser.newPage({ viewport: { width: 1100, height: 800 }, deviceScaleFactor: 1 })

// The client log posts to the site's own `/_events`, which a preview server does not have: take it here, so a
// round is not reported as broken for it.
await page.route('**/_events', route => route.fulfill({ status: 204 }))

let runtimeErrors = []
page.on('console', msg => {
  if (msg.type() === 'error') {
    runtimeErrors.push({ code: 'CONSOLE_ERROR', severity: 'error', message: msg.text() })
  }
})
page.on('pageerror', err => {
  runtimeErrors.push({ code: 'PAGE_ERROR', severity: 'error', message: String(err) })
})

let made = 0
let totalErrors = 0
for (const kit of kits) {
  const doc = JSON.parse(readFileSync(join(kit, 'kit.json'), 'utf8'))
  const roundReports = []
  for (const r of doc.rounds) {
    runtimeErrors = []
    let loaded = true
    let issues = []
    try {
      await page.goto(new URL(r.url, base.endsWith('/') ? base : `${base}/`).toString(), { waitUntil: 'networkidle' })
      await page.getByTestId('review-round').waitFor({ timeout: 15000 })
      await page.waitForTimeout(400) // pictures and the board's own settling
      // A map strata-etch draws when first asked can still be on its way; one that never comes is reported below.
      await page.waitForFunction(() => [...document.images].every(i => i.complete), null, { timeout: 15000 }).catch(() => {})
      issues = [...runtimeErrors, ...(await runRenderChecks(page))]
    } catch (err) {
      loaded = false
      issues = [...runtimeErrors, { code: 'ROUND_LOAD_FAILED', severity: 'error', message: String(err) }]
    }
    const errors = issues.filter(i => i.severity === 'error').length
    totalErrors += errors
    roundReports.push({ id: r.id, shot: r.shot, ok: errors === 0, issues })
    if (loaded) {
      const file = join(kit, r.shot)
      mkdirSync(dirname(file), { recursive: true })
      await page.screenshot({ path: file, fullPage: true })
      made += 1
    }
  }
  const report = {
    ok: roundReports.every(r => r.ok),
    rounds: roundReports,
  }
  writeFileSync(join(kit, 'render-report.json'), `${JSON.stringify(report, null, 2)}\n`, 'utf8')
}
await browser.close()
console.log(`${made} screenshots, ${totalErrors} render error(s)`)
if (totalErrors > 0 && !warnOnly) process.exit(1)
