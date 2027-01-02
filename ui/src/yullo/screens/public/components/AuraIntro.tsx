import { RatingStars } from '../../../components/RatingStars'
import { GalleryViewer } from './GalleryViewer'
import { PhotoQuestion } from './PhotoQuestion'
import { useInView } from 'react-intersection-observer'
import { GalleryFilm } from './GalleryFilm'
import type { GalleryVideo, PublicSpace } from '../../../services/aura/types'
import { CustomSections } from './CustomSections'
import { SubspaceCards } from './SubspaceCards'
import { RecentPosts } from './RecentPosts'
import { UpcomingEvents } from './UpcomingEvents'
import { CollectionReader, ReaderBook } from './CollectionReader'
import { ProfileDeck } from './ProfileDeck'
import { IdentityBlock } from './IdentityBlock'
import { SubspaceLanding, subspacePrompts, distinctHighlights } from './SubspaceLanding'
import { PromptStarters } from './PromptStarters'
import { Fragment, createContext, useContext, useEffect, useRef, useState, type ReactNode } from 'react'
import { SectionConfirmDialog, type SectionConfirmation } from '../../appearance/preview/SectionConfirmDialog'
import { Eye, EyeOff, RotateCw, ImagePlus, Loader2 } from 'lucide-react'
import type { SpacePresentationConfig } from '../../appearance/presentation/schema'
import { useSectionEditor } from '../../appearance/preview/SectionEditorContext'
import type { AppearancePreviewContent, AppearancePreviewItem, PreviewSectionType } from '../../appearance/preview/types'
import { InlineEditableText } from '../../appearance/components/InlineEditableText'
import { PreviewSection } from '../../appearance/preview/PreviewSection'
import { SectionItemImage } from './SectionItemImage'
import { ProfileLinks } from './ProfileLinks'
import './aura-intro.css'
import { ProductCatalog } from './ProductCatalog'

export const PortfolioReviewSlot = createContext<((node: HTMLSpanElement | null) => void) | null>(null)
const SectionHeadingControls = createContext<ReactNode>(null)

function PlaceholderSection({
  title,
  sectionType,
  children,
  align = 'center',
}: {
  title: string
  sectionType?: PreviewSectionType
  children: React.ReactNode
  align?: 'left' | 'center' | 'right' | 'stretch'
}) {
  const controls = useContext(SectionHeadingControls)
  const reviewSlot = useContext(PortfolioReviewSlot)
  const sectionEditor = useSectionEditor()
  const isRight = align === 'right'
  const isLeft = align === 'left'
  const isStretch = align === 'stretch'

  const selfAlign = isLeft
    ? 'self-start mr-auto'
    : isRight
    ? 'self-end ml-auto'
    : isStretch
    ? 'self-stretch w-full'
    : 'self-center mx-auto'

  return (
    <div className={`w-full flex flex-col gap-5 ${selfAlign}`} style={{ maxWidth: 'var(--presentation-content-width)', marginTop: 'var(--landing-section-gap, var(--presentation-section-gap))' }}>
      <div className={`flex flex-wrap items-center gap-x-3 gap-y-1 ${isRight ? 'justify-end' : 'justify-start'}`}>
        {isRight && controls}
        {sectionType && sectionEditor?.updateSectionHeading ? (
          <InlineEditableText
            as="h3"
            value={title}
            onSave={(newHeading) => sectionEditor.updateSectionHeading?.(sectionType, newHeading)}
            ariaLabel={`${sectionType} section heading`}
            className={`font-[var(--presentation-heading-font)] font-[var(--presentation-heading-weight)] text-xl tracking-[var(--presentation-heading-tracking)] text-[var(--presentation-text)] opacity-90 ${isRight ? 'text-right' : ''}`}
          />
        ) : (
          <h3 className={`font-[var(--presentation-heading-font)] font-[var(--presentation-heading-weight)] text-xl tracking-[var(--presentation-heading-tracking)] text-[var(--presentation-text)] opacity-90 ${isRight ? 'text-right' : ''}`}>{title}</h3>
        )}
        {!isRight && controls}
        {sectionType === 'portfolio' && reviewSlot && (
          <span ref={reviewSlot} className="ms-auto inline-flex gap-1.5 shrink-0 empty:hidden" />
        )}
      </div>
      {children}
    </div>
  )
}

function DiningStars({ description }: { description?: string | null }) {
  const match = description?.trim().match(/^(\d+(?:\.\d+)?)(?:\s*\/\s*(\d+(?:\.\d+)?))?\s*(?:·|$)/)
  if (!match) return null
  const score = Number(match[1])
  const scale = Number(match[2] ?? 5)
  if (!Number.isFinite(scale) || scale <= 0 || score > scale) return null
  return <span className="inline-flex text-[color:color-mix(in_srgb,#ffb21c_65%,var(--presentation-text))]">
    <RatingStars rating={Number((score / scale * 5).toFixed(2))} />
  </span>
}

function diningAction(item: AppearancePreviewItem) {
  const value = item.description?.trim()
  if (!value) return null
  if (item.key === 'dining:address') {
    return { label: 'Directions', href: 'https://www.google.com/maps/dir/?api=1&destination=' + encodeURIComponent(value) }
  }
  if (item.key === 'dining:phone' && /^\+?[\d ()-]{7,22}$/.test(value)) {
    return { label: 'Call', href: 'tel:' + value.replace(/[ ()-]/g, '') }
  }
  if (item.key === 'dining:menu' && /^https:\/\/(?:www\.)?swiggy\.com\/restaurants\/(?:[\w-]+\/){1,3}[\w-]+-\d+\/dineout\/menu$/.test(value)) {
    return { label: 'Open on Swiggy', href: value }
  }
  if (item.key === 'dining:menu' && /^https:\/\/www\.eazydiner\.com\/[a-z0-9-]+\/[a-z0-9-]+-\d+\/menu$/.test(value)) {
    return { label: 'Open on EazyDiner', href: value }
  }
  if ((item.key === 'dining:menu' || item.key === 'dining:book') &&
      /^https:\/\/(www\.)?zomato\.com\/[a-z0-9-]+\/[a-z0-9-]+\/(menu|book)$/.test(value) &&
      value.endsWith('/' + item.key.slice(7))) {
    return { label: 'Open on Zomato', href: value }
  }
  return null
}

