import { useEffect, useRef, useState } from 'react'
import { SectionGridEditor, TableSizePicker } from './SectionGridEditor'
import { ArrowDown, ArrowLeft, ArrowUp, Check, ChevronRight, Columns3, Copy, Eye, EyeOff, Grid, GripVertical, Image as Images, Layers, LayoutGrid, Link2, Plus, Rows3, Trash2, Type, Upload, X } from 'lucide-react'
import type { AppearanceAsset, AppearanceSpaceSummary } from '../../../../api/appearance'
import { safeUrl } from '../../../../components/generative-ui/shared/safeUrl'
import { maxCustomSections, maxSectionItems, maxSheetItems, type CustomSection, type SectionGrid, type SectionItem, type SpacePresentationConfig } from '../../presentation/schema'
import './section-builder.css'

const kinds = {
  gallery: { title: 'Gallery', icon: Images, help: 'Photos & captions' },
  subspaces: { title: 'Subspaces', icon: Layers, help: 'Linked pages' },
  collection: { title: 'Collection', icon: LayoutGrid, help: 'Mix content' },
  text: { title: 'Text', icon: Type, help: 'Stories & notes' },
  custom: { title: 'Custom', icon: Grid, help: 'Insert a table with your own dimensions' },
}
const layouts = [['grid', LayoutGrid, 'Grid'], ['list', Rows3, 'List'], ['carousel', Columns3, 'Carousel']] as const
const newId = () => crypto.randomUUID()
const textItem = (): SectionItem => ({ id: newId(), type: 'text', text: '' })
const imageItem = (asset: AppearanceAsset): SectionItem => ({ id: newId(), type: 'image', assetId: asset.id, caption: '' })

function place(section: CustomSection, added: SectionItem[], start: number) {
  if (!section.grid) return { items: [...section.items, ...added].slice(0, maxSectionItems) }
  const cells = { ...section.grid.cells }
  const items = [...section.items]
  const size = section.grid.columns * section.grid.rows
  let index = start % size
  for (const item of added) {
    if (items.length >= Math.min(size, maxSheetItems)) break
    while (cells[index]) index = (index + 1) % size
    cells[index] = item.id
    items.push(item)
  }
  return { grid: { ...section.grid, cells }, items }
}

function without(section: CustomSection, remove: (item: SectionItem) => boolean) {
  const items = section.items.filter(item => !remove(item))
  if (items.length === section.items.length) return section
  const ids = new Set(items.map(item => item.id))
  const grid = section.grid
  if (!grid) return { ...section, items }
  const cells = Object.fromEntries(Object.entries(grid.cells).filter(([, id]) => ids.has(id)))
  return { ...section, items, grid: { ...grid, cells } }
}

function moved<T>(rows: T[], from: number, to: number) {
  const result = [...rows]
  result.splice(to, 0, ...result.splice(from, 1))
  return result
}

// Only the grip captures touch. Inputs and the rest of the row still scroll normally.
function MoveControls({ index, count, label, move }: {
  index: number; count: number; label: string; move: (to: number) => void
}) {
  const target = useRef<HTMLElement | null>(null)
  const clear = () => {
    target.current?.removeAttribute('data-drop')
    target.current = null
  }
  if (count < 2) return null
  return <div className="ysb-move">
    <button type="button" className="ysb-grip" aria-label={'Reorder ' + label} title="Drag or use arrow keys"
      onKeyDown={event => {
        if (event.key !== 'ArrowUp' && event.key !== 'ArrowDown') return
        event.preventDefault()
        const to = index + (event.key === 'ArrowUp' ? -1 : 1)
        if (to >= 0 && to < count) move(to)
      }}
      onPointerDown={event => {
        if (!event.isPrimary || event.button !== 0) return
        event.currentTarget.setPointerCapture(event.pointerId)
      }}
      onPointerMove={event => {
        const grip = event.currentTarget
        if (!grip.hasPointerCapture(event.pointerId)) return
        const row = grip.closest('[data-row]')
        const over = grip.ownerDocument.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLElement>('[data-row]')
        clear()
        if (over && over !== row && over.parentElement === row?.parentElement) {
          target.current = over
          over.dataset.drop = Number(over.dataset.row) < index ? 'before' : 'after'
          over.scrollIntoView({ block: 'nearest' })
        }
      }}
      onLostPointerCapture={clear} onPointerCancel={clear}
      onPointerUp={() => {
        const to = target.current?.dataset.row
        clear()
        if (to !== undefined) move(Number(to))
      }}><GripVertical size={17} /></button>
    <button type="button" aria-label={'Move ' + label + ' up'} disabled={!index} onClick={() => move(index - 1)}><ArrowUp size={14} /></button>
    <button type="button" aria-label={'Move ' + label + ' down'} disabled={index === count - 1} onClick={() => move(index + 1)}><ArrowDown size={14} /></button>
  </div>
}

