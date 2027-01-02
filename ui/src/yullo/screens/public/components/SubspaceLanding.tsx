import { useState } from 'react'
import { ArrowUpRight, CalendarDays, Clock3, MapPin } from 'lucide-react'
import type { PublicSpace } from '../../../services/aura/types'
import { SubspaceInfo } from '../../../forms/subspaces/SubspaceInfo'
import { OverviewMarkdown } from '../../../forms/subspaces/OverviewMarkdown'
import type { SpacePresentationConfig } from '../../appearance/presentation/schema'
import { LocationMapPreview } from '../../../forms/LocationMapPreview'
import { useSectionEditor } from '../../appearance/preview/SectionEditorContext'
import type { AppearancePreviewContent, AppearancePreviewItem } from '../../appearance/preview/types'

const normalized = (value?: string | null) =>
  (value || '').normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{N}+%]+/gu, ' ').trim()

// Filter the projection only. Keep original items available if the owner hides the identity.
export function distinctHighlights(space: PublicSpace, content: AppearancePreviewContent) {
  const fields = space.subspaceFields?.details || []
  const values = [space.description, space.pageDetails?.locationLabel, ...fields.map(field => field.value)]
    .map(normalized).filter(Boolean)
  const filler = /^(a|an|the|by|featuring|suitable|for|ages?|and|up)$/
  const meaningful = (text: string) => text.split(' ').filter(word => !filler.test(word)).join(' ')
  const known = values.map(value => ' ' + meaningful(value) + ' ')
  const name = normalized(space.displayName)
  const seen = new Set<string>()
  function keep(item: AppearancePreviewItem) {
    if (item.source !== 'grounded' || (!item.automaticImage && (item.assetId || item.imageUrl))) return true
    const title = normalized(item.title)
    const body = normalized([item.description, item.meta].filter(Boolean).join(' '))
    if (!item.description && title === name && item.meta && space.pageDetails?.startsAt &&
        Date.parse(item.meta) === Date.parse(space.pageDetails.startsAt)) return false
    if (!body && space.bookingLinks?.some(link => link.id === item.sourceEntityId && normalized(link.label) === title)) return false
    const key = title + '|' + body
    if (seen.has(key)) return false
    seen.add(key)
    if (body && body === normalized(space.pageDetails?.locationLabel) && (title === name + ' venue' || title === name || title === 'location')) return false
    const field = fields.find(f => normalized(f.label) === title.replace(/ (offered|available)$/, ''))
    if (field) {
      const value = normalized(field.value)
      if (body === value) return false
      // Keep any new qualifiers, amounts or restrictions in the generated copy.
      const words = meaningful(body.replace(/^(?:the )?\w+ (?:will be |is )?(?:conducted|offered|available) in /, ''))
      if (value.endsWith('+') && /\band up$/.test(body) && words + '+' === value) return false
      if (words.length >= 4 && known.some(text => text.includes(' ' + words + ' '))) return false
    }
    return true
  }
  return { ...content, sections: content.sections.flatMap(section => {
    const items = section.items.filter(keep)
    return items.length || !section.items.length || section.galleryVideoIds?.length ? [{ ...section, items }] : []
  }) }
}

function secureUrl(value?: string | null) {
  try {
    const url = new URL(value || '')
    return url.protocol === 'https:' && !url.username && !url.password ? url.href : undefined
  } catch { return undefined }
}

export function subspacePrompts(space: PublicSpace): string[] {
  if (space.promptStarters?.length) return space.promptStarters
  const type = space.pageDetails?.spaceType
  return type === 'event' ? ['Tell me about this event', 'What should I know before attending?']
    : type === 'service' ? ['What does this service include?', 'How can I get started?']
    : ['Tell me more', 'What are the key details?']
}