function DiningSection({ items, type, title, align, space, separateMenus, menuLinks, hasBookingCard }: {
  hasBookingCard: boolean
  menuLinks: AppearancePreviewItem[]
  space: PublicSpace
  separateMenus: boolean
  items: AppearancePreviewItem[]
  type: PreviewSectionType
  title: string
  align: SpacePresentationConfig['contentLayout']
}) {
  const editor = useSectionEditor()
  const gallery = type === 'featured'
  const [unavailable, setUnavailable] = useState<string[]>([])
  const source = items[0].sourceChunks?.[0]
  const listing = source && space.diningMedia?.[source.sourceItemId]
  const media = listing && listing.version === source?.sourceVersion ? listing : undefined
  const photos = items.filter(item => item.imageUrl && !(media?.curated && item.automaticImage))
  const menus = Object.entries(media?.menus || {}).filter(([, urls]) => urls.length)
  const namedMenus = menus.filter(([name]) => name !== 'all')
  const groupedPages = new Set(namedMenus.flatMap(([, urls]) => urls))
  const menuGroups = menus.filter(([name, urls]) => name !== 'all' || urls.some(url => !groupedPages.has(url)))
  const externalMenus = new Map<string, string>()
  if (media?.menuUrl && !menuLinks.length && !menuGroups.length) externalMenus.set(media.menuUrl, 'View full menu')
  for (const [label, link] of Object.entries(media?.menuLinks || {})) {
    if (!menuLinks.some(item => item.description === link)) externalMenus.set(link, label)
  }
  const privateBookings = gallery && media?.useListingBooking === false
    ? editor?.bookingPreview?.filter(link => !link.visibleOnPage) : undefined
  const booking = media?.useListingBooking !== false && !hasBookingCard && !space.bookingLinks?.length
    ? media?.bookingUrl || (media?.reservationAvailable && media.listingUrl) : null
  const offers = media?.offers ?? (media?.offer ? [media.offer] : [])
  const offerType = offers.some(o => o.kind === 'dining') ? 'Dining' : 'Booking'
  const privateAddress = media?.useListingAddress === false && !space.pageDetails?.locationLabel
    ? editor?.pageDetailsPreview?.locationLabel : null
  const actionClass = 'inline-flex min-h-11 items-center text-sm font-semibold underline underline-offset-4'
  const files = (urls: string[], title: string) => urls.map((href, i) => ({
    id: source?.sourceItemId + ':' + title + ':' + i, title, kind: 'image' as const, href,
  }))
  const extras = media?.photos.filter(url => !unavailable.includes(url) &&
    !photos.some(item => item.imageUrl?.split('?')[0] === url.split('?')[0])) || []
  const featuredCount = media?.curated && !photos.length ? Math.min(3, extras.length) : 0
  const galleryFiles = files(extras, 'Restaurant photo')
  const thumbnail = (url: string, index: number) => (
    <ReaderBook key={url + ':' + extras.length} files={galleryFiles} openingPage={index + 1}
      onThumbnailError={() => setUnavailable(previous => [...previous, url])}
      label={'Photo ' + (index + 1)} thumbnail />
  )
  const imageButton = (item: AppearancePreviewItem) => !item.imageUrl && editor?.openImagePicker && (
    <button type="button" aria-label={`Add image for ${item.title}`}
      className="shrink-0 p-2 rounded-full hover:bg-[var(--presentation-accent-soft)] focus-visible:outline"
      onClick={() => editor.openImagePicker?.({ sectionType: type, itemKey: item.key, itemTitle: item.title })}>
      <ImagePlus size={16} />
    </button>
  )
  return <PlaceholderSection title={title} sectionType={type} align={align}>
    {gallery && photos.length > 0 && <div className="dining-photos" data-size={photos.length}>
      {photos.map(item => <SectionItemImage key={item.key} item={item} sectionType={type} imageFrame="min-h-0" />)}
    </div>}
    {gallery && featuredCount > 0 && <div className="dining-photos" data-size={featuredCount}>
      {extras.slice(0, featuredCount).map(thumbnail)}
    </div>}
    {gallery && extras.length > featuredCount && <div className="dining-strip">
      {extras.slice(featuredCount).map((url, index) => thumbnail(url, index + featuredCount))}
    </div>}
    {menuGroups.length > 0 && (type === 'products' || (gallery && !separateMenus)) &&
      <div className="w-full text-start">
        {gallery && <h3 className="mb-2 font-semibold">Menu</h3>}
        <div className="dining-menu-grid">{menuGroups.map(([name, urls]) => {
          const title = name === 'all' ? 'Full menu' : name.charAt(0).toUpperCase() + name.slice(1)
          return <ReaderBook key={name} files={files(urls, title)} menuTitle={title}
            label={`${title} · ${urls.length} ${urls.length === 1 ? 'page' : 'pages'}`} />
        })}</div>
      </div>}
    <div className="dining-details" data-kind={type} dir="auto" style={{ textAlign: align === 'right' ? 'right' : 'left' }}>
      {items.map(item => {
        if ((item.key === 'dining:address' && media?.useListingAddress === false) ||
            (item.key === 'dining:book' && media?.useListingBooking === false)) return null
        const group = type === 'products' && item.sourceChunks?.[0]?.sourceItemId === source?.sourceItemId
          ? media?.menus[item.key.replace(/^dining:menu-/, '')] : undefined
        const sourceRef = item.sourceChunks?.[0]
        const isMenu = type === 'products' && item.key.startsWith('dining:menu-')
        // A multi-page listing's cover is only a thumbnail. Never claim it is the document.
        const coverOnly = isMenu && Number(item.description?.match(/(\d+) pages? listed/i)?.[1]) > 1
        const menuPages = group?.length ? group : isMenu && item.imageUrl && !coverOnly ? [item.imageUrl] : []
        if (isMenu && group?.length && menuGroups.length) return null
        const fallbackMenu = !menuPages.length && isMenu && sourceRef
          ? menuLinks.find(link => link.sourceChunks?.some(ref =>
              ref.sourceItemId === sourceRef.sourceItemId && ref.sourceVersion === sourceRef.sourceVersion))
          : undefined
        const menuLink = (fallbackMenu && diningAction(fallbackMenu)) ||
          (coverOnly && !group?.length && media?.menuUrl ? { label: 'Open full menu', href: media.menuUrl } : null)
        if (item.key === 'dining:menu' && menuGroups.length) return null
        const refMedia = sourceRef && space.diningMedia?.[sourceRef.sourceItemId]
        const attribution = item.key === 'dining:rating' && refMedia?.version === sourceRef?.sourceVersion && refMedia?.listingUrl && refMedia.provider
          ? { label: `Rated on ${refMedia.provider}`, href: refMedia.listingUrl } : null
        const action = attribution || menuLink || diningAction(item) || (item.key === 'dining:menu' && media?.menuUrl
          ? { label: 'Open menu', href: media.menuUrl } : null)
        const external = action?.href.startsWith('https://')
        const destination = item.key === 'dining:menu' || item.key === 'dining:book'
        return <div key={item.key} className={`dining-detail ${menuLink && !editor ? 'relative' : ''}`}>
        {menuPages.length ? <ReaderBook key={menuPages[0]} files={files(menuPages, item.title)}
          label={'Read ' + item.title.toLowerCase()} compact /> : !gallery && <SectionItemImage linked={!!menuLink} item={item} sectionType={type} imageFrame="aspect-[4/3] max-h-[132px] w-full" />}
        <div className="flex items-center justify-between gap-1">
          <InlineEditableText as="h4" value={item.title} ariaLabel={`${type} title`}
            onSave={value => editor?.updateSectionItem?.(type, item.key, { title: value })} />
          {!destination && imageButton(item)}
        </div>
        {item.key === 'dining:rating' && <DiningStars description={item.description} />}
        {!destination && <InlineEditableText as="p" value={item.description} ariaLabel={`${type} description`}
          onSave={value => editor?.updateSectionItem?.(type, item.key, { description: value })} />}
        {action && <a href={action.href} target={external ? '_blank' : undefined} rel="noopener noreferrer"
          className="mt-1 inline-flex min-h-9 items-center text-sm font-semibold underline underline-offset-4"
          aria-label={destination || menuLink ? item.title + ' · ' + action.label : action.label}>
          {menuLink && !editor && <span className="absolute inset-0 rounded-[inherit]" aria-hidden="true" />}
          {action.label} ↗
        </a>}
      </div>})}
      {gallery && externalMenus.size > 0 &&
        <div className="dining-detail">
          <h4>Menu</h4>
          <div className="flex flex-wrap gap-x-4">{Array.from(externalMenus, ([link, label]) =>
            <a key={link} href={link} target="_blank" rel="noopener noreferrer" className={actionClass}>{label} ↗</a>)}</div>
        </div>}
      {gallery && privateAddress && <div className="dining-detail">
        <h4>Address · Private</h4><p>{privateAddress}</p>
      </div>}
      {privateBookings?.map(link => <div key={link.id} className="dining-detail">
        <h4>Booking · Private</h4>
        <a href={link.url} target="_blank" rel="noopener noreferrer" className={actionClass}>{link.label} ↗</a>
      </div>)}
      {gallery && booking && <div className="dining-detail">
        <h4>Reservations</h4>
        <a href={booking} target="_blank" rel="noopener noreferrer" className={actionClass}>
          {media?.bookingUrl && booking !== media.listingUrl ? 'Book a table' : 'View booking options'}{media?.provider && ' on ' + media.provider} ↗
        </a>
      </div>}
      {gallery && offers.length > 0 && media?.listingUrl && <div className="dining-detail col-span-full">
        <h4>{offerType} {offers.length === 1 ? 'offer' : 'offers'}</h4>
        <ul className="mt-2 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {offers.map((offer, i) => offer.description && <li key={i}>
            <p>{offer.description}</p>
            {offer.validThrough && <p>Valid through {offer.validThrough.slice(0, 10)}</p>}
          </li>)}
        </ul>
        {offers.some(offer => offer.checkAvailability) && <p className="mt-2">{offerType === 'Dining' ? 'Eligibility and payment terms apply. Check current offers.' : 'Offers and fees can change. Confirm before booking.'}</p>}
        <a href={media.listingUrl} target="_blank" rel="noopener noreferrer" className={actionClass}>
          Check terms{media.provider && ' on ' + media.provider} ↗
        </a>
      </div>}
    </div>
  </PlaceholderSection>
}

