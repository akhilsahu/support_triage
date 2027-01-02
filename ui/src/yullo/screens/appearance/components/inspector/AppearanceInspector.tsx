import { ProductManager } from '../../../../forms/products/ProductManager'
import { SectionBuilder } from './SectionBuilder'
import { StudioNavigation, type StudioPanel } from './StudioNavigation'
import type { PreviewTarget } from '../../preview/SubspaceSample'
import { ChatStylePicker } from './ChatStylePicker'
import { StudioCanvasStyle } from './StudioCanvasStyle'
import { StudioSubspaces } from './StudioSubspaces'
import { SpaceQA } from '../../../../components/qa/SpaceQA'
import { YulloButton } from '../../../../components/core/YulloButton'
import { BookingLinks } from '../../../../forms/BookingLinks'
import { motion } from 'motion/react'
import { ChevronDown, ChevronUp, RefreshCw } from 'lucide-react'
import type { AppearanceAsset, AppearanceCandidate, AppearanceSpaceSummary } from '../../../../api/appearance'
import type { SpacePurpose } from '../../presentation/presets'
import type { SpacePresentationConfig } from '../../presentation/schema'
import { ReaderSettings } from './ReaderSettings'
import type { PublicSpace } from '../../../../services/aura/types'
import { AccentPicker } from './AccentPicker'
import { AssetManager } from './AssetManager'
import { BackgroundPicker } from './BackgroundPicker'
import { LandingEmphasisPicker } from './LandingEmphasisPicker'
import { ThemePresetPicker } from './ThemePresetPicker'
import { ContentLayoutPicker } from './ContentLayoutPicker'
import { AppearanceAuraDesigner } from '../aura/AppearanceAuraDesigner'
import { PreviewDirection } from '../../preview/PreviewDirection'
import type { AppearancePreviewContent, PreviewSectionType } from '../../preview/types'

function Section({ title, children }: { title: string; children: React.ReactNode }) {
  return <section className="appearance-inspector-section"><h2>{title}</h2>{children}</section>
}

import { useState } from 'react'

const editablePreviewTypes: PreviewSectionType[] = ['services', 'portfolio', 'products', 'location', 'featured']

type CardAction = (type: PreviewSectionType, key: string, action: -1 | 1 | 'remove') => void

