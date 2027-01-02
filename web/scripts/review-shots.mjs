// Screenshots and headless render checks for the round review kit (docs/round-review.md, verification.md §3):
//   node scripts/review-shots.mjs [--warn-only] <base url of a running server> <kit folder>...
// Reads each folder's kit.json, writes each round's `shot` path, and emits `<kit>/render-report.json`.
// Each round is then played with the mouse, answering anyhow, to see that it never stops with no way on, and how it is
// answered is kept in the report (`board`: boxes to type in, and whether there are keys on the screen for them).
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

/** Waits until no quick look is counting 3, 2, 1 to its pictures. */
function countedDown(page) {
  return page.waitForFunction(() => !document.querySelector('[data-glimpse="counting"]'), null, { timeout: 15000, polling: 50 }).catch(() => {})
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

    // A road on a map is a curved line: two in one picture have boxes that cross wherever the lines themselves run. What
    // counts is whether the line can be pressed, so that is checked below and its box is not.
    const isLine = el => typeof el.getPointAtLength === 'function'

    // 4. Overlapping interactive hit targets and unclickable Hotspots regions.
    const controls = Array.from(root.querySelectorAll('button, [role="button"], a[href]')).filter(el => {
      if (el.hasAttribute('disabled') || el.getAttribute('aria-disabled') === 'true') return false
      if (el.closest('[inert]')) return false
      if (!isVisible(el)) return false
      const rect = el.getBoundingClientRect()
      if (isLine(el)) return rect.width > 1 || rect.height > 1 // a straight road's box has no height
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
        if (isClipped(a) || isClipped(b) || isLine(a) || isLine(b)) continue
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

    // A road drawn right over something else that is pressed: their boxes were not compared above.
    for (const el of controls) {
      if (isLine(el) || isClipped(el)) continue // a clipped region is checked below
      const box = el.getBoundingClientRect()
      const over = document.elementFromPoint((box.left + box.right) / 2, (box.top + box.bottom) / 2)
      if (!over || !isLine(over) || reaches(el, box)) continue
      issues.push({
        code: 'OVERLAPPING_HIT_TARGETS',
        severity: 'error',
        message: `"${(el.getAttribute('aria-label') || el.textContent || '').trim().slice(0, 40)}" lies under a line and cannot be pressed.`,
      })
    }

    // A line that something else lies over for half its length or more: what a learner presses is often not it.
    const POINTS = 40
    for (const line of controls.filter(isLine)) {
      const length = line.getTotalLength()
      const onScreen = line.getScreenCTM()
      if (!length || !onScreen) continue
      let reached = 0
      let tried = 0 // off the screen nothing is hit, so only what is on it counts
      for (let i = 0; i < POINTS; i += 1) {
        const at = line.getPointAtLength(((i + 0.5) / POINTS) * length).matrixTransform(onScreen)
        if (at.x < 0 || at.y < 0 || at.x >= innerWidth || at.y >= innerHeight) continue
        tried += 1
        const hit = document.elementFromPoint(at.x, at.y)
        if (hit === line || line.contains(hit)) reached += 1
      }
      if (!tried) {
        issues.push({
          code: 'OVERLAPPING_HIT_TARGETS',
          severity: 'error',
          message: `Line "${(line.getAttribute('aria-label') || '').trim().slice(0, 40)}" is wholly off the screen, so it cannot be pressed.`,
        })
      }
      if (reached < tried / 2) {
        issues.push({
          code: 'OVERLAPPING_HIT_TARGETS',
          severity: 'error',
          message: `Line "${(line.getAttribute('aria-label') || '').trim().slice(0, 40)}" can be pressed on only ${Math.round((reached / tried) * 100)}% of its length on the screen.`,
        })
      }
    }

    // Check clickable Hotspots regions: some point of the box must reach the region. A sea or a country in parts
    // is often hollow or bent, so the average of its corners can lie outside it; hit testing honours clip-path.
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

/** What the board offers a mouse now: the way on (Next, Skip), the things an answer is made with, the boxes to type in,
 * and the buttons that only change or take back what was put. Buttons that say something again are none of these. */
function boardNow(page) {
  return page.evaluate(() => {
    const root = document.querySelector('[data-testid="review-round"]')
    const out = { next: false, check: -1, nextBox: -1, answers: [], others: [], plays: [], names: {}, boxes: 0, keys: false }
    if (!root) return out
    const shown = el => {
      const s = getComputedStyle(el)
      const r = el.getBoundingClientRect()
      return s.visibility !== 'hidden' && s.display !== 'none' && r.width > 1 && r.height > 1 && !el.closest('.sr-only, [inert], [aria-hidden="true"]')
    }
    const free = el => shown(el) && !el.matches(':disabled, [aria-disabled="true"]') && !el.closest('[aria-disabled="true"], fieldset:disabled')
    const typed = [...root.querySelectorAll('input, textarea')].filter(
      el => free(el) && !el.readOnly && ['text', 'number', 'search', 'tel', 'textarea'].includes(el.type),
    )
    out.boxes = typed.length
    const named = el => (el.getAttribute('aria-label') || el.textContent || '').replace(/\s+/g, ' ').trim()
    const all = [...root.querySelectorAll('button, [role="button"], [role="radio"], [role="checkbox"], [role="option"], [role="row"], [role="gridcell"]')]
    // Ten digits to press are keys, however the board draws them; so is anything it calls a number line or keyboard.
    const digits = new Set(all.filter(free).map(named).filter(t => /^\d$/.test(t)))
    out.keys = digits.size >= 10 || root.querySelector('[aria-label="Number line"], [aria-label="Number pad"], [aria-label="Keyboard"]') !== null
    all.forEach((el, n) => {
      el.dataset.reviewAt = String(n)
      if (!free(el)) return
      const name = named(el)
      out.names[n] = name.slice(0, 40)
      // The typing pad's "Next box" only moves between boxes; taken for the way on, it passed a round nobody had answered.
      if (/^next box\b/i.test(name)) out.nextBox = n
      else if (/^(next|skip)\b/i.test(name)) out.next = true
      // Something to hear: not an answer, but a board may open only once it has been heard.
      else if (/^(say|hear|listen|play)\b/i.test(name)) out.plays.push(n)
      else if (/^(check|done)\b/i.test(name)) out.check = n
      else if (/^(undo|clear|start again|reset|watch|show|capitals|small letters|bigger numbers|delete|write by hand)\b/i.test(name)) out.others.push(n)
      else out.answers.push(n)
    })
    return out
  })
}

const MISS_TRIES = 2 // how often a round got right at once is begun again, to see a wrong answer
const PRESSES = 30 // enough to fill a board and check it twice; one not over by then was still taking answers
const SETTLES_MS = 9000 // the longest a board may take to walk through a wrong answer before it must take another

/** Plays the round with the mouse, answering anyhow, until it ends. A learner whose answer was wrong was once left with
 * nothing to press and no Next (the owner, 2027-01-01); a board seen only before it is answered does not show that. */
async function playOn(page, pressed, board, from = 0) {
  let checked = 0
  let failed = 0
  let lastWasCheck = false
  let lastWasKey = false
  let idle = 0
  let heard = false
  for (let n = 0; n < PRESSES; n += 1) {
    let now = await boardNow(page)
    for (let waited = 0; waited < SETTLES_MS && !now.next && now.check < 0 && now.answers.length === 0; waited += 300) {
      await page.waitForTimeout(300)
      now = await boardNow(page)
    }
    // A board may bring out its boxes only once something is heard.
    if (now.boxes > board.boxes) Object.assign(board, { boxes: now.boxes, keys: now.keys })
    if (now.next) return { issues: [], first: (checked || pressed.length) === 1 }
    const nothing = now.check < 0 && now.answers.length === 0
    if (nothing && !heard && pressed.length === 0 && now.plays.length > 0) {
      heard = true
      const first = now.plays.find(n => /^play\b/i.test(now.names[n])) ?? now.plays[0]
      await page.locator(`[data-review-at="${first}"]`).first().click({ timeout: 2000, force: true }).catch(() => {})
      continue
    }
    idle = nothing ? idle + 1 : 0
    if (nothing && (now.others.length === 0 || idle > 3)) {
      // A board that could only be typed in has its own finding, from `board`.
      if (now.boxes > 0) return { issues: [] }
      // Nothing was ever found to press: a board worked in a way this does not know, which says nothing against it.
      if (pressed.length === 0) return { issues: [{ code: 'NOT_PLAYED', severity: 'warning', message: 'Nothing was found to press, so the round was not played.' }] }
      return {
        issues: [
          {
            code: 'STUCK_AFTER_ANSWER',
            severity: 'error',
            message: `After ${checked ? `${checked} checked answer(s)` : `${pressed.length} press(es)`} there is nothing left to press and no Next: the learner cannot try again or move on.`,
          },
        ],
      }
    }
    // Check whenever it can be pressed: a wrong answer is the point.
    // The same answer checked again is no new try, so another is made between two checks. Where there is nothing but
    // Check (a board typed in), a second press that still leaves it open is enough to show it is not stuck.
    const again = now.check >= 0 && lastWasCheck
    if (again && now.answers.length === 0) return { issues: [] }
    // Each box gets one key and then the next box, or every key would go in the first and Check never open.
    const on = now.nextBox >= 0 && now.check < 0 && lastWasKey
    const at = on ? now.nextBox : now.check >= 0 && !again ? now.check : nothing ? now.others[0] : now.answers[(n * 7 + from) % now.answers.length]
    // Only a press that landed counts: a button that had just gone would otherwise read as an answer that locked the board.
    const landed = await page.locator(`[data-review-at="${at}"]`).first().click({ timeout: 2000, force: true }).then(() => true, () => false)
    if (landed) {
      failed = 0
      lastWasCheck = at === now.check
      lastWasKey = !on && !lastWasCheck
      if (lastWasCheck) checked += 1
      pressed.push(now.names[at] || 'a thing with no name')
    } else {
      failed += 1
      if (failed > 3) return { issues: [{ code: 'NOT_PLAYED', severity: 'warning', message: `"${now.names[at]}" could not be pressed, so the round was not played to its end.` }] }
    }
    await page.waitForTimeout(250)
  }
  return { issues: [] }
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
    let board = null
    let played = null
    try {
      await page.goto(new URL(r.url, base.endsWith('/') ? base : `${base}/`).toString(), { waitUntil: 'networkidle' })
      await page.getByTestId('review-round').waitFor({ timeout: 15000 })
      await page.waitForTimeout(400) // pictures and the board's own settling
      // A map strata-etch draws when first asked can still be on its way; one that never comes is reported below.
      await page.waitForFunction(() => [...document.images].every(i => i.complete), null, { timeout: 15000 }).catch(() => {})
      // The picture first: it is the board as a learner meets it, before anything is pressed. A quick look counts 3, 2, 1
      // before its pictures, and a board taken then showed a big "3" that a reviewer read as the answer given away.
      await countedDown(page)
      const hidden = (await page.locator('[data-glimpse="gone"]').count()) > 0
      const file = join(kit, r.shot)
      mkdirSync(dirname(file), { recursive: true })
      await page.screenshot({ path: file, fullPage: true })
      made += 1
      issues = [...runtimeErrors, ...(await runRenderChecks(page))]
      // Pictures shown for less time than the board took to settle: the shot has the empty room they leave, as a learner has.
      if (hidden) issues.push({ code: 'QUICK_LOOK_OVER', severity: 'warning', message: 'The quick look had ended when the screenshot was taken, so its pictures are not in it. They were shown.' })
    } catch (err) {
      loaded = false
      issues = [...runtimeErrors, { code: 'ROUND_LOAD_FAILED', severity: 'error', message: String(err) }]
    }
    if (loaded) {
      try {
        const { boxes, keys } = await boardNow(page)
        board = { boxes, keys }
        runtimeErrors = []
        let pressed = []
        let end = await playOn(page, pressed, board)
        // Right at the first go shows nothing of what a miss does, so the round is opened again and begun elsewhere.
        for (let from = 1; end.first && from <= MISS_TRIES; from += 1) {
          await page.reload({ waitUntil: 'networkidle' })
          await page.getByTestId('review-round').waitFor({ timeout: 15000 })
          await page.waitForTimeout(400)
          pressed = []
          end = await playOn(page, pressed, board, from)
        }
        if (end.first) end.issues.push({ code: 'NO_MISS_PLAYED', severity: 'warning', message: 'Every first answer tried was right, so what a wrong one does was not seen.' })
        issues.push(...end.issues, ...runtimeErrors)
        // A fault that is only there once answered (two arrows one over the other) shows in no first picture.
        const after = r.shot.replace(/\.png$/, '-played.png')
        await countedDown(page) // a wrong answer shows it again
        await page.screenshot({ path: join(kit, after), fullPage: true })
        played = { pressed, shot: after }
      } catch (err) {
        issues.push({ code: 'PLAY_FAILED', severity: 'warning', message: `The round could not be played: ${String(err).slice(0, 200)}` })
      }
    }
    const errors = issues.filter(i => i.severity === 'error').length
    totalErrors += errors
    roundReports.push({ id: r.id, shot: r.shot, ok: errors === 0, issues, ...(board && { board }), ...(played && { played }) })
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