function MockServices({
  title = "Services",
  items,
  sectionType = 'services',
  align,
  variant,
}: {
  title?: string
  items?: AppearancePreviewItem[]
  sectionType?: PreviewSectionType
  align?: 'left' | 'center' | 'right' | 'stretch'
  variant?: string | null
}) {
  const sectionEditor = useSectionEditor()
  if (items && items.length > 0) {
    const isGrid = variant === 'grid_2col' || variant === 'grid_3col'
    return (
      <PlaceholderSection title={title} sectionType={sectionType} align={align}>
        {isGrid ? (
          <div className={`grid gap-4 ${variant === 'grid_3col' ? 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3' : 'grid-cols-1 sm:grid-cols-2'}`}>
            {items.map((item, i) => (
              <div
                key={item.key || i}
                className="group relative flex flex-col justify-between p-5 rounded-[var(--presentation-radius)] bg-[var(--presentation-surface)] border border-[var(--presentation-border)] shadow-xs hover:border-[var(--presentation-accent)] transition-all"
              >
                <SectionItemImage item={item} sectionType={sectionType} />
                <div className="flex items-start justify-between gap-3 mb-3">
                  <span className="inline-flex items-center justify-center h-6 px-2.5 rounded-full text-xs font-semibold bg-[var(--presentation-accent-soft)] text-[var(--presentation-accent)]">
                    {String(i + 1).padStart(2, '0')}
                  </span>
                  {item.meta && (
                    <span className="text-xs text-[var(--presentation-muted)] font-mono">
                      {item.meta}
                    </span>
                  )}
                </div>
                <div className="flex-1">
                  {sectionEditor?.updateSectionItem ? (
                    <>
                      <InlineEditableText
                        as="div"
                        value={item.title}
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: val })}
                        ariaLabel="service title"
                        className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] text-base mb-2"
                      />
                      <InlineEditableText
                        as="div"
                        value={item.description}
                        placeholder="Add description…"
                        multiline
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: val })}
                        ariaLabel="service description"
                        className="text-[var(--presentation-text)] opacity-80 text-sm leading-relaxed"
                      />
                    </>
                  ) : (
                    <>
                      <div className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] text-base mb-2">
                        {item.title}
                      </div>
                      {item.description && (
                        <div className="text-[var(--presentation-text)] opacity-80 text-sm leading-relaxed">
                          {item.description}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="divide-y divide-[var(--presentation-border)] border-y border-[var(--presentation-border)]">
            {items.map((item, i) => (
              <div key={item.key || i} className="grid grid-cols-[32px_1fr] gap-4 py-5">
                <span className="text-xs text-[var(--presentation-accent)]">{String(i + 1).padStart(2, '0')}</span>
                <div className="flex min-w-0 items-start gap-4">
                  <SectionItemImage item={item} sectionType={sectionType} compact />
                  <div className="min-w-0 flex-1">
                  {sectionEditor?.updateSectionItem ? (
                    <>
                      <InlineEditableText
                        as="div"
                        value={item.title}
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: val })}
                        ariaLabel="service title"
                        className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] mb-2"
                      />
                      <InlineEditableText
                        as="div"
                        value={item.description}
                        placeholder="Add description…"
                        multiline
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: val })}
                        ariaLabel="service description"
                        className="text-[var(--presentation-text)] opacity-80 text-sm"
                      />
                    </>
                  ) : (
                    <>
                      <div className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] mb-2">{item.title}</div>
                      {item.description && <div className="text-[var(--presentation-text)] opacity-80 text-sm">{item.description}</div>}
                    </>
                  )}
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}
      </PlaceholderSection>
    )
  }
  return (
    <PlaceholderSection title={title} sectionType={sectionType} align={align}>
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {[1, 2].map(i => (
          <div key={i} className="p-5 rounded-[var(--presentation-radius)] bg-[var(--presentation-surface)] border border-[var(--presentation-border)] shadow-sm">
            <div className="w-8 h-8 rounded-full bg-[var(--presentation-muted)]/10 mb-3" />
            <div className="h-4 w-3/4 bg-[var(--presentation-muted)]/20 rounded mb-2" />
            <div className="h-3 w-1/2 bg-[var(--presentation-muted)]/10 rounded" />
          </div>
        ))}
      </div>
    </PlaceholderSection>
  )
}