function SectionRow({ onCardAction, section, index, config, update, moveSection, previewContent, hasDraft, generating, applying, onBuild, onApply, onDiscard, onReviewDraft }: {
  onCardAction: CardAction; section: any; index: number; config: any; update: any; moveSection: any; previewContent?: AppearancePreviewContent;
  hasDraft: boolean; generating: boolean; applying: boolean; exampleVisible: boolean;
  onToggleExample: () => void; onBuild: () => void; onApply: () => void; onDiscard: () => void; onReviewDraft: () => void;
}) {
  const [expanded, setExpanded] = useState(false)
  const previewSection = previewContent?.sections.find((s: any) => s.type === section.type)
  const items = (previewSection?.items || []).filter((i: any) => i.source !== 'example')
  const catalog = config.chatStyle === "products" && section.type === "products"
  const hasData = !catalog && items.length > 0
  const editable = !catalog && editablePreviewTypes.includes(section.type as PreviewSectionType)

  return (
    <div className="appearance-section-container">
      <div className="appearance-section-row" style={{ display: 'grid', gridTemplateColumns: 'auto minmax(0,1fr) auto', gap: '8px', alignItems: 'center' }}>
        {hasData ? (
          <div role="button" tabIndex={0} onClick={() => setExpanded(!expanded)} onKeyDown={(e) => e.key === 'Enter' && setExpanded(!expanded)} aria-label={`Edit cards in ${section.type}`} style={{ color: 'var(--text-secondary)', cursor: 'pointer', display: 'flex', alignItems: 'center', padding: '4px' }}>
            {expanded ? <ChevronUp size={15} /> : <ChevronDown size={15} />}
          </div>
        ) : (
          <div style={{ width: 23 }} />
        )}
        <YulloButton variant="outline" size="sm" type="button" aria-pressed={section.visible} onClick={() => update('sections', config.sections.map((item: any) => item.type === section.type ? { ...item, visible: !item.visible } : item))}>
          <span>{section.type.replace(/_/g, ' ')}</span><i />
        </YulloButton>
        <span className="appearance-order-actions">
          {editable && section.visible && (
            <YulloButton variant="outline" size="sm"
              type="button"
              className="appearance-section-pull-btn"
              onClick={onBuild}
              disabled={generating}
              title={`Pull data for ${section.type}`}
              aria-label={`Pull data for ${section.type}`}
            >
              <RefreshCw size={13} />
            </YulloButton>
          )}
          <YulloButton variant="outline" size="sm" type="button" onClick={() => moveSection(index, -1)} disabled={index === 0} aria-label={`Move ${section.type} up`}><ChevronUp size={15} /></YulloButton>
          <YulloButton variant="outline" size="sm" type="button" onClick={() => moveSection(index, 1)} disabled={index === config.sections.length - 1} aria-label={`Move ${section.type} down`}><ChevronDown size={15} /></YulloButton>
        </span>
      </div>
      {expanded && hasData && (
        <div className="appearance-section-data" style={{ padding: '0 12px 12px', fontSize: '12px', color: 'var(--text-secondary)' }}>
          <label className="mb-3 flex items-center gap-2"><input type="checkbox"
            checked={Boolean(config.keepSections?.includes(section.type))}
            onChange={event => update('keepSections', event.target.checked ? [...(config.keepSections || []), section.type] : config.keepSections.filter((v: string) => v !== section.type))} />
            Keep these cards on rebuild</label>
          {items.map((item: any, position: number) => (
            <div key={item.key} className="mb-2 flex items-center gap-1">
              <span className="min-w-0 flex-1">{item.title}</span>
              <button type="button" disabled={position === 0} aria-label={`Move ${item.title} earlier`} onClick={() => onCardAction(section.type, item.key, -1)}><ChevronUp size={16} /></button>
              <button type="button" disabled={position === items.length - 1} aria-label={`Move ${item.title} later`} onClick={() => onCardAction(section.type, item.key, 1)}><ChevronDown size={16} /></button>
              {items.length > 1 && <button type="button" className="underline" aria-label={`Remove ${item.title} from section`} onClick={() => onCardAction(section.type, item.key, 'remove')}>Remove</button>}
            </div>
          ))}
        </div>
      )}
      {editable && section.visible && hasDraft && (
        <div className="appearance-section-controls">
          <YulloButton variant="outline" size="sm" type="button" onClick={onReviewDraft || onBuild}>Review pulled data</YulloButton>
          <YulloButton variant="primary" size="sm" type="button" className="is-primary" onClick={onApply} disabled={applying}>{applying ? 'Adding…' : 'Add to section'}</YulloButton>
          <YulloButton variant="outline" size="sm" type="button" onClick={onDiscard} disabled={applying}>Cancel</YulloButton>
        </div>
      )}
    </div>
  )
}

function Group({ title, children, open = false }: { title: string; children: React.ReactNode; open?: boolean }) {
  return <details className="appearance-inspector-group" open={open}><summary>{title}<ChevronDown size={16} /></summary><div className="appearance-inspector-group-body">{children}</div></details>
}

