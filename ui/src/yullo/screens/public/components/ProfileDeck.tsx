import { useEffect, useRef, useState, type ReactNode, type Ref } from 'react'
import { ArrowDown, ArrowUpRight, Bookmark, Check, ChevronLeft, ChevronRight, Image, Layers, Quote, X } from 'lucide-react'
import type { CustomSection } from '../../appearance/presentation/schema'
import type { AppearancePreviewContent } from '../../appearance/preview/types'
import type { PublicSpace } from '../../../services/aura/types'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import { ShareSpace } from './ShareSpace'
import { IdentityBlock } from './IdentityBlock'
import { GalleryViewer } from './GalleryViewer'
import { ProfileReel } from './ProfileReel'
import { ProfileEditButton } from './ProfileEditButton'
import { ProfileQuickEdit } from './ProfileQuickEdit'
import { openPreviewLink } from './ProfileLinks'
import './profile-deck.css'

type Saved = { handle: string; section?: string }
const storageKey = 'yullo:public-bookmarks:v1'
function readSaved(): Saved[] {
  try {
    const rows = JSON.parse(localStorage.getItem(storageKey) || '[]')
    return Array.isArray(rows) ? rows.filter(row => typeof row?.handle === 'string' && /^[a-z0-9_-]+$/.test(row.handle)
      && (row.section === undefined || (typeof row.section === 'string' && /^[a-f0-9-]{36}$/i.test(row.section)))) : []
  } catch { return [] }
}

function summary(section: CustomSection, space: PublicSpace) {
  const photo = section.items.find(item => item.type === 'image')
  const image = photo && space.sectionImages?.find(asset => asset.id === photo.assetId)
  const child = section.items.find(item => item.type === 'subspace')
  const page = child && space.sectionPages?.find(row => row.id === child.spaceId)
  const reference = section.items.find(item => item.type === 'collection')
  const collection = reference && space.presentationConfig?.customSections?.find(row =>
    row.id === reference.sectionId && row.kind === 'collection' && row.visible && row.items.length)
  const link = section.items.find(item => item.type === 'link')
  const text = section.items.find(item => item.type === 'text' && item.text.trim())
  return {
    image: safeUrl(image?.url || page?.imageUrl), caption: photo?.caption, alt: image?.altText || photo?.caption || page?.title || '',
    text: text?.type === 'text' ? text.text : section.description || photo?.caption,
    href: safeUrl(link?.url || page?.url), label: link ? link.label : page?.title, collection,
  }
}

function FeatureTile({ sectionId, kind, title, image, open }: { sectionId?: string; kind: string; title: string; image?: string; open: () => void }) {
  const [failed, setFailed] = useState<string>()
  const show = image && image !== failed
  return <div className="yp-tile-slot">
    <button type="button" className="yp-tile" data-picture={show || undefined} onClick={open}>
      {show && <img src={image} alt="" loading="lazy" referrerPolicy="no-referrer"
        onLoad={e => { if (Math.min(e.currentTarget.naturalWidth, e.currentTarget.naturalHeight) < 140) setFailed(image) }} onError={() => setFailed(image)} />}
      <span>{kind === 'text' ? 'Note' : kind === 'custom' ? 'Table' : kind}<ArrowUpRight size={18} /></span>
      {!show && (kind === 'text' ? <Quote /> : kind === 'gallery' ? <Image /> : <Layers />)}
      <strong>{title}</strong>
    </button>
    {sectionId && <ProfileEditButton mode="section" sectionId={sectionId} label={'Edit featured card · ' + title} />}
  </div>
}

