import { useEffect, useId, useState } from 'react'
import { Check, RotateCcw } from 'lucide-react'
import type { SpacePresentationConfig } from '../../presentation/schema'
import { canvasBaseColor, presentationAccent } from '../../presentation/themeTokens'

const palettes = [
  ['Dusk', '#202137', '#AD9CFF'],
  ['Lagoon', '#E7F4F2', '#418F9B'],
  ['Clay', '#F9EFE7', '#C16C52'],
  ['Orchid', '#F6EEFF', '#AD59EF'],
  ['Citrus', '#FFFBE1', '#FFAD00'],
  ['Midnight', '#071A29', '#08B6D1'],
] as const

const strengths = [['none', 'Off'], ['very_low', 'Soft'], ['low', 'Vivid']] as const
const patterns = [['plain', 'Plain'], ['dots', 'Dots'], ['grid', 'Grid'], ['lines', 'Lines']] as const

function ColorField({ label, color, onChange }: { label: string; color: string; onChange: (hex: string) => void }) {
  const [entry, setEntry] = useState<string>()
  const errorId = useId()
  useEffect(() => setEntry(undefined), [color])
  const invalid = entry != null && !/^#?[0-9a-f]{6}$/i.test(entry)
  const commit = () => {
    if (!entry || invalid) return
    const hex = '#' + entry.replace(/^#/, '').toUpperCase()
    if (hex !== color.toUpperCase()) onChange(hex)
    setEntry(undefined)
  }
  return (
    <div className="studio-color-field">
      <span>{label}</span>
      <div>
        <input type="color" aria-label={`Choose ${label.toLowerCase()} color`} value={color}
          onChange={event => { setEntry(undefined); onChange(event.target.value.toUpperCase()) }} />
        <input type="text" spellCheck={false} autoComplete="off" aria-label={`${label} hex color`}
          value={entry ?? color.toUpperCase()} maxLength={7} aria-invalid={invalid}
          aria-describedby={invalid ? errorId : undefined}
          onChange={event => setEntry(event.target.value)} onFocus={event => event.target.select()}
          onBlur={commit} onKeyDown={event => {
            if (event.key === 'Enter') { event.preventDefault(); commit() }
            if (event.key === 'Escape') setEntry(undefined)
          }} />
      </div>
      {invalid && <small id={errorId}>Use 6 hex digits</small>}
    </div>
  )
}

export function StudioCanvasStyle({ config, onChange }: {
  config: SpacePresentationConfig
  onChange: (next: SpacePresentationConfig) => void
}) {
  const base = canvasBaseColor(config)
  const glow = config.haloColor || presentationAccent(config).solid
  const pattern = config.canvasPattern ?? 'plain'
  const custom = !!config.backgroundColor || !!config.haloColor || pattern !== 'plain' || config.networkIntensity !== 'very_low'
  const commit = (change: Partial<SpacePresentationConfig>) => onChange({ ...config, ...change })

  return (
    <section className="appearance-inspector-section studio-canvas-style" aria-label="Canvas style">
      <div className="studio-style-heading">
        <h2>Canvas & glow</h2>
        <button type="button" aria-label="Reset canvas and glow" disabled={!custom} onClick={() => commit({
          backgroundColor: null, haloColor: null, canvasPattern: 'plain', networkIntensity: 'very_low',
        })}><RotateCcw size={13} /> Reset</button>
      </div>
      <div className="studio-palettes" role="group" aria-label="Color presets">
        {palettes.map(([name, backgroundColor, haloColor]) => {
          const active = config.backgroundColor?.toUpperCase() === backgroundColor && config.haloColor?.toUpperCase() === haloColor
          return <button key={name} type="button" aria-pressed={active}
            onClick={() => commit({ backgroundColor, haloColor, networkIntensity: 'low' })}>
            <span className="studio-sky" style={{ backgroundColor, color: haloColor }} aria-hidden="true">
              <i /><i />{active && <Check size={15} strokeWidth={3} />}
            </span>
            {name}
          </button>
        })}
      </div>
      <div className="studio-color-fields">
        <ColorField label="Canvas" color={base} onChange={backgroundColor => commit({ backgroundColor })} />
        <ColorField label="Glow" color={glow} onChange={haloColor => commit({
          haloColor, networkIntensity: config.networkIntensity === 'none' ? 'low' : config.networkIntensity,
        })} />
      </div>
      <fieldset>
        <legend>Glow intensity</legend>
        <div className="studio-strength">
          {strengths.map(([networkIntensity, label]) => <button type="button" key={networkIntensity}
            aria-pressed={config.networkIntensity === networkIntensity}
            onClick={() => commit({ networkIntensity, ...(networkIntensity === 'none' ? {} : { haloColor: glow }) })}>
            {label}
          </button>)}
        </div>
      </fieldset>
      <fieldset>
        <legend>Texture</legend>
        <div className="studio-textures">
          {patterns.map(([value, label]) => <button type="button" key={value}
            aria-pressed={pattern === value} onClick={() => commit({ canvasPattern: value })}>
            <span data-canvas-pattern={value} aria-hidden="true" />
            {label}
          </button>)}
        </div>
      </fieldset>
    </section>
  )
}
