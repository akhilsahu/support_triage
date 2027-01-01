import { MediaViewer } from './MediaViewer'
import { ReaderPage } from './ReaderPage'
import { useEffect, useRef, useState } from 'react'
import { BookOpen, ChevronLeft, ChevronRight, Minus, Plus, RotateCw, X } from 'lucide-react'
import { YULLO_API_ORIGIN } from '../../../api/client'
import type { PublicSpace } from '../../../services/aura/types'

type ReaderFile = NonNullable<PublicSpace['readerResources']>[number]

export function resourceTitle(title: string) {
  const clean = title.replace(/\.(pdf|png|jpe?g|webp|avif|gif)$/i, '').replace(/_/g, ' ').trim()
  if (/\blayout plan\b/i.test(clean)) return 'Site layout plan'
  if (/^docscanner\b/i.test(clean)) return 'Scanned document · ' + clean.slice(11, 22)
  if (/^photo-\d/i.test(clean)) return 'Photo · ' + clean.slice(6, 16)
  return clean.charAt(0).toUpperCase() + clean.slice(1)
}

const visualPublication = /(?:^|[^a-z])(?:brochure|lookbook|prospectus|project overview)(?:$|[^a-z])/i

export function readerSelection<T extends ReaderFile>(files: T[], settings: NonNullable<PublicSpace['presentationConfig']>['reader']) {
  const map = files.find(file => (!settings || settings.ids[0] === file.id)
    && /(?:layout|site|floor)[ _-]*plan/i.test(file.title))
  const brochure = files.find(file => file.kind === 'pdf' && (!settings || settings.ids[0] === file.id)
    && (settings?.featured || visualPublication.test(file.title + ' ' + (settings?.label || ''))))
  const explicitFeature = settings?.featured && files.find(file => file.id === settings.ids[0])
  const featured = settings?.featured === false ? undefined : explicitFeature || map || brochure
  const byId = new Map(files.map(file => [file.id, file]))
  const selected = settings ? settings.ids.flatMap(id => byId.get(id) || []) :
    featured ? [featured] : files.filter(file => file.kind === 'image' || /(?:^|[^a-z])menus?(?:$|[^a-z])/i.test(file.title))
  return { selected, featured, map }
}

export function CollectionReader({ space, leading = false }: { space: PublicSpace; leading?: boolean }) {
  const files = space.readerResources || []
  const settings = space.presentationConfig?.reader
  const { selected, featured, map } = readerSelection(files, settings)
  if (leading !== Boolean(featured)) return null
  if (settings) {
    if (!selected.length) return null
    const label = map && /layout[ _-]*plan/i.test(map.title) && /^view floor plans?$/i.test(settings.label)
      ? resourceTitle(map.title) : settings.label
    return <ReaderBook key={selected.map(f => f.href).join('|')} files={selected}
      label={label} owner={space.ownerPreview} featured={!!featured} openingPage={settings.openingPage} />
  }
  if (featured) return <ReaderBook key={featured.href} files={[featured]} label={resourceTitle(featured.title)} owner={space.ownerPreview} featured />
  const images = files.filter(file => file.kind === 'image').sort((a, b) =>
    a.title.localeCompare(b.title, undefined, { numeric: true }))
  const books = files.filter(file => file.kind === 'pdf' && /(?:^|[^a-z])menus?(?:$|[^a-z])/i.test(file.title)).map(file => [file])
  if (images.length) books.push(images)
  if (!books.length && space.heroAsset?.menuArtwork) {
    const { id, url } = space.heroAsset
    books.push([{ id, title: 'Menu', kind: 'image', href: url }])
  }
  if (!books.length) {
    const photos = new Map<string, ReaderFile>()
    for (const section of space.landingContent?.sections || []) {
      if (!space.presentationConfig?.sections.some(s => s.type === section.type && s.visible)) continue
      for (const item of section.items) {
        if (item.imageUrl && !photos.has(item.imageUrl)) photos.set(item.imageUrl, {
          id: item.key, title: item.title, href: item.imageUrl, kind: 'image',
        })
      }
    }
    if (photos.size) books.push([...photos.values()])
  }
  return <>{books.map(book => <ReaderBook key={book.map(file => file.href).join('|')} files={book}
    label={books.length === 1 && /(?:^|[^a-z])menus?(?:$|[^a-z])/i.test(book[0].title) ? 'View full menu' : book[0].kind === 'pdf' ? resourceTitle(book[0].title) : 'View photos'} owner={space.ownerPreview} />)}</>
}