function AddLink({ add }: { add: (item: SectionItem) => void }) {
  const [url, setUrl] = useState('')
  const [label, setLabel] = useState('')
  const href = safeUrl(url.trim())
  const valid = href && /^https?:\/\//i.test(href) && href.length <= 2083
  return <div className="ysb-fields">
    <input value={label} onChange={e => setLabel(e.target.value)} aria-label="Link title" placeholder="Link title" maxLength={120} />
    <input type="url" value={url} onChange={e => setUrl(e.target.value)} aria-label="Link URL" placeholder="https://" maxLength={2083} />
    {url && !valid && <small>Enter a full http or https link without credentials.</small>}
    <button type="button" className="ysb-action" disabled={!valid} onClick={() => {
      if (valid) add({ type: 'link', id: newId(), label: label.trim(), url: href })
    }}>Add link</button>
  </div>
}

interface BuilderProps {
  config: SpacePresentationConfig
  space: AppearanceSpaceSummary
  assets: AppearanceAsset[]
  onChange: (next: SpacePresentationConfig) => void
  onTableSelection?: (cell?: { id: string; index: number }) => void
  onLocate: (id: string, open: boolean, cover?: boolean) => void
  onUpload: (files: File[]) => Promise<AppearanceAsset[]>
  uploading?: boolean
}