function MockPortfolioItem({
  item: original,
  index,
  film,
  reel,
  sectionType,
}: {
  item: AppearancePreviewItem
  film?: GalleryVideo
  reel?: string
  index: number
  sectionType: PreviewSectionType
}) {
  const sectionEditor = useSectionEditor()
  const fileInputRef = useRef<HTMLInputElement>(null)
  const [failedImage, setFailedImage] = useState<string>()
  const item = original.imageUrl && failedImage === original.imageUrl ? { ...original, imageUrl: null } : original
  const textOnly = !film && !item.imageUrl
  const isFeatured = !textOnly && index === 0
  const [isUploading, setIsUploading] = useState(false)
  const tooltipText = item.imageUrl
    ? `Change image for ${item.title}`
    : `Add image for ${item.title}`

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0]
    if (!file || !sectionEditor?.uploadItemImage) return
    setIsUploading(true)
    try {
      await sectionEditor.uploadItemImage(sectionType, item.key, file)
    } finally {
      setIsUploading(false)
      if (fileInputRef.current) fileInputRef.current.value = ''
    }
  }

  const handleTriggerClick = () => {
    if (sectionEditor?.openImagePicker) {
      sectionEditor.openImagePicker({
        sectionType,
        itemKey: item.key,
        itemTitle: item.title,
        currentImageUrl: item.imageUrl,
      })
    } else {
      fileInputRef.current?.click()
    }
  }

  return (
    <div
      key={item.key || index}
      className={textOnly ? 'aura-portfolio-entry' : `aura-portfolio-card ${film ? 'aura-portfolio-film' : ''} group relative overflow-hidden rounded-[var(--presentation-radius)] border border-[var(--presentation-border)] transition-all duration-200 ${
        isFeatured ? 'col-span-2 row-span-2 min-h-[300px]' : 'min-h-[160px]'
      } aspect-square flex flex-col justify-between p-4 md:p-5`}
      style={{
        boxShadow: 'var(--presentation-card-shadow)',
        backgroundColor: item.imageUrl ? 'var(--presentation-canvas)' : 'var(--presentation-surface, rgba(255,255,255,0.03))',
      }}
    >
      {/* Background Image if set */}
      {film ? <GalleryFilm key={film.url} film={film} /> : item.imageUrl ? (
        <>
          <img
            src={item.imageUrl}
            onError={() => { if (item.automaticImage && item.imageUrl) setFailedImage(item.imageUrl) }}
            alt={item.title}
            className="absolute inset-0 h-full w-full object-cover transition-transform duration-500 group-hover:scale-105"
          />
          <div className="absolute inset-0 bg-gradient-to-t from-black/90 via-black/45 to-black/15 pointer-events-none" />
        </>
      ) : (
        /* Subtle modern card gradient when no background image */
        <div className="absolute inset-0 bg-[radial-gradient(ellipse_at_top_right,var(--presentation-accent-soft),transparent_70%)] opacity-50 pointer-events-none" />
      )}

      {!sectionEditor && !film && item.imageUrl && <GalleryViewer title={item.title} src={item.imageUrl} reel={reel} />}
      {!sectionEditor && item.source === 'grounded' && item.imageUrl && (
        <div className="absolute right-2 top-12 z-20">
          <PhotoQuestion photoKey={film ? 'film:' + film.id : 'item:' + item.key} src={item.imageUrl} title={item.title} />
        </div>
      )}
      {/* Top Header: Meta badge & Upload icon button */}
      <div className="aura-portfolio-tools relative z-10 flex items-start justify-between gap-2 w-full">
        {sectionEditor?.updateSectionItem ? (
          <InlineEditableText
            as="span"
            value={item.meta}
            placeholder={textOnly || item.key.startsWith('work:') ? '' : 'TAG'}
            onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { meta: val })}
            ariaLabel="portfolio tag"
            className={`inline-block rounded-md px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider backdrop-blur-sm ${
              item.imageUrl
                ? 'bg-white/20 text-white'
                : 'bg-[var(--presentation-accent-soft)] text-[var(--presentation-accent)]'
            }`}
          />
        ) : item.meta ? (
          <span
            className={`inline-block rounded-md px-2.5 py-1 text-[11px] font-semibold uppercase tracking-wider backdrop-blur-sm ${
              item.imageUrl
                ? 'bg-white/20 text-white'
                : 'bg-[var(--presentation-accent-soft)] text-[var(--presentation-accent)]'
            }`}
          >
            {item.meta}
          </span>
        ) : (
          <div />
        )}

        {(sectionEditor?.uploadItemImage || sectionEditor?.openImagePicker) && (
          <div className="portfolio-upload-trigger">
            <input
              ref={fileInputRef}
              type="file"
              accept="image/*"
              className="hidden"
              onChange={handleFileChange}
              aria-label={tooltipText}
            />
            <button
              type="button"
              onClick={handleTriggerClick}
              disabled={isUploading}
              data-tooltip={tooltipText}
              title={tooltipText}
              aria-label={tooltipText}
              className={`flex h-8 w-8 items-center justify-center rounded-lg border transition-all cursor-pointer ${
                item.imageUrl
                  ? 'border-white/30 bg-black/40 text-white hover:bg-black/60 hover:border-white/60'
                  : 'border-[var(--presentation-border)] bg-[var(--presentation-surface)] text-[var(--presentation-muted)] hover:text-[var(--presentation-text)] hover:border-[var(--presentation-accent)] hover:bg-[var(--presentation-accent-soft)] shadow-xs'
              }`}
            >
              {isUploading ? (
                <Loader2 size={14} className="animate-spin" />
              ) : (
                <ImagePlus size={14} />
              )}
            </button>
          </div>
        )}
      </div>

      {/* Bottom Content: Title & AI Generated Description / Alt Text */}
      <div className="aura-portfolio-caption relative z-10 flex flex-col gap-1.5 pt-2">
        {sectionEditor?.updateSectionItem ? (
          <>
            <InlineEditableText
              as="h4"
              value={item.title}
              onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: val })}
              ariaLabel="portfolio title"
              className={`font-[var(--presentation-heading-font)] font-semibold leading-tight ${
                isFeatured ? 'text-lg md:text-xl' : 'text-sm md:text-base'
              } ${item.imageUrl && !film ? 'text-white' : 'text-[var(--presentation-text)]'}`}
            />
            <InlineEditableText
              as="p"
              value={item.description}
              placeholder={item.key.startsWith('work:') ? '' : 'Add description…'}
              multiline
              onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: val })}
              ariaLabel="portfolio description"
              className={`leading-relaxed line-clamp-2 ${
                isFeatured ? 'text-xs md:text-sm max-w-md line-clamp-3' : 'text-xs'
              } ${item.imageUrl && !film ? 'text-white/80' : 'text-[var(--presentation-muted)]'}`}
            />
          </>
        ) : (
          <>
            <h4
              className={`font-[var(--presentation-heading-font)] font-semibold leading-tight ${
                isFeatured ? 'text-lg md:text-xl' : 'text-sm md:text-base'
              } ${item.imageUrl && !film ? 'text-white' : 'text-[var(--presentation-text)]'}`}
            >
              {item.title}
            </h4>

            {item.description && (
              <p
                className={`leading-relaxed line-clamp-2 ${
                  isFeatured ? 'text-xs md:text-sm max-w-md line-clamp-3' : 'text-xs'
                } ${item.imageUrl && !film ? 'text-white/80' : 'text-[var(--presentation-muted)]'}`}
              >
                {item.description}
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}

function MockPortfolio({ title = "Portfolio", items = [], films = [], postReels, align }: { postReels?: PublicSpace["postReels"]; films?: GalleryVideo[]; title?: string; items?: AppearancePreviewItem[]; align?: 'left' | 'center' | 'right' | 'stretch' }) {
  if (items.length || films.length) {
    const remaining = new Set(films)
    return (
      <PlaceholderSection title={title} sectionType="portfolio" align={align}>
        <div data-creator-work={items.some(item => item.key.startsWith('work:')) || undefined}
          data-creator-feed={items.some(item => /^(post|work):/.test(item.key)) || undefined}
          className={films.length || items.some(item => item.imageUrl) ? 'aura-portfolio-grid grid grid-cols-2 sm:grid-cols-3 gap-4' : 'aura-portfolio-list'}>
          {items.map((item, i) => {
            const film = films.find(video => remaining.has(video) && video.poster && video.poster === item.imageUrl)
            if (film) remaining.delete(film)
            return <MockPortfolioItem key={item.key || i} item={item} index={i} sectionType="portfolio" film={film} reel={postReels?.[item.key]} />
          })}
          {Array.from(remaining, film => (
            <figure key={film.id} className="aura-standalone-film min-w-0 self-start overflow-hidden rounded-[var(--presentation-radius)] border border-[var(--presentation-border)]">
              <GalleryFilm key={film.url} film={film} />
              <figcaption className="p-3 text-start font-semibold">{film.title}</figcaption>
            </figure>
          ))}
        </div>
      </PlaceholderSection>
    )
  }
  return (
    <PlaceholderSection title={title} sectionType="portfolio" align={align}>
      <div className="grid grid-cols-2 sm:grid-cols-3 gap-4">
        {[1, 2, 3].map(i => (
          <div key={i} className="aspect-square rounded-[var(--presentation-radius)] bg-[var(--presentation-muted)]/10 border border-[var(--presentation-border)]" />
        ))}
      </div>
    </PlaceholderSection>
  )
}

function MockProducts({
  title = "Products",
  items,
  sectionType = 'products',
  align,
  variant,
}: {
  title?: string
  items?: AppearancePreviewItem[]
  sectionType?: PreviewSectionType
  align?: 'left' | 'center' | 'right' | 'stretch'
  variant?: string | null
}) {
  const sectionEditor = useSectionEditor()
  if (items && items.length > 0) {
    const isGrid = variant === 'grid_2col' || variant === 'grid_3col'
    const plotCards = items.every(item => item.key.startsWith('plot:'))
    const leadPhoto = sectionType === 'products' && !plotCards && variant === 'grid_2col'
      && (items.length === 3 || items.length === 4) && items[0].imageUrl && items.slice(1).every(item => !item.imageUrl)
    const leadRows = items.length === 4 ? 'sm:row-span-3' : 'sm:row-span-2'
    return (
      <PlaceholderSection title={title} sectionType={sectionType} align={align}>
        {isGrid ? (
          <div className={`grid gap-4 ${plotCards ? 'grid-cols-2 lg:grid-cols-4' : variant === 'grid_3col' ? 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3' : 'grid-cols-1 sm:grid-cols-2'}`}>
            {items.map((item, i) => (
              <div
                key={item.key || i}
                className={`group relative flex flex-col justify-between p-5 rounded-[var(--presentation-radius)] bg-[var(--presentation-surface)] border border-[var(--presentation-border)] shadow-xs hover:border-[var(--presentation-accent)] transition-all ${leadPhoto && i === 0 ? leadRows : ''}`}
              >
                <SectionItemImage item={item} sectionType={sectionType}
                  imageFrame={leadPhoto && i === 0 ? 'mb-4 h-56 w-full sm:h-48 sm:grow sm:[&>img]:absolute sm:[&>img]:inset-0' : undefined} />
                <div hidden={plotCards && !item.meta} className="flex items-center justify-between gap-2 mb-3">
                  <span className="h-2.5 w-2.5 rounded-full bg-[var(--presentation-accent)] shrink-0" />
                  {item.meta && (
                    <span className="min-w-0 break-words text-xs text-[var(--presentation-muted)] font-mono">
                      {item.meta}
                    </span>
                  )}
                </div>
                <div className={leadPhoto && i === 0 ? 'flex-none' : 'flex-1'}>
                  {sectionEditor?.updateSectionItem ? (
                    <>
                      <InlineEditableText
                        as="div"
                        value={item.title}
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: val })}
                        ariaLabel="product title"
                        className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] text-base mb-2"
                      />
                      <InlineEditableText
                        as="div"
                        value={item.description}
                        placeholder="Add description…"
                        multiline
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: val })}
                        ariaLabel="product description"
                        className="text-[var(--presentation-text)] opacity-80 text-sm leading-relaxed"
                      />
                    </>
                  ) : (
                    <>
                      <div className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] text-base mb-2">
                        {item.title}
                      </div>
                      {item.description && (
                        <div className="text-[var(--presentation-text)] opacity-80 text-sm leading-relaxed">
                          {item.description}
                        </div>
                      )}
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        ) : (
          <div className="flex flex-col gap-3">
            {items.map((item, i) => (
              <div key={item.key || i} className="flex items-start gap-5 py-5 border-t border-[var(--presentation-border)] first:border-t-0">
                <span className="mt-1 h-2 w-2 rounded-full bg-[var(--presentation-accent)] shrink-0" />
                <SectionItemImage item={item} sectionType={sectionType} compact />
                <div className="min-w-0 flex-1">
                  {sectionType === 'products' && item.meta && <p className="mb-1 break-words text-xs font-semibold text-[var(--presentation-accent-ink)]">{item.meta}</p>}
                  {sectionEditor?.updateSectionItem ? (
                    <>
                      <InlineEditableText
                        as="div"
                        value={item.title}
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: val })}
                        ariaLabel="product title"
                        className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] mb-1"
                      />
                      <InlineEditableText
                        as="div"
                        value={item.description}
                        placeholder="Add description…"
                        multiline
                        onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: val })}
                        ariaLabel="product description"
                        className="text-[var(--presentation-text)] opacity-80 text-sm line-clamp-2"
                      />
                    </>
                  ) : (
                    <>
                      <div className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] mb-1">{item.title}</div>
                      {item.description && <div className="text-[var(--presentation-text)] opacity-80 text-sm line-clamp-2">{item.description}</div>}
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </PlaceholderSection>
    )
  }
  return (
    <PlaceholderSection title={title} sectionType={sectionType} align={align}>
      <div className="flex flex-col gap-3">
        {[1, 2].map(i => (
          <div key={i} className="flex items-center gap-4 p-4 rounded-[var(--presentation-radius)] bg-[var(--presentation-surface)] border border-[var(--presentation-border)] shadow-sm">
            <div className="w-12 h-12 rounded bg-[var(--presentation-muted)]/10 shrink-0" />
            <div className="flex-1">
              <div className="h-4 w-1/3 bg-[var(--presentation-muted)]/20 rounded mb-1.5" />
              <div className="h-3 w-1/4 bg-[var(--presentation-muted)]/10 rounded" />
            </div>
          </div>
        ))}
      </div>
    </PlaceholderSection>
  )
}

