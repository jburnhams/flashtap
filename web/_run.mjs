import { path, wind } from './_pts.mjs'
console.log(path(10,20).slice(0,200))
import fs from 'fs'
const src = fs.readFileSync('../src/flashtap/templates/globe.py','utf8')
for (const [name, land] of [['CONTINENTS', true], ['OCEANS', false]]) {
  const block = src.split(name + ': dict')[1].split('\n}')[0]
  for (const line of block.split('\n').slice(1)) {
    const m = line.match(/"([^"]+)": \((.*)\),/); if (!m) continue
    for (const p of m[2].matchAll(/\((-?\d+), (-?\d+)\)/g)) {
      const d = path(+p[1], +p[2]); const R = [0,1,-1].flatMap(x=>[0,1,-1].map(y=>[x*6,y*6]))
      const hits = R.map(([x,y]) => wind(d, x, y) !== 0)
      if (hits.some(h => h !== land)) console.log('BAD', m[1], p[1], p[2], hits.filter(h=>h===land).length, '/9')
    }
  }
}