export function SectionBuilder({ config, space, assets, onChange, onLocate, onTableSelection, onUpload, uploading }: BuilderProps) {
  const [choosingSize, setChoosingSize] = useState(false)
  const [adding, setAdding] = useState(false)
  const [editing, setEditing] = useState<string>()
  const [picker, setPicker] = useState<'image' | 'link' | 'subspace' | 'collection'>()
  const [box, setBox] = useState(0)
  const [parent, setParent] = useState<{ id: string; slot: number }>()
  const [notice, setNotice] = useState('')
  const fileInput = useRef<HTMLInputElement>(null)
  const sections = config.customSections ?? []
  const section = sections.find(row => row.id === editing)
  const grid = section?.grid
  const slot = grid ? Math.min(box, grid.columns * grid.rows - 1) : 0
  const activeTable = grid && section?.visible ? section.id : undefined
  useEffect(() => {
    if (!activeTable || !onTableSelection) return
    onTableSelection({ id: activeTable, index: slot })
    return () => onTableSelection()
  }, [activeTable, slot, onTableSelection])
  const selectBox = (index: number) => {
    setBox(index)
    setPicker(undefined)
    setNotice('')
  }
  const pages = space.sectionPages ?? []
  const save = (customSections: CustomSection[]) => onChange({ ...config, customSections })
  const patch = (id: string, changes: Partial<CustomSection>) =>
    save(sections.map(row => row.id === id ? { ...row, ...changes } : row))
  const open = (row?: CustomSection) => {
    setParent(undefined)
    setBox(0)
    setEditing(row?.id)
    setAdding(false)
    setChoosingSize(false)
    setPicker(undefined)
    setNotice('')
    if (row?.visible) onLocate(row.id, false)
  }
  const create = (kind: CustomSection['kind'], source?: CustomSection, linkFrom?: CustomSection, table?: SectionGrid) => {
    const next: CustomSection = {
      id: newId(), kind, visible: true, title: kind === 'custom' ? 'Table' : kinds[kind].title, description: '',
      layout: kind === 'text' || kind === 'subspaces' ? 'list' : 'grid',
      items: kind === 'text' ? [textItem()] : [],
      ...(table && { grid: table }),
    }
    if (source) {
      Object.assign(next, source, { id: next.id, title: source.title.slice(0, 93) + ' (copy)',
        items: source.items.map(item => ({ ...item, id: newId() })) })
      if (source.grid) {
        const ids = new Map(source.items.map((item, index) => [item.id, next.items[index].id]))
        next.grid = { ...source.grid, cells: Object.fromEntries(Object.entries(source.grid.cells).map(([key, id]) => [key, ids.get(id)!])) }
      }
    }
    const rows = linkFrom ? sections.map(row => row.id === linkFrom.id
      ? { ...row, ...place(row, [{ type: 'collection', id: newId(), sectionId: next.id }], slot) } : row) : sections
    save([...rows, next])
    open(next)
    if (linkFrom) setParent({ id: linkFrom.id, slot })
  }
  // A multiple-file upload can finish after an undo or a title edit.
  const latest = useRef({ sections, patch })
  latest.current = { sections, patch }
  const upload = async (files: File[]) => {
    if (!section || !files.length) return
    const capacity = grid ? Math.min(grid.columns * grid.rows, maxSheetItems) : maxSectionItems
    if (section.items.length + files.length > capacity) {
      setNotice('Choose up to ' + (capacity - section.items.length) + ' more images.')
      return
    }
    setNotice('')
    try {
      const added = await onUpload(files)
      const current = latest.current.sections.find(row => row.id === section.id)
      if (current && added.length) {
        latest.current.patch(current.id, place(current, added.map(imageItem), slot))
      }
      if (added.length < files.length) setNotice('Some images could not upload. Check the file size, format and Space limit.')
    } catch {
      setNotice('Upload failed. Check your images and try again.')
    }
  }

  if (!section) return <section className="appearance-inspector-section ysb" aria-label="Custom sections">
    <div className="ysb-bar"><h2>Your sections</h2>
      <button type="button" className="ysb-primary" disabled={sections.length >= maxCustomSections}
        aria-expanded={adding} onClick={() => { setAdding(!adding); setChoosingSize(false) }}>{adding ? <X size={16} /> : <Plus size={16} />}{adding ? 'Cancel' : 'Add section'}</button>
    </div>
    {adding && choosingSize && <TableSizePicker apply={next => create('custom', undefined, undefined, next)}
      cancel={() => setChoosingSize(false)} />}
    {adding && !choosingSize && <div className="ysb-kinds">{(Object.keys(kinds) as CustomSection['kind'][]).map(kind => {
      const { icon: Icon, title, help } = kinds[kind]
      return <button type="button" key={kind} className={'ysb-' + kind} aria-label={'Add ' + title} onClick={() => kind === 'custom' ? setChoosingSize(true) : create(kind)}>
        <Icon size={19} /><strong>{title}</strong><small>{help}</small>
      </button>
    })}</div>}
    {!sections.length && !adding && <p>Place photos, text and linked pages below your profile.</p>}
    <div className="ysb-rows">{sections.map((row, index) => {
      const { icon: Icon, title } = kinds[row.kind]
      return <div key={row.id} className="ysb-row" data-row={index}>
        <MoveControls index={index} count={sections.length} label={'section ' + (index + 1)}
          move={to => { save(moved(sections, index, to)); onLocate(row.id, false) }} />
        <button type="button" className="ysb-open" onClick={() => open(row)}>
          <Icon size={17} /><span><strong>{row.title || title}</strong><small>{row.visible ? config.chatStyle === 'profile2' && row.profilePin?.question.trim() ? 'Pinned' : title : 'Hidden'} · {row.grid ? row.grid.columns + ' × ' + row.grid.rows : row.items.length}</small></span>
          <ChevronRight size={15} />
        </button>
        <button type="button" aria-label={(row.visible ? 'Hide ' : 'Show ') + (row.title || title)}
          onClick={() => patch(row.id, { visible: !row.visible })}>{row.visible ? <Eye size={16} /> : <EyeOff size={16} />}</button>
      </div>
    })}</div>
    {sections.length >= maxCustomSections && <p>Section limit reached.</p>}
  </section>

  const update = (changes: Partial<CustomSection>) => patch(section.id, changes)
  const items = grid ? section.items.filter(item => item.id === grid.cells[slot]) : section.items
  const append = (item: SectionItem) => {
    update(place(section, [item], slot))
    setNotice('')
    setPicker(undefined)
  }
  const mixed = section.kind === 'collection'
  const full = grid ? items.length > 0 || section.items.length >= maxSheetItems : items.length >= maxSectionItems
  const showImages = section.kind === 'gallery' || picker === 'image'
  const showPages = section.kind === 'subspaces' || picker === 'subspace'
  return <section className="appearance-inspector-section ysb" aria-label="Edit custom section">
    <div className="ysb-bar">
      <button type="button" onClick={() => open()}><ArrowLeft size={16} /> Sections</button>
      <button type="button" className="ysb-action" disabled={!section.visible} onClick={() => onLocate(section.id, true)}><Eye size={15} /> Preview</button>
    </div>
    {!section.visible && <button type="button" onClick={() => update({ visible: true })}><EyeOff size={15} /> Hidden · Show section</button>}
    <div className="ysb-fields">
      <label>Section title<input value={section.title} maxLength={100} onChange={e => update({ title: e.target.value })} /></label>
      <textarea aria-label="Section description" rows={2} placeholder="Description (optional)" maxLength={500}
        value={section.description} onChange={e => update({ description: e.target.value })} />
    </div>
    {config.chatStyle === 'profile2' && !space.isSubspace && <div className="ysb-fields ysb-pin">
      <label>Profile question
        <input value={section.profilePin?.question ?? ''} placeholder="Where’s the jacket from?" maxLength={100}
          onChange={e => update({ profilePin: e.target.value ? {
            x: 22, y: 58, ...section.profilePin, question: e.target.value,
          } : null })} />
      </label>
      {section.profilePin?.question.trim() ? <>
        {!section.visible || !section.items.length
          ? <small>Add content and show this section to display your question.</small>
          : <>
            <small>The first pinned section appears first. Choose Cover to position questions on the photo.</small>
            <button type="button" className="ysb-action" onClick={() => onLocate(section.id, true, true)}><Eye size={15} /> Preview question</button>
          </>}
        {(['x','y'] as const).map(axis => <label key={axis}>{axis === 'x' ? 'Across' : 'Down'}
          <input type="range" min="0" max="100" value={section.profilePin![axis]}
            onFocus={() => onLocate(section.id, false, true)}
            onChange={e => update({ profilePin: { ...section.profilePin!, [axis]: e.currentTarget.valueAsNumber } })} />
        </label>)}
        <button type="button" className="ysb-action" onClick={() => update({ profilePin: null })}>Remove question</button>
      </> : <small>Optional. Pin a question so visitors can open this section from your profile.</small>}
    </div>}
    {grid ? <SectionGridEditor key={section.id} grid={grid} items={section.items} assets={assets} sections={sections} pages={pages}
      selected={slot} select={selectBox} change={next => update({ grid: next })} uploading={uploading} />
      : <div className="ysb-layout" role="group" aria-label="Section layout">{layouts.map(([value, Icon, label]) =>
      <button type="button" key={value} aria-pressed={section.layout === value} onClick={() => update({ layout: value })}>
        <Icon size={16} />{label}
      </button>)}</div>}
    <div className="ysb-rows">{items.map((item, index) => {
      const image = item.type === 'image' && assets.find(asset => asset.id === item.assetId)
      const page = item.type === 'subspace' && pages.find(entry => entry.id === item.spaceId)
      const linked = item.type === 'collection' && sections.find(row => row.id === item.sectionId)
      const set = (next: SectionItem) => update({ items: section.items.map(row => row.id === item.id ? next : row) })
      return <div key={item.id} className="ysb-item" data-row={index}>
        <div className="ysb-bar">
          <MoveControls index={index} count={items.length} label={'item ' + (index + 1)} move={to => update({ items: moved(items, index, to) })} />
          <span>{!grid && (index + 1) + ' · '}{item.type}</span>
          <button type="button" aria-label={grid ? 'Clear cell' : 'Remove item ' + (index + 1)}
            onClick={() => { update(without(section, row => row.id === item.id)); setPicker(undefined) }}><X size={15} /></button>
        </div>
        {item.type === 'text' && <textarea aria-label={'Text block ' + (index + 1)} value={item.text}
          placeholder="Write something…" rows={3} maxLength={3000} onChange={e => set({ ...item, text: e.target.value })} />}
        {item.type === 'image' && (image ? <div className="ysb-bar">
          <img src={image.url} alt="" /><input aria-label={'Caption ' + (index + 1)} value={item.caption} placeholder="Caption"
            maxLength={240} onChange={e => set({ ...item, caption: e.target.value })} />
        </div> : <p>Image unavailable. Remove it to save.</p>)}
        {item.type === 'subspace' && <strong>{page ? page.title : 'Page unavailable. Remove it to save.'}</strong>}
        {linked && <button type="button" onClick={() => { open(linked); setParent({ id: section.id, slot }) }}>
          Edit {linked.title || 'collection'}{!linked.visible ? ' (hidden)' : ''} <ChevronRight size={16} />
        </button>}
        {item.type === 'link' && <><input aria-label="Link title" maxLength={120} value={item.label} placeholder="Link title"
          onChange={e => set({ ...item, label: e.target.value })} /><small>{item.url}</small></>}
      </div>
    })}</div>
    {!full && !uploading && <>
      <div className="ysb-add">
        {(mixed || grid || section.kind === 'text') && <button type="button" onClick={() => append(textItem())}><Plus size={14} /> Text</button>}
        {(mixed || grid) && <>
          <button type="button" aria-pressed={picker === 'image'} onClick={() => setPicker(picker === 'image' ? undefined : 'image')}><Images size={15} /> {grid ? 'Image' : 'Images'}</button>
          <button type="button" aria-pressed={picker === 'subspace'} onClick={() => setPicker(picker === 'subspace' ? undefined : 'subspace')}><Layers size={15} /> Subspace</button>
          {grid ? <button type="button" aria-pressed={picker === 'collection'} onClick={() => setPicker(picker === 'collection' ? undefined : 'collection')}><LayoutGrid size={15} /> Collection</button>
            : <button type="button" aria-pressed={picker === 'link'} onClick={() => setPicker(picker === 'link' ? undefined : 'link')}><Link2 size={15} /> Link</button>}
        </>}
      </div>
      {showImages && <>
        {grid && <p>Multiple uploads fill the next empty cells in order.</p>}
        <input ref={fileInput} hidden type="file" multiple accept="image/jpeg,image/png,image/webp,image/gif"
          onChange={e => { void upload(Array.from(e.target.files || [])); e.target.value = '' }} />
        <button type="button" className="ysb-upload" onClick={() => fileInput.current?.click()}><Upload size={16} /> Upload images</button>
        {!!assets.length && <div className="ysb-library">{assets.map(asset => {
          const used = items.some(item => item.type === 'image' && item.assetId === asset.id)
          return <button key={asset.id} type="button" disabled={used} aria-label={'Add ' + asset.filename}
            onClick={() => grid ? append(imageItem(asset)) : update({ items: [...items, imageItem(asset)] })}>
            <img src={asset.url} alt="" loading="lazy" />{used && <Check size={18} />}
          </button>
        })}</div>}
      </>}
      {showPages && <div className="ysb-pages">
        <p>Choose live linked pages. Events and posts have their own sections.</p>
        {pages.map(page => {
          const used = items.some(item => item.type === 'subspace' && item.spaceId === page.id)
          return <button type="button" key={page.id} disabled={used} onClick={() => append({ type: 'subspace', id: newId(), spaceId: page.id })}>
            {used ? <Check size={15} /> : <Plus size={15} />}{page.title}
          </button>
        })}
        <a href={'/yullo/spaces/' + space.id + '#manage-subspaces'} target="_blank" rel="noopener noreferrer">Manage Subspaces ↗</a>
      </div>}
      {picker === 'link' && <AddLink add={append} />}
      {grid && picker === 'collection' && <div className="ysb-pages">
        <p>Opens a collection on this page. Hidden or empty collections stay private.</p>
        {sections.filter(row => row.kind === 'collection' && row.visible).map(row =>
          <button type="button" key={row.id} onClick={() => append({ id: newId(), type: 'collection', sectionId: row.id })}>
            <LayoutGrid size={15} />{row.title || 'Collection'}
          </button>)}
        <button type="button" disabled={sections.length >= maxCustomSections} onClick={() => create('collection', undefined, section)}>
          <Plus size={15} />New collection
        </button>
      </div>}
    </>}
    {uploading && <p role="status">Uploading images…</p>}
    {notice && <p role="status">{notice}</p>}
    {grid && !items.length && full && <p>Clear a cell to add more content. Each table holds up to {maxSheetItems} filled cells.</p>}
    {full && !grid && <p>This section has {maxSectionItems} items. Remove one to add another.</p>}
    <div className="ysb-bar">
      <button type="button" disabled={sections.length >= maxCustomSections} onClick={() => create(section.kind, section)}><Copy size={15} /> Duplicate</button>
      <button type="button" aria-label="Remove section" onClick={() => {
        save(sections.filter(row => row.id !== section.id).map(row =>
          without(row, item => item.type === 'collection' && item.sectionId === section.id)))
        open()
      }}><Trash2 size={15} /> Remove</button>
      <button type="button" className="ysb-primary" onClick={() => {
        open(sections.find(row => row.id === parent?.id))
        if (parent) setBox(parent.slot)
      }}>Done</button>
    </div>
  </section>
}