export function ProfileDeck({ space, links, onAsk, prompts, content, identityRef, children }: {
  identityRef?: Ref<HTMLDivElement>; children?: ReactNode
  space: PublicSpace; links?: ReactNode; onAsk: (value: string) => void; prompts?: string[]
  content?: AppearancePreviewContent
}) {
  const config = space.presentationConfig!
  const [tab, setTab] = useState('Featured')
  const [expanded, setExpanded] = useState(false)
  const [current, setCurrent] = useState<string>()
  const [selected, setSelected] = useState<string>()
  const [loaded, setLoaded] = useState<{ src: string; width: number; height: number }>()
  const [failed, setFailed] = useState<string>()
  const [saved, setSaved] = useState<Saved[]>(() => space.ownerPreview ? [] : readSaved())
  const [notice, setNotice] = useState('')
  const root = useRef<HTMLDivElement>(null)
  const sidebar = useRef<HTMLDivElement>(null)
  const dialog = useRef<HTMLDialogElement>(null)
  const library = useRef<HTMLDialogElement>(null)
  const sections = (config.customSections || []).filter(section => section.visible && section.items.some(item =>
    item.type === 'text' ? item.text.trim() : item.type === 'image' ? space.sectionImages?.some(image => image.id === item.assetId)
      : item.type === 'subspace' ? space.sectionPages?.some(page => page.id === item.spaceId)
        : item.type === 'collection' ? config.customSections?.some(row => row.visible && row.id === item.sectionId && row.items.length) : true))
  const pins = sections.filter(section => section.profilePin?.question.trim())
  const featured = [...pins, ...sections.filter(row => !pins.includes(row))]
  // Existing Spaces may only have generated sections. Never promote layout examples.
  const shortcuts = featured.length ? [] : (content?.sections || []).filter(row =>
    row.type !== 'prompt_starters' && row.items.some(item => item.source === 'grounded') &&
    config.sections.some(section => section.visible && section.type === row.type))
  const featureCount = featured.length || shortcuts.length
  const featureLimit = expanded ? featureCount : 3
  const activeIndex = Math.max(0, pins.findIndex(row => row.id === current))
  const pin = pins[activeIndex]?.profilePin
  const pinTitle = pins[activeIndex]?.title.trim()
  const pinLabel = pinTitle && pinTitle.length <= 26 ? pinTitle : pin?.question
  const answer = sections.find(section => section.id === selected)
  const answerId = answer?.id
  const nextPin = pins.length > 1 && answer?.profilePin ? pins[(pins.indexOf(answer) + 1) % pins.length] : undefined
  const detail = answer && summary(answer, space)
  const mode = config.profileCoverMode || 'auto'
  const raw = config.hero.visible !== false && mode !== 'graphic'
    ? safeUrl(space.heroAsset?.url) || safeUrl(space.avatarUrl) : undefined
  const image = raw && raw !== failed ? raw : undefined
  const dimensions = loaded?.src === image ? loaded : undefined
  const full = image && dimensions && (mode === 'cover' || (mode === 'auto' && dimensions.width >= 480 &&
    dimensions.height >= 300 && dimensions.width / dimensions.height < 3 && dimensions.height / dimensions.width < 2.5))
  const initials = space.displayName.trim().split(/\s+/).slice(0, 2).map(word => Array.from(word)[0]).join('').toUpperCase()
  const bio = space.description?.trim()
  const tabs = [
    ...(featured.length || shortcuts.length ? ['Featured'] : []),
    ...(config.dynamicPosts && space.recentPosts?.length ? ['Posts'] : []),
    ...(pins.length || prompts?.length ? ['Q&A'] : []),
    ...(bio || space.locationLabel ? ['About'] : []),
  ]
  const view = tabs.includes(tab) ? tab : tabs[0]
  const open = (id: string) => { setSelected(id); setNotice('') }
  useEffect(() => {
    const column = sidebar.current
    const viewport = column?.closest<HTMLElement>('.overflow-y-auto')
    if (!column || !viewport || typeof ResizeObserver === 'undefined') return
    // Expanded links and long profiles must stay reachable in short Studio previews.
    const observer = new ResizeObserver(() => {
      column.toggleAttribute('data-fits', column.offsetHeight > 0 && column.offsetHeight + 20 <= viewport.clientHeight)
    })
    observer.observe(column)
    observer.observe(viewport)
    return () => observer.disconnect()
  }, [])
  useEffect(() => {
    if (space.ownerPreview) {
      const element = root.current
      const preview = (event: Event) => setCurrent((event as CustomEvent<string>).detail)
      element?.addEventListener('preview-question', preview)
      return () => element?.removeEventListener('preview-question', preview)
    }
    const visit = () => {
      const id = window.location.hash.match(/^#section-([a-f0-9-]{36})$/i)?.[1]
      setSelected(id)
    }
    visit()
    window.addEventListener('hashchange', visit)
    return () => window.removeEventListener('hashchange', visit)
  }, [space.ownerPreview])
  useEffect(() => {
    const modal = dialog.current
    if (!answerId) { modal?.close(); return }
    if (modal && !modal.open) modal.showModal()
    if (modal) modal.scrollTop = 0
  }, [answerId])
  const reveal = (target?: HTMLElement | null) => {
    if (!target) return
    target.focus({ preventScroll: true })
    const viewport = target.closest<HTMLElement>('.overflow-y-auto')
    if (viewport) viewport.scrollTop += target.getBoundingClientRect().top - viewport.getBoundingClientRect().top - 12
  }
  const jump = (id: string) => {
    dialog.current?.close()
    reveal(root.current?.closest('.aura-intro')?.querySelector<HTMLElement>('[data-custom-section="' + id + '"]'))
  }
  const isSaved = (section?: string) => saved.some(row => row.handle === space.handle && row.section === section)
  function toggle(handle: string, section?: string) {
    const previous = space.ownerPreview ? saved : readSaved()
    const remaining = previous.filter(row => row.handle !== handle || row.section !== section)
    const add = remaining.length === previous.length
    const next = add ? [{ handle, section }, ...remaining] : remaining
    try {
      // Store public destinations only. Never copy a draft, answer, or conversation into storage.
      if (!space.ownerPreview) localStorage.setItem(storageKey, JSON.stringify(next))
      setSaved(next)
      setNotice(space.ownerPreview ? 'Preview only · No changes to your saved links.' : add ? 'Saved on this browser.' : 'Removed from saved links.')
    } catch { setNotice('Saving is unavailable in this browser.') }
  }
  const saveButton = (id?: string) => <button type="button" className="yp-save" aria-pressed={isSaved(id)}
    onClick={() => toggle(space.handle, id)} aria-label={isSaved(id) ? 'Remove bookmark' : id ? 'Save section' : 'Save profile'}>
    {isSaved(id) ? <Check size={18} /> : <Bookmark size={18} />}{id && (isSaved(id) ? 'Saved' : 'Save')}
  </button>
  const primary = featured[0]
  const action = config.profileAction
  const firstLink = action === 'link' ? featured.flatMap(row => row.items.filter(item => item.type === 'link')).find(item => safeUrl(item.url)) : undefined
  const booking = space.bookingLinks?.find(item => item.label.trim() && safeUrl(item.url)?.startsWith('https://'))
  const destination = firstLink || (action === 'booking' || (!primary && action !== 'ask') ? booking : undefined)
  const reel = action === 'reel' && config.profileReel
  const cover = <div className="yp-cover">
    <div className="yp-hero" data-full={full || undefined}>
      {image && <img className="yp-photo" src={image} alt={space.heroAsset?.altText || ''} referrerPolicy="no-referrer"
        style={{ objectPosition: 'center ' + (config.profileImagePosition ?? 21) + '%' }}
        onLoad={e => setLoaded({ src: image, width: e.currentTarget.naturalWidth, height: e.currentTarget.naturalHeight })}
        onError={() => setFailed(image)} />}
      {!image && <span className="yp-initials" aria-hidden="true">{initials}</span>}
      {full && <div className="yp-shade" />}
      {image && full && <GalleryViewer src={image} title={space.heroAsset?.altText || space.displayName} />}
      <div className="yp-tools">
        <ProfileEditButton mode="question" primary label="Edit profile" />
        {saveButton()}
      </div>
      {pin && full && <div className="yp-range">
        <button type="button" className="yp-pin" data-right={pin.x > 50 || undefined} onClick={() => open(pins[activeIndex].id)}
          aria-label={pinLabel === pin.question ? pin.question : pinLabel + ' · ' + pin.question} title={pin.question}
          style={{ left: pin.x + '%', top: pin.y + '%', maxWidth: Math.max(pin.x, 100 - pin.x) + '%' }}>
          <span><b>Tap for details</b>{pinLabel}</span>
        </button>
      </div>}
      <div className="yp-title">
        <span>@{space.handle} <ProfileEditButton mode="identity" label="Edit name and bio" /></span>
        <h1>{space.displayName}</h1>
        {bio && bio.length <= 90 && <p>{bio}</p>}
      </div>
    </div>
    {pin && (!full || pins.length > 1) && <div className="yp-steps">
      {!full && <button type="button" className="yp-question" onClick={() => open(pins[activeIndex].id)}>{pin.question} <ArrowUpRight size={16} /></button>}
      {pins.length > 1 && <div className="yp-switch">
        <button type="button" aria-label="Previous question" onClick={() => setCurrent(pins[(activeIndex + pins.length - 1) % pins.length].id)}><ChevronLeft size={17}/></button>
        <span aria-live="polite">{activeIndex + 1} / {pins.length}<span className="sr-only"> {pin.question}</span></span>
        <button type="button" aria-label="Next question" onClick={() => setCurrent(pins[(activeIndex + 1) % pins.length].id)}><ChevronRight size={17}/></button>
      </div>}
    </div>}
    {!reel && <div className="yp-actions">
      {destination ? <a href={safeUrl(destination.url)} target="_blank" rel="noopener noreferrer" onClick={openPreviewLink}>
        <span>{destination.label || 'Open link'}</span><ArrowUpRight size={17}/>
      </a> : primary && action !== 'ask' ? <button type="button" onClick={() => jump(primary.id)}><span>{primary.title || 'Explore'}</span><ArrowDown size={17}/></button>
        : <button type="button" onClick={() => root.current?.closest('.yullo-public')?.querySelector<HTMLInputElement>('.chat-compose input')?.focus()}>Ask Aura</button>}
    </div>}
  </div>
  const panels = <>
    <div className="yp-tabs" role="group" aria-label="Profile sections">
      {tabs.map(label => <button key={label} type="button" aria-pressed={label === view} onClick={() => setTab(label)}>{label}</button>)}
      <button type="button" className="yp-library" aria-label="Saved links" onClick={() => { setNotice(''); library.current?.showModal() }}><Bookmark size={16} />Saved</button>
    </div>
    {view === 'Featured' && <>
      <div className="yp-tiles" data-compact={!expanded || undefined}>
      {featured.slice(0, featureLimit).map(section =>
        <FeatureTile key={section.id} sectionId={section.id} kind={section.kind} image={summary(section, space).image}
          title={section.title || section.profilePin?.question || 'View section'} open={() => open(section.id)} />)}
      {shortcuts.slice(0, featureLimit).map(row =>
        <FeatureTile key={row.type} kind="Explore" title={row.heading}
          image={safeUrl(row.items.find(item => item.source === 'grounded' && item.imageUrl)?.imageUrl)}
          open={() => reveal(root.current?.closest('.aura-intro')?.querySelector<HTMLElement>('[data-profile-section="' + row.type + '"]'))} />)}
      </div>
      {featureCount > 2 && <button type="button" className="yp-line yp-more" data-total={featureCount} aria-expanded={expanded} onClick={() => setExpanded(!expanded)}>
        {expanded ? 'Show less' : 'View all featured (' + featureCount + ')'}
        <ArrowDown size={16} style={{ transform: expanded ? 'rotate(180deg)' : undefined }} />
      </button>}
    </>}
    {view === 'About' && <div className="yp-about" tabIndex={-1}>
      <ProfileEditButton mode="identity" label="Edit About" />
      {bio && <p>{bio}</p>}
      {space.locationLabel && <p>{space.locationLabel}</p>}
    </div>}
    {view === 'Posts' && space.recentPosts?.map(post => safeUrl(post.url) && <a className="yp-line" key={post.id}
      href={safeUrl(post.url) || undefined} onClick={openPreviewLink} target="_blank" rel="noopener noreferrer">{post.title}<ArrowUpRight size={17}/></a>)}
    {view === 'Q&A' && <>
      {pins.map(row => <div className="yp-pin-row" key={row.id}>
        <button type="button" className="yp-line" onClick={() => open(row.id)}>{row.profilePin?.question}<ArrowUpRight size={17}/></button>
        <ProfileEditButton mode="question" sectionId={row.id} label={'Edit question · ' + row.profilePin?.question} />
      </div>)}
      {!!prompts?.length && <strong className="yp-ask">Ask Aura · AI</strong>}
      {prompts?.map((prompt,index) => <button key={index} type="button" className="yp-line" onClick={() => onAsk(prompt)}>{prompt}<ArrowUpRight size={17}/></button>)}
    </>}
  </>

  const align = config.contentLayout === 'right' ? 'end' : config.contentLayout === 'left' || config.contentLayout === 'stretch' ? 'start' : 'center'
  return <ProfileQuickEdit space={space} poster={image} activeId={pins[activeIndex]?.id} select={setCurrent}>
    <div className="yp-deck" ref={root}>
      <div className="yp-sidebar" ref={sidebar}>
        <div data-profile-hero="" ref={identityRef}>
          <IdentityBlock space={space} opening={cover} align={align} />
        </div>
        {links}
        {!selected && notice && <small role="status">{notice}</small>}
      </div>
      <div className="yp-feed">
        {reel && <div className="yp-film">
          <ProfileReel key={reel.url} space={space} poster={image} />
          <ProfileEditButton mode="reel" label="Edit reel caption and video" />
        </div>}
        <div className="yp-panels">{panels}</div>
        {children}
      </div>
      <dialog className="yp-sheet" ref={dialog} aria-label="Featured section" onClose={() => {
        if (!space.ownerPreview && /^#section-[a-f0-9-]{36}$/i.test(window.location.hash)) {
          window.history.replaceState(window.history.state, '', window.location.pathname + window.location.search)
        }
        setSelected(undefined)
      }}>
        {answer && detail && <>
          <div className="yp-bar"><strong>From {space.displayName}</strong><button type="button" aria-label="Close" onClick={() => dialog.current?.close()}><X size={20}/></button></div>
          <ProfileEditButton mode="section" sectionId={answer.id} label="Edit section" />
          <h2>{answer.profilePin?.question.trim() || answer.title || 'Featured'}</h2>
          {detail.text && <p>{detail.text}</p>}
          {detail.image && <div key={detail.image} className="yp-feature-photo">
            <img src={detail.image} alt={detail.alt} referrerPolicy="no-referrer"
              onError={e => { e.currentTarget.hidden = true }} />
            <GalleryViewer src={detail.image} title={detail.caption || detail.alt || answer.title || 'Photo'} />
          </div>}
          {detail.href && <a className="yp-line" href={detail.href} onClick={openPreviewLink} target="_blank" rel="noopener noreferrer">{detail.label || 'Open link'}<ArrowUpRight size={18}/></a>}
          {detail.collection && <button type="button" className="yp-line" onClick={() => jump(detail.collection!.id)}>
            {detail.collection.title || 'View collection'}<ArrowDown size={17}/>
          </button>}
          <div className="yp-bar">
            <button className="yp-open" type="button" onClick={() => jump(answer.id)}>Full section <ArrowDown size={16}/></button>
            {saveButton(answer.id)}
            <ShareSpace space={space} sectionId={answer.id} />
          </div>
          {notice && <small role="status">{notice}</small>}
          {nextPin && <button type="button" className="yp-line" onClick={() => open(nextPin.id)}>
            {nextPin.profilePin?.question}<ChevronRight size={18}/>
          </button>}
        </>}
      </dialog>
      <dialog className="yp-sheet" ref={library} aria-label="Saved links">
        <div className="yp-bar"><strong>Saved links</strong><button type="button" aria-label="Close" onClick={() => library.current?.close()}><X size={20}/></button></div>
        <p>{space.ownerPreview ? 'Preview only. Nothing is stored.' : 'These links are saved on this browser.'}</p>
        {!saved.length && <p>Save a profile or section to find it here.</p>}
        {saved.map(row => {
          const local = row.handle === space.handle
          const label = local && row.section ? sections.find(s => s.id === row.section)?.title : undefined
          return <div className="yp-bar" key={row.handle + (row.section || '')}>
            {local ? <button type="button" disabled={!!row.section && !label && !sections.some(s => s.id === row.section)} onClick={() => {
              library.current?.close()
              if (row.section) open(row.section)
            }}>{label || (row.section ? 'Saved section' : '@' + row.handle)}</button> :
            <a href={'/' + row.handle + (row.section ? '#section-' + row.section : '')}>@{row.handle}{row.section && ' · Section'}</a>}
            <button type="button" aria-label="Remove saved link" onClick={() => toggle(row.handle, row.section)}><X size={16}/></button>
          </div>
        })}
      </dialog>
    </div>
  </ProfileQuickEdit>
}