export function ReaderBook({ files, label, owner, featured, compact, attachmentPage, thumbnail, onThumbnailError, menuTitle, openingPage = 1 }: {
  openingPage?: number
  menuTitle?: string
  thumbnail?: boolean
  onThumbnailError?: () => void
  files: ReaderFile[]
  label: string
  owner?: boolean
  featured?: boolean
  attachmentPage?: number
  compact?: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [trigger, setTrigger] = useState<HTMLButtonElement | null>(null)
  const open = !!trigger
  const [page, setPage] = useState(1)
  const [count, setCount] = useState(files.length)
  const [rotation, setRotation] = useState(0)
  const [zoom, setZoom] = useState(100)
  const [image, setImage] = useState('')
  const [error, setError] = useState(false)
  const pdf = files[0].kind === 'pdf'
  const file = pdf ? files[0] : files[page - 1]
  const ownerSource = owner && file.href.startsWith('/api/v1/yullo/spaces/')
  const pageUrl = (entry: ReaderFile, number: number) => {
    const base = (entry.href.startsWith('/api/') ? YULLO_API_ORIGIN : '') + entry.href
    if (entry.kind !== 'pdf') return base
    return owner ? base.replace('/pages/1/image', `/pages/${number}/image`) : base + `&page=${number}`
  }
  const href = pageUrl(file, page)
  useEffect(() => {
    if (!open) return
    const controller = new AbortController()
    let objectUrl = ''
    setImage('')
    setError(false)
    if (!pdf && !ownerSource) {
      setImage(href)
      return
    }
    async function load() {
      const response = await fetch(href, { signal: controller.signal, cache: 'no-store',
        credentials: ownerSource ? 'include' : 'omit' })
      if (!response.ok) throw new Error()
      const blob = await response.blob()
      if (controller.signal.aborted) return
      if (pdf) setCount(Number(response.headers.get('X-Page-Count')) || 1)
      objectUrl = URL.createObjectURL(blob)
      setImage(objectUrl)
    }
    load().catch(() => { if (!controller.signal.aborted) setError(true) })
    return () => { controller.abort(); if (objectUrl) URL.revokeObjectURL(objectUrl) }
  }, [href, open, ownerSource, pdf])
  function openPage(number: number, button: HTMLButtonElement) {
    setPage(number); setZoom(100); setRotation(0); setTrigger(button); dialog.current?.showModal()
  }
  const samplePages = featured && pdf && visualPublication.test(file.title + ' ' + label)
    ? [2, 3, 4].filter(number => number <= (file.pageCount || 1)) : []
  const readerTitle = thumbnail ? `Photo ${page}` : label === 'View full menu' ? 'Full menu' : label
  const button = 'inline-flex min-h-11 min-w-11 items-center justify-center rounded-lg border border-[var(--presentation-border)] disabled:opacity-35'
  const rotate = <button type="button" className={button + ' ml-auto shrink-0'} aria-label="Rotate page clockwise" title="Rotate 90° clockwise" onClick={() => setRotation(angle => (angle + 90) % 360)}><RotateCw size={18}/></button>
  const content = error ? <p role="alert" className="flex-1 p-4">This page could not load.</p> : open && image ?
    <ReaderPage key={href + rotation} rotation={rotation} href={href} image={image} page={page} pdf={pdf} title={file.title + ', page ' + page} zoom={zoom} onError={() => setError(true)} /> :
    <p role="status" className="flex-1 p-4">Loading page…</p>
  const tools = <footer className={pdf ? "flex flex-wrap items-center justify-between gap-2 p-2" : "yp-reader-tools"}>
    {(pdf || count > 1) && <div className="flex items-center gap-1"><button className={button} disabled={page === 1} aria-label="Previous page" onClick={() => setPage(page - 1)}><ChevronLeft size={18}/></button>
      <span aria-live="polite">{page} / {count}</span>
      <button className={button} disabled={page >= count} aria-label="Next page" onClick={() => setPage(page + 1)}><ChevronRight size={18}/></button></div>}
    {!pdf && rotate}
    <div className="flex items-center gap-1"><button className={button} disabled={zoom <= 100} aria-label="Zoom out" onClick={() => setZoom(zoom - 50)}><Minus size={16}/></button>
      <span>{zoom}%</span><button className={button} disabled={zoom >= 300} aria-label="Zoom in" onClick={() => setZoom(zoom + 50)}><Plus size={16}/></button></div>
  </footer>
  return <div className={menuTitle ? 'dining-menu-card' : thumbnail ? 'dining-thumb' : attachmentPage ? 'mb-2 w-fit' : compact ? 'min-w-0 flex-1' : 'my-3 w-full max-w-[var(--presentation-content-width)]'}>
    <button type="button" aria-label={attachmentPage || thumbnail || menuTitle ? label : undefined} className={button + (attachmentPage
      ? ' relative h-16 w-16 overflow-hidden bg-[var(--presentation-surface)] focus-visible:outline focus-visible:outline-2' : featured
      ? ' group relative w-full overflow-hidden bg-[var(--presentation-surface)]'
      : ' max-w-full gap-2 px-3 py-2 text-left')} onClick={e => openPage(attachmentPage || openingPage, e.currentTarget)}>
      {menuTitle && <>
        <img alt="" loading="lazy" src={pageUrl(files[0], 1)} />
        <strong>{menuTitle}</strong><small>{files.length} {files.length === 1 ? 'page' : 'pages'}</small>
      </>}
      {thumbnail && <img alt="" loading="lazy" onError={onThumbnailError} src={pageUrl(files[openingPage - 1], 1)} />}
      {attachmentPage && <>
        <img alt="" loading="lazy" src={pageUrl(files[0], attachmentPage)} className="absolute inset-0 h-full w-full object-cover"/>
        <span className="absolute inset-x-0 bottom-0 bg-black/75 py-0.5 text-center text-[11px] font-semibold text-white">{pdf ? 'PDF' : 'Image'} · {attachmentPage}</span>
      </>}
      {(featured || compact) && <img alt="" loading="lazy" src={pageUrl(files[0], openingPage)}
        className={featured ? 'h-[clamp(180px,31vh,340px)] w-full object-contain object-center motion-safe:transition-transform group-hover:scale-[1.02]' : 'h-14 w-11 shrink-0 rounded object-cover'} />}
      {!attachmentPage && !thumbnail && !menuTitle && <span className={featured ? 'absolute bottom-3 left-3 flex max-w-[90%] items-center gap-2 rounded-lg bg-black/80 px-4 py-2 text-sm font-semibold text-white' : 'flex min-w-0 items-center gap-2 text-sm'}>
        <BookOpen size={17} className="shrink-0"/><span className="break-words">{label}</span>
      </span>}
    </button>
    {samplePages.length > 0 && <div className="mt-2 flex gap-2">
      {samplePages.map(number => <button key={number} type="button" onClick={e => openPage(number, e.currentTarget)}
        aria-label={`Open ${label}, page ${number}`} className={button + ' min-w-0 flex-1 flex-col overflow-hidden'}>
        <img src={pageUrl(file, number)} alt="" loading="lazy" className="h-24 w-full object-cover" />
        <span className="py-1 text-xs">Page {number}</span>
      </button>)}
    </div>}
    {pdf ? <dialog ref={dialog} aria-label={readerTitle} onClose={() => setTrigger(null)}
      className="m-auto h-[90dvh] max-h-[96dvh] w-[min(92vw,900px)] max-w-[96vw] rounded-xl border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-0 text-[var(--presentation-text)] backdrop:bg-black/70">
      <div className="flex h-full flex-col">
        <header className="flex items-center justify-between gap-3 px-3 py-2"><strong className="min-w-0 break-words">{readerTitle}</strong>
          {rotate}
          <button className={button} aria-label="Close reader" onClick={() => dialog.current?.close()}><X size={18}/></button></header>
        {content}
        {tools}
      </div>
    </dialog> : trigger && <MediaViewer trigger={trigger} label={readerTitle} title={resourceTitle(file.title) || readerTitle}
      image={error ? undefined : image} closeLabel="Close reader" onClose={() => setTrigger(null)}>
      {content}
      {tools}
    </MediaViewer>}
  </div>
}