export function SubspaceLanding({ space, presentation, artworkUrl, artworkAlt = '' }: { space: PublicSpace; presentation: SpacePresentationConfig; artworkUrl?: string; artworkAlt?: string }) {
  const editor = useSectionEditor()
  const [expanded, setExpanded] = useState(false)
  const [failedImage, setFailedImage] = useState<string>()
  const publicDetails = space.pageDetails
  const ownerDetails = editor?.pageDetailsPreview
  const venue = publicDetails
  const details = {
    ...publicDetails,
    startsAt: publicDetails?.startsAt ?? ownerDetails?.startsAt,
    endsAt: publicDetails?.endsAt ?? ownerDetails?.endsAt,
    locationLabel: venue?.locationLabel,
    locationUrl: venue?.locationUrl,
    latitude: venue?.latitude,
    longitude: venue?.longitude,
    isRemote: venue?.isRemote,
  }
  const privateStart = !publicDetails?.startsAt && Boolean(ownerDetails?.startsAt)
  const privateEnd = !publicDetails?.endsAt && Boolean(ownerDetails?.endsAt)
  const type = details.spaceType || 'other'
  const label = details?.typeLabel || (type === 'posting' ? 'Post' : type === 'other' ? 'Details' : type.charAt(0).toUpperCase() + type.slice(1))
  const description = space.description.trim()
  const hasOverview = description.length > 220 || description.includes('\n')
  const longDescription = description.length > 1200
  const rawStart = details?.startsAt
  const start = rawStart ? new Date(rawStart) : null
  const validStart = start && !Number.isNaN(start.getTime()) ? start : null
  const end = details.endsAt ? new Date(details.endsAt) : null
  const validEnd = end && !Number.isNaN(end.getTime()) ? end : null
  const publicActions = (space.bookingLinks || []).map(link => ({ ...link, visibleOnPage: true }))
  const publicIds = new Set(publicActions.map(link => link.id))
  const actions = [...publicActions, ...(editor?.bookingPreview || []).filter(link => !publicIds.has(link.id))]
    .filter(link => secureUrl(link.url) && link.label.trim())
  const [primary, ...otherActions] = actions
  const locationUrl = secureUrl(details?.locationUrl)
  const hasArtwork = artworkUrl && artworkUrl !== failedImage
  const hasDetails = Boolean(validStart || validEnd || details?.locationLabel || space.subspaceFields?.price_amount != null || space.subspaceFields?.details.length)
  const panelHasContent = hasDetails || Boolean(primary)
  const split = presentation.hero.layout === 'image_left' || presentation.hero.layout === 'image_right'
  const imageRight = presentation.hero.layout === 'image_right'
  const compact = presentation.visualDensity === 'minimal'
  const alignment = presentation.contentLayout === 'center' ? 'text-center' : presentation.contentLayout === 'right' ? 'text-right' : 'text-left'

  const shop = presentation.chatStyle === 'products'
  const overlapping = Boolean(!shop && hasArtwork && panelHasContent && split)
  const overview = hasOverview ? <section className={`order-3 min-w-0 space-y-4 ${overlapping ? imageRight ? 'min-[800px]:pl-6' : 'min-[800px]:pr-6' : 'max-w-3xl'}`}>
    <h2 className="text-xl font-semibold">Overview</h2>
    <OverviewMarkdown text={description} className={`text-base text-[var(--presentation-text)] ${longDescription && !expanded ? 'max-h-80 overflow-hidden' : ''}`} />
    {longDescription && <button type="button" aria-expanded={expanded} onClick={() => setExpanded(value => !value)} className="min-h-11 text-sm font-semibold text-[var(--presentation-accent-ink)] underline underline-offset-4">{expanded ? 'Show less' : 'Read more'}</button>}
  </section> : null

  return <article className={`w-full ${compact ? 'space-y-5' : 'space-y-7'}`}>
    {shop ? <header className="yc-cover">
      {hasArtwork && <img src={artworkUrl} referrerPolicy="no-referrer" alt={artworkAlt} onError={() => setFailedImage(artworkUrl)}
        style={{objectPosition: 'center ' + (presentation.profileImagePosition ?? 35) + '%'}} />}
      <span>@{space.handle}</span>
      <h1>{space.displayName}</h1>
      {description && !hasOverview && <p>{description}</p>}
    </header> : <header className={`space-y-3 ${alignment}`}>
      <span className="inline-flex rounded-full bg-[var(--presentation-accent-soft)] px-3 py-1 text-xs font-semibold text-[var(--presentation-accent-ink)]">{label}</span>
      <h1 className="break-words text-[clamp(30px,4.5vw,48px)] leading-tight" style={{ fontFamily: 'var(--presentation-heading-font)', fontWeight: 'var(--presentation-heading-weight)', letterSpacing: 'var(--presentation-heading-tracking)' }}>{space.displayName}</h1>
      {description && !hasOverview && <OverviewMarkdown text={description} className="max-w-3xl text-base text-[var(--presentation-text)]" />}
    </header>}

    {(!shop || hasOverview || panelHasContent) && <div className={`grid items-start gap-6 ${overlapping ? imageRight ? 'min-[800px]:grid-cols-[minmax(260px,0.7fr)_minmax(0,1.3fr)]' : 'min-[800px]:grid-cols-[minmax(0,1.3fr)_minmax(260px,0.7fr)]' : ''}`}>
      {/* Desktop keeps overview under artwork; mobile inserts details between them. */}
      <div className={`contents ${overlapping ? `min-[800px]:block min-[800px]:space-y-7 ${imageRight ? 'min-[800px]:order-2' : 'min-[800px]:order-1'}` : ''}`}>
        {!shop && hasArtwork && <figure className="order-1 min-w-0">
          <img src={artworkUrl} alt={artworkAlt || `${space.displayName} artwork`} onError={() => setFailedImage(artworkUrl)} className={`${compact ? 'max-h-[360px]' : presentation.visualDensity === 'expressive' ? 'max-h-[600px]' : 'max-h-[520px]'} h-auto w-full rounded-[var(--presentation-radius)] object-contain object-left-top`} />
        </figure>}
        {overview}
      </div>
      {!!panelHasContent && <aside aria-label={`${label} details`} className={`relative z-10 order-2 space-y-5 rounded-[var(--presentation-radius)] border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-5 text-left shadow-[0_12px_40px_-24px_rgba(0,0,0,0.35)] sm:p-6 ${hasArtwork && !shop ? '-mt-10 mx-3 min-[800px]:mx-0' : ''} ${overlapping ? imageRight ? 'min-[800px]:order-1 min-[800px]:-mr-10 min-[800px]:mt-8' : 'min-[800px]:order-2 min-[800px]:-ml-10 min-[800px]:mt-8' : hasArtwork ? 'min-[800px]:-mt-10 min-[800px]:mx-5' : ''}`}>
        <h2 className="text-base font-semibold">{label} details</h2>
        {(privateStart || privateEnd) && <p className="rounded-lg border border-[var(--presentation-border)] bg-[var(--presentation-surface)] px-3 py-2 text-xs leading-relaxed text-[var(--presentation-muted)]">Studio preview only · Details marked private stay hidden from visitors.</p>}
        {(validStart || validEnd || details?.locationLabel) && <dl className="grid gap-5 text-sm min-[420px]:grid-cols-2">
          {validStart && <>
            <div className="flex gap-3"><CalendarDays size={19} className="shrink-0 text-[var(--presentation-accent-ink)]" aria-hidden="true" /><div><dt className="text-xs text-[var(--presentation-muted)]">Date{privateStart && <span className="ml-2 text-[10px]">Private</span>}</dt><dd className="mt-1 font-medium">{validStart.toLocaleDateString(undefined, { dateStyle: 'long' })}</dd></div></div>
            <div className="flex gap-3"><Clock3 size={19} className="shrink-0 text-[var(--presentation-accent-ink)]" aria-hidden="true" /><div><dt className="text-xs text-[var(--presentation-muted)]">Start time{privateStart && <span className="ml-2 text-[10px]">Private</span>}</dt><dd className="mt-1 font-medium">{validStart.toLocaleTimeString(undefined, { hour: 'numeric', minute: '2-digit', hour12: true, timeZoneName: 'short' })}</dd></div></div>
          </>}
          {validEnd && <div className="flex gap-3 min-[420px]:col-span-2"><Clock3 size={19} className="shrink-0 text-[var(--presentation-accent-ink)]" aria-hidden="true" /><div><dt className="text-xs text-[var(--presentation-muted)]">Ends{privateEnd && <span className="ml-2 text-[10px]">Private</span>}</dt><dd className="mt-1 font-medium">{validEnd.toLocaleString(undefined, { year: 'numeric', month: 'short', day: 'numeric', hour: 'numeric', minute: '2-digit', hour12: true, timeZoneName: 'short' })}</dd></div></div>}
          {details?.locationLabel && <div className="flex gap-3 min-[420px]:col-span-2"><MapPin size={19} className="shrink-0 text-[var(--presentation-accent-ink)]" aria-hidden="true" /><div className="min-w-0"><dt className="text-xs text-[var(--presentation-muted)]">Location</dt><dd className="mt-1 break-words font-medium">{locationUrl ? <a href={locationUrl} target="_blank" rel="noopener noreferrer" className="underline underline-offset-4">{details.locationLabel}</a> : details.locationLabel}</dd></div></div>}
        </dl>}
        {details?.locationLabel && !details.isRemote && <LocationMapPreview name={`${space.displayName} location`} address={details.locationLabel} latitude={details.latitude} longitude={details.longitude} />}
        {space.subspaceFields?.price_amount != null && <p className="text-xs font-medium text-[var(--presentation-muted)]">Price</p>}
        <SubspaceInfo fields={space.subspaceFields} />
        {primary && <div className={`space-y-2 ${hasDetails ? 'border-t border-[var(--presentation-border)] pt-4' : ''}`}>
          <a href={primary.url} target="_blank" rel="noopener noreferrer" className="inline-flex min-h-11 w-fit max-w-full items-center justify-center gap-2 rounded-lg border border-[var(--presentation-accent-ink)] bg-[var(--presentation-accent)] px-4 py-2.5 text-center text-sm font-semibold text-[var(--presentation-accent-contrast)] transition-opacity hover:opacity-90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--presentation-accent)]"><span className="min-w-0 break-words">{primary.label}</span><ArrowUpRight size={16} className="shrink-0" aria-hidden="true" /></a>
          {!primary.visibleOnPage && <p className="text-xs leading-relaxed text-[var(--presentation-muted)]">Studio preview only · Hidden from visitors</p>}
        </div>}
        {!!otherActions.length && <div className="flex flex-wrap gap-4 text-sm">{otherActions.map(link => <div key={link.id}><a href={link.url} target="_blank" rel="noopener noreferrer" className="text-[var(--presentation-accent-ink)] underline underline-offset-4">{link.label}</a>{!link.visibleOnPage && <p className="mt-1 text-xs text-[var(--presentation-muted)]">Studio preview only</p>}</div>)}</div>}
      </aside>}
    </div>}
  </article>
}