function MockLocation({
  title = "Location",
  items,
  sectionType = 'location',
  align,
}: {
  title?: string
  items?: AppearancePreviewItem[]
  sectionType?: PreviewSectionType
  align?: 'left' | 'center' | 'right' | 'stretch'
}) {
  const sectionEditor = useSectionEditor()
  if (items && items.length > 0) {
    return (
      <PlaceholderSection title={title} sectionType={sectionType} align={align}>
        <div className="py-5 border-y border-[var(--presentation-border)]">
          {items.map((item, i) => (
            <div key={item.key || i} className="mb-4 last:mb-0">
              <SectionItemImage item={item} sectionType={sectionType} />
              {sectionEditor?.updateSectionItem ? (
                <>
                  <InlineEditableText
                    as="div"
                    value={item.title}
                    onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: val })}
                    ariaLabel="location title"
                    className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] mb-1"
                  />
                  <InlineEditableText
                    as="div"
                    value={item.description}
                    placeholder="Add address or details…"
                    multiline
                    onSave={(val) => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: val })}
                    ariaLabel="location description"
                    className="text-[var(--presentation-text)] opacity-80 text-sm whitespace-pre-line"
                  />
                </>
              ) : (
                <>
                  <div className="font-[var(--presentation-heading-font)] font-medium text-[var(--presentation-text)] mb-1">{item.title}</div>
                  {item.description && <div className="text-[var(--presentation-text)] opacity-80 text-sm whitespace-pre-line">{item.description}</div>}
                </>
              )}
            </div>
          ))}
        </div>
      </PlaceholderSection>
    )
  }
  return (
    <PlaceholderSection title={title} sectionType={sectionType} align={align}>
      <div className="h-40 rounded-[var(--presentation-radius)] bg-[var(--presentation-muted)]/10 border border-[var(--presentation-border)] flex items-center justify-center text-[var(--presentation-muted)] text-sm font-medium">
        Map view
      </div>
    </PlaceholderSection>
  )
}

