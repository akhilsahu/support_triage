import { useLayoutEffect, useRef, useState } from 'react'
import { useSectionEditor } from '../../appearance/preview/SectionEditorContext'
import { Maximize2, ArrowDownRight, ArrowUpRight, ChevronLeft, ChevronRight, Layers, LayoutGrid } from 'lucide-react'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import type { PublicSpace } from '../../../services/aura/types'
import type { CustomSection, SectionItem } from '../../appearance/presentation/schema'
import { ProfileEditButton } from './ProfileEditButton'
import { GalleryViewer } from './GalleryViewer'
import { openPreviewLink } from './ProfileLinks'
import './custom-sections.css'

function renderItem(item: SectionItem, space: PublicSpace, sections: CustomSection[]) {
  if (item.type === 'collection') {
    const collection = sections.find(row => row.id === item.sectionId && row.kind === 'collection' && row.visible)
    if (!collection?.items.some(entry => entry.type !== 'text' || entry.text.trim())) return null
    return <button type="button" key={item.id} className="ys-page" onClick={event => {
      const destination = event.currentTarget.closest('.aura-intro')?.querySelector<HTMLElement>(
        '[data-custom-section="' + collection.id + '"]')
      destination?.focus({ preventScroll: true })
      destination?.scrollIntoView({ block: 'start' })
    }}>
      <LayoutGrid size={20} /><span><small>Collection</small>{collection.title || 'View items'}</span>
      <ArrowDownRight size={18} aria-hidden="true" />
    </button>
  }
  if (item.type === 'text') {
    return item.text.trim() ? <p key={item.id} className="ys-text">{item.text}</p> : null
  }
  if (item.type === 'image') {
    const image = space.sectionImages?.find(entry => entry.id === item.assetId)
    if (!image) return null
    const title = item.caption.trim() || image.altText || 'Photo'
    return (
      <figure key={item.id} className="ys-photo">
        <img src={image.url} alt={image.altText || title} loading="lazy" />
        {item.caption && <figcaption>{item.caption}</figcaption>}
        <GalleryViewer src={image.url} title={title} />
      </figure>
    )
  }
  const page = item.type === 'subspace' ? space.sectionPages?.find(entry => entry.id === item.spaceId) : undefined
  const href = safeUrl(item.type === 'link' ? item.url : page?.url)
  if (!href) return null
  const title = item.type === 'link' ? item.label || new URL(href, window.location.origin).hostname : page?.title
  return (
    <a key={item.id} className="ys-page" href={href} target="_blank" rel="noopener noreferrer" onClick={openPreviewLink}>
      {page && (page.imageUrl ? <img src={page.imageUrl} alt="" loading="lazy" /> : <Layers size={20} />)}
      <span>{page && <small>{page.label}</small>}{title}</span>
      <ArrowUpRight size={18} aria-hidden="true" />
    </a>
  )
}

