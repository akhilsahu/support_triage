import type { PreviewTarget } from '../preview/SubspaceSample'
import { useEffect, useState } from 'react'
import { ArrowLeft, Eye, Loader2, Maximize2, Minimize2, Minus, PencilLine, Plus } from 'lucide-react'
import type { AppearanceAsset, AppearanceSpaceSummary } from '../../../api/appearance'
import type { SpacePresentationConfig } from '../presentation/schema'
import { DeviceSwitcher, type PreviewDevice } from './DeviceSwitcher'
import { SectionEditorContext, useSectionEditor } from '../preview/SectionEditorContext'
import { PublicLinkPreview } from './PublicLinkPreview'
import { AppearancePreviewContent } from '../preview/types'

export function AppearanceCanvas({
  studio, sample, closeSample, space, config, assets, device, onDeviceChange, previewContent, isGenerating
}: {
  studio?: boolean
  sample?: PreviewTarget
  closeSample: () => void
  space: AppearanceSpaceSummary
  config: SpacePresentationConfig
  assets: AppearanceAsset[]
  device: PreviewDevice
  onDeviceChange: (device: PreviewDevice) => void
  previewContent?: AppearancePreviewContent
  isGenerating?: boolean
}) {
  const editor = useSectionEditor()
  const [hideTools, setHideTools] = useState(false)
  const [zoom, setZoom] = useState(1)
  const [expanded, setExpanded] = useState(false)
  useEffect(() => {
    if (!expanded) return
    const compact = window.matchMedia('(max-width: 899px)')
    const exit = () => setExpanded(false)
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !event.defaultPrevented) exit()
    }
    compact.addEventListener('change', exit)
    window.addEventListener('keydown', onKey)
    return () => {
      compact.removeEventListener('change', exit)
      window.removeEventListener('keydown', onKey)
    }
  }, [expanded])
  return (
    <section className="appearance-canvas" data-expanded={expanded || undefined} aria-label="Live Yullo Link preview">
      <div className="appearance-canvas-bar">
        {sample ? (
          <button type="button" className="studio-tools" onClick={closeSample}>
            <ArrowLeft size={16} /> Back to page
          </button>
        ) : studio ? (
          <button type="button" className="studio-tools" aria-pressed={hideTools}
            onClick={() => setHideTools(value => !value)}>
            {hideTools ? <PencilLine size={16} /> : <Eye size={16} />}
            {hideTools ? 'Show tools' : 'Hide tools'}
          </button>
        ) : <span>Live preview</span>}
        <div className="appearance-preview-controls">
          <div className="appearance-preview-zoom" role="group" aria-label="Preview zoom relative to fit">
            <button type="button" aria-label="Zoom out preview" disabled={zoom <= 0.5} onClick={() => setZoom(value => Math.max(0.5, value - 0.25))}><Minus size={15} /></button>
            <output aria-live="polite" aria-label="Preview zoom">{Math.round(zoom * 100)}%</output>
            <button type="button" aria-label="Zoom in preview" disabled={zoom >= 2} onClick={() => setZoom(value => Math.min(2, value + 0.25))}><Plus size={15} /></button>
            <button type="button" onClick={() => setZoom(1)} title="Fit preview to available width">Fit</button>
          </div>
          <DeviceSwitcher value={device} onChange={onDeviceChange} />
          {studio && <button type="button" className="studio-expand" aria-pressed={expanded}
            aria-label={expanded ? 'Restore editor' : 'Expand preview'}
            title={expanded ? 'Restore editor (Esc)' : 'Expand preview'}
            onClick={() => setExpanded(value => !value)}>
            {expanded ? <Minimize2 size={17} /> : <Maximize2 size={17} />}
          </button>}
        </div>
      </div>
      <div className={`appearance-preview-stage ${isGenerating ? 'is-generating' : ''}`}>
        <SectionEditorContext.Provider value={studio && hideTools ? null : editor}>
          <PublicLinkPreview studio={studio} sample={sample} space={space} config={config} assets={assets} device={device} previewContent={previewContent} zoom={zoom} />
        </SectionEditorContext.Provider>
        {isGenerating && <div className="appearance-building" role="status">
          <Loader2 size={18} aria-hidden="true" className="motion-safe:animate-spin" />
          Building your preview…
        </div>}
      </div>
      {studio && <p className="studio-caption">{sample ? 'Example' : 'Preview'} · {sample || space.displayName}</p>}
    </section>
  )
}