function MockFeatured({
  title = "Featured",
  items,
  sectionType = 'featured',
  align,
}: {
  title?: string
  items?: AppearancePreviewItem[]
  sectionType?: PreviewSectionType
  align?: 'left' | 'center' | 'right' | 'stretch'
}) {
  const sectionEditor = useSectionEditor()
  const isRight = align === 'right'
  if (items && items.length > 0) {
    return (
      <PlaceholderSection title={title} sectionType={sectionType} align={align}>
        <div className={`aura-featured-grid ${isRight ? 'text-right' : 'text-left'}`} data-count={items.length}>
          {items.map(item => (
            <figure key={item.key} className="aura-featured-item">
              <SectionItemImage item={item} sectionType={sectionType} imageFrame="aura-featured-photo" />
              <figcaption className="min-w-0 space-y-1.5">
                {sectionEditor?.updateSectionItem ? (
                  <>
                    <InlineEditableText as="div" value={item.title}
                      onSave={value => sectionEditor.updateSectionItem?.(sectionType, item.key, { title: value })}
                      ariaLabel="featured title" className="aura-featured-title" />
                    <InlineEditableText as="div" value={item.description} multiline placeholder="Add description…"
                      onSave={value => sectionEditor.updateSectionItem?.(sectionType, item.key, { description: value })}
                      ariaLabel="featured description" className="aura-featured-description" />
                  </>
                ) : (
                  <>
                    <h4 className="aura-featured-title">{item.title}</h4>
                    {item.description && <p className="aura-featured-description">{item.description}</p>}
                  </>
                )}
              </figcaption>
            </figure>
          ))}
        </div>
      </PlaceholderSection>
    )
  }
  return (
    <PlaceholderSection title={title} sectionType={sectionType} align={align}>
      <div className="p-8 rounded-[var(--presentation-radius)] bg-[var(--presentation-accent-soft)] border border-[var(--presentation-accent)]/20 text-center">
        <div className="h-5 w-1/2 bg-[var(--presentation-accent)]/30 rounded mx-auto mb-3" />
        <div className="h-3 w-3/4 bg-[var(--presentation-accent)]/20 rounded mx-auto" />
      </div>
    </PlaceholderSection>
  )
}

interface AuraIntroProps {
  enquiry?: (signal: AbortSignal) => Promise<string>
  space: PublicSpace
  presentation: SpacePresentationConfig
  headerIdentity?: boolean
  heroAssetUrl?: string
  heroAssetAltText?: string
  onSelectPrompt: (text: string) => void
  onIdentityVisibilityChange: (isVisible: boolean) => void
  previewContent?: AppearancePreviewContent
}

