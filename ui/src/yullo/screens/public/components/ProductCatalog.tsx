import { useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { ArrowUpRight, ChevronLeft, ChevronRight, Search, ShoppingBag } from 'lucide-react'
import type { CatalogProduct } from '../../../services/aura/types'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import { MediaViewer } from './MediaViewer'
import { openPreviewLink } from './ProfileLinks'
import './product-catalog.css'

function priceLabel(item: CatalogProduct) {
  if (item.price == null || !item.currency) return ''
  return new Intl.NumberFormat(item.currency === 'INR' ? 'en-IN' : undefined, {
    style: 'currency', currency: item.currency, minimumFractionDigits: 0, maximumFractionDigits: 2,
  }).format(Number(item.price))
}

function ProductPhotos({ item, start = 0, onOpen }: {
  item: CatalogProduct
  start?: number
  onOpen?: (trigger: HTMLButtonElement, index: number) => void
}) {
  const strip = useRef<HTMLDivElement>(null)
  const [index, setIndex] = useState(start)
  const [failed, setFailed] = useState<string[]>([])
  const photos = item.photos.filter(photo => !failed.includes(photo) && safeUrl(photo))
  const current = Math.min(index, photos.length - 1)
  useLayoutEffect(() => {
    const node = strip.current
    if (!node || !start) return
    // The parent dialog opens after its children mount, so measure on the next frame.
    const frame = requestAnimationFrame(() => {
      node.scrollTo({ left: node.clientWidth * start, behavior: 'instant' })
    })
    return () => cancelAnimationFrame(frame)
  }, [start])
  function move(step: number) {
    const node = strip.current
    if (node) node.scrollTo({ left: ((current + step + photos.length) % photos.length) * node.clientWidth })
  }
  return <div className="yc-gallery" role="group" aria-label={item.name + ' photos'}
    onKeyDown={event => {
      if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
        event.preventDefault()
        move(event.key === 'ArrowLeft' ? -1 : 1)
      }
    }}>
    {!photos.length ? <span className="yc-failed">Photo unavailable</span> :
      <div className="yc-strip" ref={strip}
        onScroll={event => {
          const node = event.currentTarget
          if (node.clientWidth) setIndex(Math.max(0, Math.round(node.scrollLeft / node.clientWidth)))
        }}>
        {photos.map((photo, i) => {
          const img = <img src={photo} alt={item.name + ' · ' + (i + 1)} loading="lazy"
            referrerPolicy="no-referrer" draggable={false} onError={() => setFailed(prev => [...prev, photo])} />
          return onOpen ? <button key={photo} type="button" tabIndex={i === current ? 0 : -1}
            aria-label={'View ' + item.name + ' photo ' + (i+1)} aria-haspopup="dialog"
            onClick={e => onOpen(e.currentTarget, item.photos.indexOf(photo))}>{img}</button>
            : <div key={photo}>{img}</div>
        })}
      </div>}
    {photos.length > 1 && <>
      <div className="yc-dots" aria-live="polite">
        <span className="sr-only">{current + 1} of {photos.length}</span>
        {photos.map((photo, i) => <i key={photo} data-current={i === current} />)}
      </div>
      <button className="yc-prev" type="button" aria-label={'Previous photo of ' + item.name} onClick={() => move(-1)}><ChevronLeft size={17} /></button>
      <button className="yc-next" type="button" aria-label={'Next photo of ' + item.name} onClick={() => move(1)}><ChevronRight size={17} /></button>
    </>}
  </div>
}

function ProductCard({ item }: { item: CatalogProduct }) {
  const [viewer, setViewer] = useState<{trigger: HTMLButtonElement; index: number}>()
  const url = safeUrl(item.buyUrl)
  if (!url?.startsWith('https://') || !item.photos.length) return null
  const label = item.similar ? 'Shop similar' : 'Buy'
  const link = <a className="yc-buy" href={url} target="_blank" rel="noopener noreferrer" onClick={openPreviewLink}
    aria-label={label + ' · ' + item.name + ' at ' + new URL(url).hostname}>
    {label}<ArrowUpRight size={16} aria-hidden="true" />
  </a>
  const price = priceLabel(item)
  return <article className="yc-item">
    <ProductPhotos item={item} onOpen={(trigger, index) => setViewer({trigger, index})} />
    <div className="yc-caption">
      <h3>{item.name}</h3>
      <div>{price && <strong>{price}</strong>}{link}</div>
    </div>
    {viewer && <MediaViewer trigger={viewer.trigger} onClose={() => setViewer(undefined)} image={item.photos[viewer.index]}
      title={[item.name,price,item.description].filter(Boolean).join(' · ')}
      label={item.name} closeLabel="Close product" footer={link}>
      <ProductPhotos item={item} start={viewer.index} />
    </MediaViewer>}
  </article>
}

export function ProductCatalog({ products, title, controls, editing }: {
  products: CatalogProduct[]; title?: string; controls: ReactNode; editing: boolean
}) {
  const [filter, setFilter] = useState('')
  const [term, setTerm] = useState('')
  const categories = [...new Set(products.flatMap(p => p.category ? [p.category] : []))]
  const active = categories.includes(filter) ? filter : ''
  const search = products.length > 5 ? term.trim().toLowerCase() : ''
  const visible = products.filter(p => (!active || p.category === active) &&
    [p.name, p.category, p.description].join(' ').toLowerCase().includes(search))
  if (!products.length && !editing) return null
  return <section className="yc-catalog" aria-label="Products">
    <div className="yc-toolbar">
      <h2>{title || 'Shop'}</h2><span aria-live="polite">{visible.length}</span>{controls}
      {products.length > 5 && <label><Search size={16} /><input type="search" aria-label="Search products" placeholder="Search products"
        value={term} onChange={e => setTerm(e.target.value)} /></label>}
    </div>
    {categories.length > 1 && <div className="yc-filters" role="group" aria-label="Filter products">
      {['', ...categories].map(name => <button key={name} type="button" aria-pressed={active === name}
        onClick={() => setFilter(name)}>{name || 'All'}</button>)}
    </div>}
    {products.length === 0 ? <div className="yc-empty"><ShoppingBag />Add a photo and shop link for each product under Content.</div>
      : !visible.length ? <button type="button" className="yc-empty" onClick={() => { setTerm(''); setFilter('') }}>No matches. Clear filters</button>
      : <div className="yc-grid">{visible.map(item => <ProductCard key={item.id + item.photos.join()} item={item} />)}</div>}
  </section>
}
