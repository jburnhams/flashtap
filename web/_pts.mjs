import { createElement } from 'react'
import { renderToStaticMarkup } from 'react-dom/server'
import { Globe } from 'strata-react'
export const path = (lat, lon) => renderToStaticMarkup(createElement(Globe, { label: 'g', start: { lat, lon } })).match(/data-land="true" d="([^"]*)"/)[1]
export const wind = (d, px = 0, py = 0) => { let w = 0
  for (const sub of d.split('M').filter(Boolean)) {
    const n = (sub.match(/-?\d+(\.\d+)?(e-?\d+)?/g) || []).map(Number); const p = []
    for (let i = 0; i + 1 < n.length; i += 2) p.push([n[i], n[i + 1]])
    for (let i = 0; i < p.length; i++) { const [x1, y1] = p[i], [x2, y2] = p[(i + 1) % p.length]
      const side = (x2 - x1) * (py - y1) - (px - x1) * (y2 - y1)
      if (y1 <= py && y2 > py && side > 0) w++; else if (y1 > py && y2 <= py && side < 0) w-- } }
  return w }
