import { useState } from 'react'
import world from '@svg-maps/world'
import type { Report } from './report'

type Shape = { id: string; name: string; path: string }
const shapes: Shape[] = world.locations
const names = new Map(shapes.map(shape => [shape.id.toUpperCase(), shape.name]))
const labels = new Intl.DisplayNames(['en'], { type: 'region' })
const nameFor = (code: string) => names.get(code) || (/^[A-Z]{2}$/.test(code) ? labels.of(code) : 'Unknown')
const views = (n: number) => n.toLocaleString() + (n === 1 ? ' view' : ' views')

export default function LocationMap({ rows = [], total }: { rows: Report['countries']; total: number }) {
  const [selected, select] = useState('')
  const [hover, setHover] = useState<{code: string; x: number; y: number}>()
  const countries = rows.filter(row => /^[A-Z]{2}$/.test(row.label))
  const counts = new Map(countries.map(row => [row.label, row]))
  const max = Math.max(1, ...countries.map(row => row.views))
  const located = countries.reduce((sum, row) => sum + row.views, 0)
  const current = hover?.code || (names.has(selected) || counts.has(selected) ? selected : countries[0]?.label)
  const entry = counts.get(current)
  const toggle = (code: string) => select(value => value === code ? '' : code)

  return <section className="traffic-map">
    <h2>Visitor locations<small>{views(located)} with location · {Math.max(0,total-located).toLocaleString()} unknown</small></h2>
    <div className="traffic-map-layout">
      <div className="traffic-atlas" onPointerLeave={()=>setHover(undefined)}>
        <svg viewBox={world.viewBox} role="group" aria-label="Page views by country"
          onKeyDown={event=>{ if(event.key==='Escape'){ select(''); setHover(undefined) } }}>
          {shapes.map(({id,name,path})=>{
            const code = id.toUpperCase()
            const value = counts.get(code)?.views || 0
            return <path key={id} d={path} role="button" tabIndex={value ? 0 : -1}
              aria-label={name+', '+views(value)} aria-pressed={selected===code}
              className={current===code ? 'is-current' : ''}
              fill={value ? 'color-mix(in srgb, var(--traffic-land) '+(32+68*Math.sqrt(value/max))+'%, var(--border))' : 'var(--border)'}
              onPointerMove={event=>{
                if(event.pointerType==='touch') return
                const rect=event.currentTarget.ownerSVGElement!.getBoundingClientRect()
                setHover({code,x:event.clientX-rect.left,y:event.clientY-rect.top})
              }}
              onPointerLeave={()=>setHover(undefined)}
              onFocus={()=>select(code)}
              onClick={()=>select(code)}
              onKeyDown={event=>{
                if(event.key==='Enter'||event.key===' '){ event.preventDefault(); select(code) }
              }}/>
          })}
        </svg>
        {hover && <div className="traffic-tip" role="tooltip" style={{left:`clamp(94px, ${hover.x}px, 100% - 94px)`,top:hover.y}}>
          <strong>{nameFor(hover.code)}</strong> · {views(entry?.views || 0)}
          {entry?.city && <div>Top city · {entry.city}</div>}
        </div>}
      </div>
      <div className="traffic-regions">
        <small>{current ? nameFor(current) : 'Countries'}</small>
        <strong>{views(entry?.views || 0)}</strong>
        {entry && <p>{entry.visitors != null && <>{entry.visitors.toLocaleString()} unique {entry.visitors===1?'tab':'tabs'} · </>}{Math.round(entry.views/total*100)}% of views</p>}
        {entry?.city && <p>Top city · {entry.city}</p>}
        {!located && <p>{total ? 'Location was unavailable for these visits.' : 'Countries light up as visits arrive.'}</p>}
        <div className="traffic-country-list">
          {countries.map(row=><button key={row.label} type="button" aria-pressed={row.label===current}
            onClick={()=>toggle(row.label)}><span>{nameFor(row.label)}</span><b>{row.views.toLocaleString()}</b></button>)}
        </div>
      </div>
    </div>
    <div className="traffic-head">
      <small>Hover or tap a country · Approximate locations</small>
      <small>Adapted from <a href="https://mapsvg.com/maps/world">MapSVG</a> via <a href="https://github.com/VictorCazanave/svg-maps">SVG Maps</a> · <a href="https://creativecommons.org/licenses/by/4.0/">CC BY 4.0</a></small>
    </div>
  </section>
}