function PageSection({ section, space, sections }: { section: CustomSection; space: PublicSpace; sections: CustomSection[] }) {
  const [broken, setBroken] = useState<string>()
  const track = useRef<HTMLDivElement>(null)
  const editor = useSectionEditor()
  const [overflow, setOverflow] = useState(false)
  const grid = section.grid
  const selection = editor?.tableSelection
  const active = selection?.id === section.id ? selection.index : undefined
  const marker = useRef<HTMLDivElement>(null)
  useLayoutEffect(() => {
    const cell = marker.current
    const viewport = cell?.parentElement?.parentElement
    if (!cell || !viewport) return
    // Keep the selected cell in view without scrolling the surrounding page.
    viewport.scrollLeft = Math.min(cell.offsetLeft, Math.max(viewport.scrollLeft, cell.offsetLeft + cell.offsetWidth - viewport.clientWidth))
    viewport.scrollTop = Math.min(cell.offsetTop, Math.max(viewport.scrollTop, cell.offsetTop + cell.offsetHeight - viewport.clientHeight))
  }, [active, grid?.columns, grid?.rows])
  const byId = new Map(section.items.map(item => [item.id, renderItem(item, space, sections)]))
  const content = [...byId.values()].filter(Boolean)
  const example = space.ownerPreview && section.items.every(item => item.type === 'text' && !item.text.trim())
    ? editor?.sectionExamples?.[section.kind] : undefined
  const cards = example ?? content
  useLayoutEffect(() => {
    const el = track.current
    if (!el || section.layout !== 'carousel') return
    const measure = () => setOverflow(el.scrollWidth > el.clientWidth + 1)
    measure()
    const observer = new ResizeObserver(measure)
    observer.observe(el)
    return () => observer.disconnect()
  }, [section.layout, cards.length])
  if (!cards.length && !editor) return null
  const edit = <ProfileEditButton mode="section" sectionId={section.id} label={'Edit ' + (section.title || 'section')} />
  // A short, single-photo story can share one surface. Keep grids, links and long copy intact.
  const photo = section.items.find(item => item.type === 'image')
  const copy = section.items.flatMap(item => item.type === 'text' && item.text.trim() ? [item.text] : [])
  const image = photo && space.sectionImages?.find(asset => asset.id === photo.assetId)
  if (space.presentationConfig?.chatStyle === 'profile2' && !space.isSubspace && !grid && photo && image &&
    image.url !== broken && section.items.every(item => item.type === 'text' || item.id === photo.id) &&
    copy.length <= 1 && [section.title, section.description, photo.caption, ...copy].join('').length <= 290) {
    const caption = photo.caption || image.altText || section.title || 'Photo'
    return <section className="ys-section ys-story" data-custom-section={section.id} tabIndex={-1} aria-label={section.title || section.kind}>
      <img src={image.url} alt={image.altText || caption} loading="lazy" onError={() => setBroken(image.url)}
        onLoad={e => { if (Math.min(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight) < 180) setBroken(image.url) }} />
      <div className="ys-story-copy">
        {photo.caption && <small>{photo.caption}</small>}
        {section.title && <h2>{section.title}</h2>}
        {section.description && <p>{section.description}</p>}
        {copy.map(text => <p key={text}>{text}</p>)}
      </div>
      <span aria-hidden="true"><Maximize2 size={16} /></span>
      <GalleryViewer src={image.url} title={caption} />
      {edit}
    </section>
  }
  const scroll = (direction: number) => {
    const el = track.current
    if (el) el.scrollBy({ left: direction * ((el.firstElementChild?.clientWidth || 0) + 12) })
  }
  return (
    <section className="ys-section" data-custom-section={section.id} tabIndex={-1} aria-label={section.title || section.kind}>
      <div className="ys-heading">
        <h2>{section.title}</h2>
        {edit}
        {section.layout === 'carousel' && overflow && <div>
          <button type="button" aria-label="Previous item" onClick={() => scroll(-1)}><ChevronLeft size={17} /></button>
          <button type="button" aria-label="Next item" onClick={() => scroll(1)}><ChevronRight size={17} /></button>
        </div>}
      </div>
      {section.description && <p className="ys-description">{section.description}</p>}
      {example && <p className="ys-example">Layout example only · Add your own content to publish.</p>}
      {grid ? <div className="ys-table-scroll" role="region" aria-label={section.title || 'Table'} tabIndex={0}>
        <div className="ys-table" style={{
          gridTemplateColumns: 'repeat(' + grid.columns + ',minmax(104px,1fr))',
          gridTemplateRows: 'repeat(' + grid.rows + ',minmax(60px,auto))',
        }}>
          {/* Draw dividers by axis so a sparse table needs no placeholder per empty cell. */}
          {Array.from({ length: grid.columns - 1 }, (_, i) =>
            <i key={i} aria-hidden="true" className="ys-column-line" style={{ gridColumn: i + 1, gridRow: '1 / -1' }} />)}
          {Array.from({ length: grid.rows - 1 }, (_, i) =>
            <i key={i} aria-hidden="true" style={{ gridRow: i + 1, gridColumn: '1 / -1' }} />)}
          {active !== undefined && active < grid.columns * grid.rows && <div ref={marker} aria-hidden="true"
            className="ys-table-selection" style={{
              gridColumn: active % grid.columns + 1, gridRow: Math.floor(active / grid.columns) + 1,
            }} />}
          {Object.entries(grid.cells).map(([key, id]) => {
            const index = Number(key)
            const card = byId.get(id)
            return card && <div className="ys-table-cell" key={id} style={{
              gridColumn: index % grid.columns + 1, gridRow: Math.floor(index / grid.columns) + 1,
            }}>{card}</div>
          })}
        </div>
      </div> : cards.length > 0 ? <div ref={track} className="ys-items" data-layout={section.layout}>{cards}</div>
        : <p className="ys-empty">Add content to show this section on your page.</p>}
    </section>
  )
}

export function CustomSections({ sections, space }: { sections?: CustomSection[]; space: PublicSpace }) {
  return sections?.map(section => section.visible ? <PageSection key={section.id} section={section} space={space} sections={sections} /> : null) ?? null
}
