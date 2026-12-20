import { PURPOSE_PRESETS, labelize, type SpacePurpose } from '../../presentation/presets'
import type { SpacePresentationConfig } from '../../presentation/schema'

import { useState } from 'react'

export function ThemePresetPicker({ purpose, value, onChange }: { purpose: SpacePurpose; value: SpacePresentationConfig['themePreset']; onChange: (value: SpacePresentationConfig['themePreset']) => void }) {
  const [expanded, setExpanded] = useState(false)
  const recommended = PURPOSE_PRESETS[purpose]
  const options = new Set([...recommended, value, ...(expanded ? Object.values(PURPOSE_PRESETS).flat() : [])])
  return (<>
    <div className="appearance-preset-grid" role="radiogroup" aria-label="Theme preset">
      {[...options].map((preset) => (
        <button key={preset} role="radio" aria-checked={value === preset} className="appearance-preset" onClick={() => onChange(preset)}>
          <span className={`appearance-preset-mini preset-${preset}`} aria-hidden="true"><i /><b /><em /></span>
          <span>{labelize(preset)}</span>
          {value === preset && <span className="appearance-selected-dot" aria-hidden="true" />}
        </button>
      ))}
    </div>
    <button type="button" className="mt-2 text-xs underline" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>{expanded ? 'Show fewer themes' : 'Show all themes'}</button>
    </>)
}