export function AppearanceInspector({ 
  studioSpace, onPreview, onLocate, onTableSelection, onSectionUpload, spaceId, purpose, config, films = [], readerResources = [], assets, coverUrl, isSubspace, assetUploading, assetError, assetNotice,
  previewStatus, previewGenerating, previewGroundedCount, previewLastUpdate, previewExplanation, previewContent, onPreviewRebuild,
  previewDraftType, previewDraftTypes, previewApplying, exampleSections, onToggleExample, onBuildSection, onApplySection, onDiscardSection, onReviewDraftSection,
  onChange: applyConfig, onCardAction, onAuraApply, onUpload, onRemoveAsset, onAssetAltText, onOpenAssetPicker
}: { 
  onTableSelection: (cell?: { id: string; index: number }) => void
  onLocate: (id: string, open: boolean, cover?: boolean) => void
  onSectionUpload: (files: File[]) => Promise<AppearanceAsset[]>
  studioSpace?: AppearanceSpaceSummary; onPreview: (target: PreviewTarget, example?: boolean) => void;
  readerResources?: PublicSpace['readerResources']; films?: { id: string; title: string }[]; spaceId: string; purpose: SpacePurpose; config: SpacePresentationConfig; assets: AppearanceAsset[]; coverUrl?: string | null; isSubspace?: boolean; assetUploading?: boolean; assetError?: string; assetNotice?: string;
  previewStatus: 'idle' | 'ready' | 'insufficient_context' | 'unavailable'; previewGenerating: boolean; previewGroundedCount: number; previewLastUpdate: number; previewExplanation?: string; previewContent?: AppearancePreviewContent; onPreviewRebuild: () => void;
  previewDraftType?: PreviewSectionType; previewDraftTypes?: PreviewSectionType[]; previewApplying: boolean; exampleSections: PreviewSectionType[]; onToggleExample: (type: PreviewSectionType) => void; onBuildSection: (type: PreviewSectionType) => void; onApplySection: (type?: PreviewSectionType) => void; onDiscardSection: (type?: PreviewSectionType) => void; onReviewDraftSection?: (type: PreviewSectionType) => void;
  onCardAction: CardAction; onChange: (next: SpacePresentationConfig) => void; onAuraApply: (candidate: AppearanceCandidate) => void; onUpload: (files: File[]) => void; onRemoveAsset: (asset: AppearanceAsset) => void; onAssetAltText: (asset: AppearanceAsset, altText: string) => void;
  onOpenAssetPicker?: () => void
}) {
  const [panel, setPanel] = useState<StudioPanel>('Design')
  const onChange = (next: SpacePresentationConfig) => applyConfig({ ...next, keepDesign: true })
  const update = <K extends keyof SpacePresentationConfig>(key: K, value: SpacePresentationConfig[K]) => (key === 'keepSections' ? applyConfig : onChange)({ ...config, [key]: value })
  const moveSection = (index: number, direction: -1 | 1) => {
    const target = index + direction
    if (target < 0 || target >= config.sections.length) return
    const sections = [...config.sections]
    ;[sections[index], sections[target]] = [sections[target], sections[index]]
    onChange({ ...config, sections, manualSectionOrder: true })
  }
  const artworkSource = (<>
          <label className="appearance-field-label block mb-2">Artwork for design rebuilds
            <select className="block w-full" value={config.artworkSource || 'auto'} onChange={event => applyConfig({ ...config, artworkSource: event.target.value as SpacePresentationConfig['artworkSource'], keepDesign: false })}>
              <option value="auto">Automatic</option><option value="instagram">Instagram posts</option><option value="uploads">Uploaded artwork</option><option value="links">Other linked artwork</option><option value="none">Space details only</option>
            </select></label>
          {purpose === 'creator' && <p className="mb-2 text-xs text-[var(--text-secondary)]">Rebuild to match your artwork. For an Instagram look, add public post links in Knowledge or upload an image of your grid in Assets.</p>}
  </>)
  const draftTypes = previewDraftTypes || (previewDraftType ? [previewDraftType] : [])
  return (
    <motion.aside className="appearance-inspector" initial={{ opacity: 0 }} animate={{ opacity: 1 }} transition={{ duration: .18 }}>
      {studioSpace && <StudioNavigation value={panel} onChange={setPanel} />}
      <div className="appearance-inspector-inner">
        {studioSpace && panel === 'Subspaces' && (
          <StudioSubspaces space={studioSpace} config={config} onChange={onChange} onPreview={onPreview} />
        )}
        <div className="inspector-panel" hidden={!!studioSpace && panel !== 'Aura'}>
        <PreviewDirection status={previewStatus} isGenerating={previewGenerating} groundedCount={previewGroundedCount} lastUpdate={previewLastUpdate} explanation={previewExplanation} onRebuild={onPreviewRebuild} />
        <div className="appearance-inspector-section">
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={!!config.keepDesign} aria-describedby="appearance-keep-design-help"
              onChange={event => applyConfig({ ...config, keepDesign: event.target.checked })} />
            Keep current colors and layout
          </label>
          <p id="appearance-keep-design-help" className="mt-1 text-xs text-[var(--text-secondary)]">
            Rebuild can refresh page content while keeping your colors, cover, and section order. Turn this off to let AI suggest a new look.
          </p>
        </div>
        {studioSpace && <Section title="Rebuild source">{artworkSource}</Section>}
        <Section title="Aura replies">
          <label className="appearance-field-label block">Reply style
            <select className="block w-full" value={config.replyStyle || 'default'}
              onChange={event => update('replyStyle', event.target.value as SpacePresentationConfig['replyStyle'])}>
              <option value="default">Clear and helpful</option>
              <option value="concise">Concise</option>
              <option value="detailed">Detailed</option>
              <option value="friendly">Friendly</option>
            </select>
          </label>
          <p className="mt-2 text-xs text-[var(--text-secondary)]">Save appearance to apply this style to new replies.</p>
        </Section>
        </div>
        <div className="inspector-panel" hidden={!!studioSpace && panel !== 'Content'}>
        {studioSpace && config.chatStyle === 'products' && <ProductManager key={spaceId} spaceId={spaceId}
          live={studioSpace.status === 'live'} assets={assets} uploading={assetUploading} onUpload={onSectionUpload}
          enabled={config.sections.some(s => s.type === 'products' && s.visible)}
          show={() => update('sections', config.sections.map(s => s.type === 'products' ? {...s, visible:true} : s))} />}
        {studioSpace && <SectionBuilder space={studioSpace} config={config} assets={assets} onChange={onChange}
          onLocate={onLocate} onTableSelection={panel === 'Content' ? onTableSelection : undefined} onUpload={onSectionUpload} uploading={assetUploading} />}
        <Section title="Document and photo reader">
          <ReaderSettings value={config.reader} resources={readerResources} assets={assets} onChange={value => applyConfig({ ...config, reader: value })} />
        </Section>
        </div>
        <div className="inspector-panel" hidden={!!studioSpace && panel !== 'Design'}>
        {studioSpace && <ChatStylePicker isSubspace={isSubspace} hasBooking={!!studioSpace.bookingLinks?.length} config={config} onChange={onChange} onCover={onOpenAssetPicker}
          onPreview={() => onPreview('Chat', true)} />}
        {studioSpace && config.chatStyle === 'products' && <button type="button" className="studio-chat-palette"
          onClick={e => { setPanel('Content'); e.currentTarget.closest('aside')?.scrollTo({top:0}) }}>Manage products →</button>}
        <Section title="Theme"><ThemePresetPicker purpose={purpose} value={config.themePreset} onChange={(value) => update('themePreset', value)} /></Section>
        {studioSpace && <StudioCanvasStyle config={config} onChange={onChange} />}
        <Section title="Content layout"><ContentLayoutPicker value={config.contentLayout || 'center'} onChange={(value) => update('contentLayout', value)} /></Section>
        <Section title="Landing emphasis"><LandingEmphasisPicker purpose={purpose} value={config.landingEmphasis} onChange={(value) => update('landingEmphasis', value)} /></Section>
        <Section title="Accent"><AccentPicker value={config.accent} customColor={config.accentColor} onChange={(value) => onChange({ ...config, accent: value, accentColor: null })} onCustomColor={value => update('accentColor', value)} /></Section>
        <Section title="Background"><BackgroundPicker value={config.backgroundTreatment} imageEnabled={Boolean(config.hero.assetId) || Boolean(coverUrl)} imageLabel={isSubspace ? 'Artwork tint' : undefined} onChange={(value) => onChange({ ...config, backgroundTreatment: value, backgroundColor: null })} /></Section>
        {!studioSpace && <Section title="Canvas and halo">
          {artworkSource}
          <div className="flex flex-wrap gap-2">
            {([['Dusk', '#202137', '#AD9CFF'], ['Lagoon', '#E7F4F2', '#418F9B'], ['Clay', '#F9EFE7', '#C16C52']] as const).map(([name, canvas, halo]) =>
              <button type="button" key={name} aria-pressed={config.backgroundColor === canvas && config.haloColor === halo}
                onClick={() => onChange({ ...config, backgroundColor: canvas, haloColor: halo, networkIntensity: 'low' })}
                className="rounded-md border px-2 py-1 text-xs" style={{ background: canvas, color: name === 'Dusk' ? '#FFFFFF' : '#24262A', borderColor: halo }}>{name}</button>)}
          </div>
          {([['backgroundColor', 'Canvas color'], ['haloColor', 'Halo color']] as const).map(([key, label]) =>
            <label key={key} className="mt-2 flex items-center gap-2 text-sm">
              <input type="color" value={config[key] || (key === 'haloColor' ? config.accentColor || '#FFFC00' : config.backgroundTreatment === 'dark' ? '#11151C' : '#F6F7F8')}
                onChange={event => onChange({ ...config, [key]: event.target.value, ...(key === 'haloColor' && config.networkIntensity === 'none' ? {networkIntensity: 'low'} : {}) })} />{label}
            </label>)}
          {(config.haloColor || config.backgroundColor) && <button type="button" className="mt-2 text-xs underline" onClick={() => applyConfig({...config, haloColor: null, backgroundColor: null})}>Use theme colors</button>}
        </Section>}
        </div>
        <div className="inspector-panel" hidden={!!studioSpace && panel !== 'Content'}>
        {!!films.length && <Section title="Portfolio films">
          <label className="flex items-center gap-2 text-sm"><input type="checkbox" checked={config.galleryVideoIds == null}
            onChange={event => update('galleryVideoIds', event.target.checked ? null : [...(previewContent?.sections.find(s => s.type === 'portfolio')?.galleryVideoIds ?? films.map(f => f.id))])} />Choose automatically</label>
          {config.galleryVideoIds != null && films.map(film => <label key={film.id} className="mt-2 flex items-center gap-2 text-sm"><input type="checkbox" checked={config.galleryVideoIds?.includes(film.id)} onChange={event => update('galleryVideoIds', event.target.checked ? [...(config.galleryVideoIds || []), film.id] : config.galleryVideoIds?.filter(id => id !== film.id))} />{film.title}</label>)}
        </Section>}
        {isSubspace && <Section title="Booking button"><p className="mb-2 text-xs leading-relaxed text-[var(--text-secondary)]">Enable a booking link for visitors to show its button on this page.</p><BookingLinks spaceId={spaceId} spaceName="this page" itemLabel="item" compact /></Section>}
        <Group title="Content and order" open>
        {!studioSpace && !isSubspace && <Section title="Dynamic section">
          <label className="flex min-h-11 cursor-pointer items-center justify-between gap-3 text-sm font-semibold">
            Recent posts
            <input type="checkbox" role="switch" className="h-5 w-5 accent-[var(--accent)]"
              checked={!!config.dynamicPosts} onChange={event => update('dynamicPosts', event.target.checked)} />
          </label>
          <p className="text-xs leading-relaxed text-[var(--text-secondary)]">Show the latest 10 published posts automatically. Hidden until your first post goes live.</p>
        </Section>}
        <Section title="Public Q&A"><SpaceQA spaceId={spaceId} view="settings" /></Section>
        <Section title="Visitor reviews">
          <label className="flex min-h-11 cursor-pointer items-center justify-between gap-3 text-sm font-semibold">
            Show and accept reviews
            <input type="checkbox" role="switch" className="h-5 w-5 accent-[var(--accent)]"
              checked={!!config.reviewsEnabled} onChange={event => update('reviewsEnabled', event.target.checked)} />
          </label>
          <p className="text-xs leading-relaxed text-[var(--text-secondary)]">Signed-in visitors can post public ratings and comments. Manage replies and reports in Conversations. Turning this off hides existing reviews.</p>
        </Section>
        <Section title="Opening sections">
          <div className="appearance-section-list">
            {config.sections.map((section, index) => isSubspace && section.type === 'upcoming_events' ? null : (
              <SectionRow 
                key={section.type}
                onCardAction={onCardAction}
                section={section}
                index={index}
                config={config}
                update={update}
                moveSection={moveSection}
                previewContent={previewContent}
                hasDraft={draftTypes.includes(section.type as PreviewSectionType)}
                generating={previewGenerating}
                applying={previewApplying}
                exampleVisible={exampleSections.includes(section.type as PreviewSectionType)}
                onToggleExample={() => onToggleExample(section.type as PreviewSectionType)}
                onBuild={() => onBuildSection(section.type as PreviewSectionType)}
                onApply={() => onApplySection(section.type as PreviewSectionType)}
                onDiscard={() => onDiscardSection(section.type as PreviewSectionType)}
                onReviewDraft={() => onReviewDraftSection?.(section.type as PreviewSectionType)}
              />
            ))}
          </div>
        </Section>
        </Group>
        <Group title="Images and layout" open={!!studioSpace}>
        <Section title="Assets"><AssetManager assets={assets} coverUrl={isSubspace ? coverUrl : undefined} imageVisible={config.hero.visible !== false} onUseCover={() => onChange({ ...config, hero: { ...config.hero, assetId: null, visible: true } })} selectedId={config.hero.assetId} uploading={assetUploading} error={assetError} notice={assetNotice} onUpload={onUpload} onSelect={(asset) => onChange({ ...config, hero: { ...config.hero, assetId: asset ? asset.id : null, visible: Boolean(asset) }, backgroundTreatment: config.backgroundTreatment === 'image' && !asset ? 'soft' : config.backgroundTreatment })} onRemove={onRemoveAsset} onAltText={onAssetAltText} onOpenPicker={onOpenAssetPicker} /></Section>
        {(config.chatStyle !== 'profile2' || isSubspace) && (config.hero.assetId || coverUrl) && <Section title="Opening image"><div className="appearance-choice-row" role="radiogroup" aria-label="Opening image layout">{(isSubspace ? ['centered', 'image_left', 'image_right'] as const : ['centered', 'image_left', 'image_right', 'image_background'] as const).map((value) => <button type="button" key={value} role="radio" aria-checked={config.hero.layout === value || (isSubspace && value === 'centered' && config.hero.layout === 'image_background')} onClick={() => onChange({ ...config, hero: { ...config.hero, layout: value } })}>{isSubspace ? ({ centered: 'Artwork above', image_left: 'Artwork left', image_right: 'Artwork right', image_background: 'Artwork tint' })[value] : value.replace(/_/g, ' ')}</button>)}</div></Section>}
        </Group>
        </div>
        <div className="inspector-panel" hidden={!!studioSpace && panel !== 'Design'}>
        <Group title="Advanced">
        <Section title="Layout details">
          <label className="appearance-field-label block mb-3">Heading font
            <select className="block w-full" value={config.headingFont || 'theme'} onChange={event => update('headingFont', event.target.value as SpacePresentationConfig['headingFont'])}>
              <option value="theme">Theme default</option><option value="sans">Sans serif</option><option value="serif">Serif</option><option value="mono">Monospace</option>
            </select></label>
          <label className="appearance-field-label block mb-3">Card corners
            <select className="block w-full" value={config.cardCorners || 'theme'} onChange={event => update('cardCorners', event.target.value as SpacePresentationConfig['cardCorners'])}>
              <option value="theme">Theme default</option><option value="square">Square</option><option value="soft">Soft</option><option value="round">Rounded</option>
            </select></label>
          <label className="appearance-field-label block mb-3">Portfolio layout
            <select className="block w-full" value={config.galleryLayout || 'collage'} onChange={event => update('galleryLayout', event.target.value as SpacePresentationConfig['galleryLayout'])}>
              <option value="collage">Featured collage</option><option value="pairs">Two equal columns</option><option value="stack">Single column</option>
            </select></label>
          <p className="appearance-field-label">Visual density</p><div className="appearance-choice-row mb-4" role="radiogroup" aria-label="Visual density">{(['minimal', 'balanced', 'expressive'] as const).map((value) => <button type="button" key={value} role="radio" aria-checked={config.visualDensity === value} onClick={() => update('visualDensity', value)}>{value}</button>)}</div>
          {!studioSpace && <><p className="appearance-field-label">Network field</p><div className="appearance-choice-row" role="radiogroup" aria-label="Network intensity">{(['none', 'very_low', 'low'] as const).map((value) => <button type="button" key={value} role="radio" aria-checked={config.networkIntensity === value} onClick={() => update('networkIntensity', value)}>{value.replace(/_/g, ' ')}</button>)}</div></>}
        </Section>
        </Group>
        </div>
        <div className="inspector-panel" hidden={!!studioSpace && panel !== 'Aura'}>
        <section className="appearance-inspector-section appearance-aura-section"><h2>Aura designer</h2><AppearanceAuraDesigner spaceId={spaceId} config={config} onApply={onAuraApply} /></section>
        </div>
      </div>
    </motion.aside>
  )
}