export function AuraIntro({ enquiry, space, presentation, headerIdentity, heroAssetUrl, heroAssetAltText = '', onSelectPrompt, onIdentityVisibilityChange, previewContent }: AuraIntroProps) {
  const sectionEditor = useSectionEditor()
  const [confirmation, setConfirmation] = useState<SectionConfirmation | null>(null)
  const editableTypes = ['services', 'portfolio', 'products', 'location', 'featured']
  const { ref: identityRef, inView: identityVisible } = useInView({
    threshold: 0.05,
    rootMargin: "-56px 0px 0px 0px", // Account for the sticky header height
  })

  useEffect(() => {
    onIdentityVisibilityChange(identityVisible)
  }, [identityVisible, onIdentityVisibilityChange])

  const intro = useRef<HTMLDivElement>(null)
  useEffect(() => {
    const root = intro.current
    const hero = root?.querySelector<HTMLElement>('[data-profile-hero]')
    const viewport = root?.parentElement
    if (!root || !hero || !viewport || !['syllabus', 'exhibition', 'panorama'].includes(root.dataset.identityLayout || '')) return
    // Measure inside Studio's frame, not the scaled editor. Compact once per viewport.
    let size = ''
    const review = () => {
      const next = viewport.clientWidth + 'x' + viewport.clientHeight
      if (size !== next) {
        delete root.dataset.compactOpening
        size = next
      }
      if (root.dataset.compactOpening || !viewport.clientHeight) return
      if (hero.offsetHeight > viewport.clientHeight * .62 || hero.scrollWidth > root.clientWidth) {
        root.dataset.compactOpening = 'true'
      }
    }
    const observer = new ResizeObserver(review)
    observer.observe(viewport)
    observer.observe(hero)
    review()
    return () => { observer.disconnect(); delete root.dataset.compactOpening }
  }, [presentation.sections, headerIdentity, heroAssetUrl])

  const openingPadding = {
    minimal: 'pt-4 md:pt-[min(20vh,60px)]',
    visual: 'pt-4 md:pt-[min(8vh,32px)]',
    services: 'pt-4 md:pt-[min(11vh,40px)]',
    local: 'pt-4 md:pt-[min(11vh,40px)]',
    balanced: 'pt-4 md:pt-[min(13vh,48px)]',
  }[presentation.landingEmphasis]

  const priorityByEmphasis: Partial<Record<SpacePresentationConfig['landingEmphasis'], string[]>> = {
    services: ['identity', 'services', 'products'],
    visual: ['identity', 'portfolio', 'featured'],
    local: ['identity', 'location', 'featured'],
  }
  const shop = presentation.chatStyle === 'products'
  const priority = shop && !presentation.manualSectionOrder ? ['identity', 'products'] : presentation.manualSectionOrder ? [] : priorityByEmphasis[presentation.landingEmphasis] || []
  const interactive = !space.isSubspace && presentation.chatStyle === 'profile2'
    && presentation.sections.some(row => row.type === 'identity' && row.visible)
  const profileLinks = space.socialLinks?.length ? <ProfileLinks links={space.socialLinks} labels={space.profileLinkLabels} enquiry={enquiry} compact={interactive} /> : null
  const manualSections = <CustomSections sections={presentation.customSections} space={space} />
  const recentPosts = presentation.dynamicPosts && !space.isSubspace && space.recentPosts?.length
    ? <RecentPosts posts={space.recentPosts} /> : null
  const upcomingIndex = presentation.sections.filter(section => section.visible).findIndex(section => section.type === 'upcoming_events')
  const upcomingSection = presentation.sections.find(section => section.type === 'upcoming_events' && section.visible)
  const visibleSections = presentation.sections
    .filter(section => section.type !== 'upcoming_events')
    .filter((section) => section.visible || (sectionEditor && editableTypes.includes(section.type)))
    .map((section, originalIndex) => ({ section, originalIndex }))
    .sort((a, b) => {
      const aPriority = priority.indexOf(a.section.type)
      const bPriority = priority.indexOf(b.section.type)
      if (aPriority >= 0 || bPriority >= 0) return (aPriority < 0 ? 99 : aPriority) - (bPriority < 0 ? 99 : bPriority)
      return a.originalIndex - b.originalIndex
    })
    .map(({ section }) => section)

  // Preserve emphasis ordering for existing sections while honoring the event position.
  if (upcomingSection) visibleSections.splice(Math.max(0, upcomingIndex), 0, upcomingSection)

  if (space.isSubspace && !headerIdentity && previewContent && visibleSections.some(s => s.visible && s.type === 'identity')) {
    const active = new Set(visibleSections.filter(s => s.visible).map(s => s.type))
    previewContent = distinctHighlights(space, {
      ...previewContent, sections: previewContent.sections.filter(s => active.has(s.type)),
    })
  }

  const plots = previewContent?.sections.find(s => s.type === 'products')?.items.filter(item => item.key.startsWith('plot:')) || []
  const diningKeys = new Set(previewContent?.sections
    .filter(section => visibleSections.some(current => current.visible && current.type === section.type))
    .flatMap(section => section.items.map(item => item.key)))
  const diningMenu = [...diningKeys].some(key => key.startsWith('dining:menu-'))
  const diningPrompts = [
    ...(diningKeys.has('dining:address') ? ['Where is the restaurant?'] : []),
    ...(diningKeys.has('dining:cost') ? ['What’s the approximate cost for two?'] : []),
    ...(diningKeys.has('dining:access') ? ['What accessibility and seating details are listed?'] : []),
    ...(diningKeys.has('dining:dishes') ? ['What dishes does the listing highlight?'] : []),
  ]
  const prompts = plots.length ? [
    `What is the area of ${plots[plots.length - 1].title}?`,
    ...(plots.length > 1 ? [`Compare ${plots[0].title} and ${plots[plots.length - 1].title}.`] : []),
    'Where is the project located?',
  ] : space.promptStarters?.length ? space.promptStarters : diningPrompts.length ? diningPrompts : space.promptStarters

  const sectionSource = (items?: AppearancePreviewItem[]) => items?.some((item) => item.source === 'grounded') ? 'grounded' as const : 'example' as const

  const contentLayout = presentation.contentLayout || 'center'
  const isLeft = contentLayout === 'left'
  const isRight = contentLayout === 'right'
  const isStretch = contentLayout === 'stretch'

  const containerAlignClass = isLeft
    ? 'items-start text-left'
    : isRight
    ? 'items-end text-right'
    : isStretch
    ? 'items-stretch text-left'
    : 'items-center text-center'

  const sectionAlignSelf = isLeft
    ? 'self-start mr-auto'
    : isRight
    ? 'self-end ml-auto'
    : isStretch
    ? 'self-stretch w-full'
    : 'self-center mx-auto'

  // Leave any sections the owner placed above the profile in their original order.
  const identityIndex = interactive ? visibleSections.findIndex(row => row.type === 'identity') : -1
  const renderedSections = visibleSections.map((section, index) => {
    const renderSection = () => {
      const previewSection = previewContent?.sections.find(s => s.type === section.type)
      const items = previewSection?.items
      const title = previewSection?.heading

      if (section.type === 'identity') {
        if (headerIdentity || interactive) return null
        if (space.isSubspace || shop) return <div key={section.type} ref={identityRef} className={`w-full ${sectionAlignSelf}`} style={{ maxWidth: 'var(--presentation-content-width)' }}><SubspaceLanding key={space.id || space.handle} space={space} presentation={presentation} artworkUrl={heroAssetUrl} artworkAlt={heroAssetAltText} /></div>
        const hasSideImage = heroAssetUrl && presentation.hero.layout !== 'centered'
        const profileCover = presentation.chatStyle === 'profile' && presentation.hero.layout === 'centered'
        const artwork = heroAssetUrl && !profileCover ? <img src={heroAssetUrl} alt={heroAssetAltText} className="max-h-[min(440px,45vh)] w-auto max-w-full justify-self-center rounded-[var(--presentation-radius)] object-contain" /> : null
        const identityAlign = hasSideImage
          ? 'start'
          : (isRight ? 'end' : (isLeft || isStretch ? 'start' : 'center'))

        return (
          <div
            key={section.type}
            ref={identityRef}
            data-profile-hero=""
            className={`w-full ${sectionAlignSelf} ${
              hasSideImage
                ? 'aura-intro-side-hero grid min-w-0 grid-cols-1 items-center gap-4'
                : `flex flex-col gap-4 ${
                    isRight
                      ? 'items-end text-right'
                      : isLeft || isStretch
                      ? 'items-start text-left'
                      : 'items-center justify-center'
                  }`
            }`}
            style={{ maxWidth: 'var(--presentation-content-width)' }}
          >
            {presentation.hero.layout === 'image_left' && artwork}
            <IdentityBlock space={space} align={identityAlign} density={presentation.visualDensity} emphasis={presentation.landingEmphasis} />
            {presentation.hero.layout !== 'image_left' && artwork}
          </div>
        )
      }
      if (section.type === 'upcoming_events') return !space.isSubspace ? <UpcomingEvents key={section.type} onAsk={onSelectPrompt} events={space.upcomingEvents || []} /> : null
      if (shop && section.type === 'products') {
        return <ProductCatalog key={section.type} products={space.catalog || []} title={title} editing={!!sectionEditor}
          controls={sectionEditor && <button type="button" aria-label="Hide products" className="p-2" onClick={() => sectionEditor.toggle('products')}><EyeOff size={16} /></button>} />
      }
      if (previewSection && items?.length && items.every(item => item.key.startsWith('dining:'))) {
        const type = previewSection.type
        return <Fragment key={type}>
          {type === 'products' && diningMenu && (space.presentationConfig?.reader || space.readerResources?.length || !space.diningMedia?.[items[0].sourceChunks?.[0]?.sourceItemId || '']?.menus.all) && <CollectionReader space={space} />}
          <PreviewSection type={type} source={sectionSource(items)} index={index}>
            <DiningSection hasBookingCard={diningKeys.has('dining:book')} menuLinks={previewContent?.sections.flatMap(section =>
              section.items.filter(item => item.key === 'dining:menu')) ?? []} space={space} separateMenus={diningMenu} title={title || type} type={type} items={items} align={contentLayout} />
          </PreviewSection>
        </Fragment>
      }
      if (section.type === 'services') return previewSection ? <PreviewSection key={section.type} type={section.type} source={sectionSource(items)} index={index}><MockServices title={title} items={items} sectionType="services" align={contentLayout} variant={section.variant} /></PreviewSection> : null
      if (section.type === 'portfolio') {
        const ids = presentation.galleryVideoIds ?? previewSection?.galleryVideoIds
        const films = space.galleryVideos?.filter(film => !ids || ids.includes(film.id))
        return (previewSection || films?.length) ? <PreviewSection key={section.type} type={section.type} source={sectionSource(items)} index={index}><MockPortfolio title={title} postReels={space.postReels} films={films} items={items} align={contentLayout} /></PreviewSection> : null
      }
      if (section.type === 'products' && diningMenu) return (
        <Fragment key={section.type}>
          <CollectionReader space={space} />
          {previewSection && <PreviewSection type={section.type} source={sectionSource(items)} index={index}><MockProducts title={title} items={items} sectionType="products" align={contentLayout} variant={section.variant} /></PreviewSection>}
        </Fragment>
      )
      if (section.type === 'products') return previewSection ? <PreviewSection key={section.type} type={section.type} source={sectionSource(items)} index={index}><MockProducts title={title} items={items} sectionType="products" align={contentLayout} variant={section.variant} /></PreviewSection> : null
      if (section.type === 'location') return previewSection ? <PreviewSection key={section.type} type={section.type} source={sectionSource(items)} index={index}><MockLocation title={title} items={items} sectionType="location" align={contentLayout} /></PreviewSection> : null
      if (section.type === 'featured') return previewSection ? <PreviewSection key={section.type} type={section.type} source={sectionSource(items)} index={index}><MockFeatured title={title} items={items} sectionType="featured" align={contentLayout} /></PreviewSection> : null
      if (section.type === 'prompt_starters') return <PromptStarters key={section.type} prompts={space.isSubspace ? subspacePrompts(space) : prompts} onSelect={onSelectPrompt} align={space.isSubspace ? 'left' : contentLayout} />
      return null
    }
    if (shop && section.type === 'products' && section.visible) return renderSection()
    if (sectionEditor && editableTypes.includes(section.type)) {
      const type = section.type as PreviewSectionType
      const label = type === 'portfolio' ? 'Selected work' : type
      const visibilityTip = section.visible ? 'Hide this section. You can unhide it later.' : 'Unhide this section to restore its content and build with AI.'
      const buildTip = 'Build or rebuild this section with AI using your approved Space details. Review the draft before applying.'
      const controls = <>
        <div className="appearance-section-icons">
          <button type="button" data-tooltip={visibilityTip} title={visibilityTip} onClick={() => {
            setConfirmation({ action: section.visible ? 'hide' : 'unhide', label, confirm: () => sectionEditor.toggle(type) })
          }} aria-label={`${section.visible ? 'Hide' : 'Unhide'} ${type}`}>{section.visible ? <EyeOff size={16} /> : <Eye size={16} />}</button>
          {section.visible && <button type="button" data-tooltip={buildTip} title={buildTip} aria-label={`Pull data for ${type} with AI`} disabled={sectionEditor.generating} onClick={() => {
            setConfirmation({ action: 'build', label, confirm: () => sectionEditor.build(type) })
          }}><RotateCw size={16} /></button>}
        </div>
        {section.visible && previewContent?.sections.find((item) => item.type === type)?.items.some((item) => item.source === 'example') && <span className="ml-auto text-[10px] font-semibold uppercase tracking-[.14em] text-[var(--presentation-muted)] opacity-70">Example layout</span>}
      </>
      return <SectionHeadingControls.Provider key={type} value={controls}>
        <div className={`appearance-editable-section ${sectionAlignSelf}`}>
          {section.visible ? renderSection() : <PlaceholderSection title={label} align={contentLayout}><div className="appearance-hidden-section">Hidden · Unhide to restore this section</div></PlaceholderSection>}
        </div>
      </SectionHeadingControls.Provider>
    }
    if (section.type === 'identity') {
      return <Fragment key={section.type}>
        {renderSection()}
        {interactive && <CollectionReader space={space} leading />}
        {manualSections}
        {recentPosts}
      </Fragment>
    }
    return renderSection()
  })
  const trailingSections = <>
      {presentation.showSubspaces && !space.isSubspace && !!space.subspaceCards?.length &&
        <SubspaceCards cards={space.subspaceCards} />}
      {!diningMenu && <CollectionReader space={space} />}
  </>
  return (
    <div ref={intro} data-shop={shop || undefined} data-identity-layout={space.isSubspace || shop || interactive ? undefined : visibleSections.find(section => section.type === 'identity')?.variant} data-header-identity={headerIdentity || undefined} data-gallery-layout={presentation.galleryLayout} data-heading-font={presentation.headingFont} className={`aura-intro w-full min-w-0 flex flex-col ${containerAlignClass} px-[clamp(16px,4vw,48px)] pb-8 ${space.isSubspace ? 'pt-6 sm:pt-10' : headerIdentity ? 'pt-4' : openingPadding}`}>
      {!interactive && profileLinks}
      {!interactive && <CollectionReader space={space} leading />}
      {!visibleSections.some(section => section.type === 'identity') && <>{manualSections}{recentPosts}</>}
      {interactive ? <>
        {renderedSections.slice(0, identityIndex)}
        <ProfileDeck key={space.id || space.handle} space={space} links={profileLinks}
          identityRef={identityRef} onAsk={onSelectPrompt} content={previewContent}
          prompts={visibleSections.some(s => s.type === 'prompt_starters' && s.visible) ? prompts : undefined}>
          <div className={`yp-sections flex flex-col ${containerAlignClass}`}>
            {renderedSections.slice(identityIndex)}
            {trailingSections}
          </div>
        </ProfileDeck>
      </> : <>{renderedSections}{trailingSections}</>}
      {sectionEditor && <SectionConfirmDialog request={confirmation} onClose={() => setConfirmation(null)} />}
    </div>
  )
}
