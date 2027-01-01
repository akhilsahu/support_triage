import { useSectionEditor } from '../../appearance/preview/SectionEditorContext'
import { SubspaceInfo } from '../../../forms/subspaces/SubspaceInfo'
import { motion } from 'motion/react'
import { ProfileCover } from './ProfileCover'
import { PublicSpace } from '../../../services/aura/types'
import { profileOverlayBioLimit, type SpacePresentationConfig } from '../../appearance/presentation/schema'

export function IdentityBlock({ space, opening, align = 'center', density = 'balanced', emphasis = 'balanced' }: { space: PublicSpace; opening?: React.ReactNode; align?: 'center' | 'start' | 'end'; density?: SpacePresentationConfig['visualDensity']; emphasis?: SpacePresentationConfig['landingEmphasis'] }) {
  const editor = useSectionEditor()
  const previewLinks = space.purpose === 'creator' ? editor?.bookingPreview : undefined
  const links = [
    ...(space.bookingLinks ?? []).map(link => ({ ...link, visibleOnPage: true })),
    ...(previewLinks ?? []).filter(link => !link.visibleOnPage),
  ].filter((link, index, all) => all.findIndex(other => other.url === link.url) === index)
  const titleSize = density === 'expressive' ? 'text-[calc(clamp(34px,5vw,56px)*var(--presentation-hero-scale))]' : density === 'minimal' ? 'text-[calc(clamp(26px,3.5vw,38px)*var(--presentation-hero-scale))]' : 'text-[calc(clamp(28px,4vw,44px)*var(--presentation-hero-scale))]'
  const location = space.pageDetails?.locationLabel || space.locationLabel
  const isEnd = align === 'end'
  const isStart = align === 'start'
  const profile = space.presentationConfig?.chatStyle === 'profile' && space.presentationConfig.hero.layout === 'centered'
  return (
    <motion.div
      data-profile-opening={profile || undefined}
      style={opening ? { width: '100%' } : undefined}
      className={`flex min-w-0 max-w-full flex-col gap-3 [overflow-wrap:anywhere] ${isStart ? 'items-start text-left' : isEnd ? 'items-end text-right' : 'items-center text-center'}`}
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      exit={{ opacity: 0, y: -18 }}
      transition={{ duration: 0.3 }}
    >
      {opening ?? (profile ? <ProfileCover opening space={space} /> : <div className="aura-identity-avatar relative">
        <div className="absolute inset-0 scale-110 rounded-full bg-[var(--presentation-accent-soft)] blur-xl" />
        <div className="relative flex h-16 w-16 items-center justify-center overflow-hidden rounded-full border border-[var(--presentation-border)] bg-[var(--presentation-accent-soft)] text-2xl font-bold text-[var(--presentation-accent-ink)]">
          {space.avatarUrl ? <img src={space.avatarUrl} alt="" className="h-full w-full object-cover" /> : space.displayName.charAt(0).toUpperCase()}
        </div>
      </div>)}

      <div className="min-w-0 max-w-2xl space-y-2 empty:hidden">
        {!opening && !profile && <h1 className={`${titleSize} leading-[1.1] text-[var(--presentation-text)] ${emphasis === 'visual' ? 'max-w-[18ch]' : ''}`} style={{ fontFamily: 'var(--presentation-heading-font)', fontWeight: 'var(--presentation-heading-weight)', letterSpacing: 'var(--presentation-heading-tracking)' }}>{space.displayName}</h1>}
        {!opening && (!profile || space.description?.trim().length > profileOverlayBioLimit) && <p className={`${align === 'center' ? 'mx-auto' : isEnd ? 'ml-auto' : 'mr-auto'} max-w-xl text-[clamp(15px,2vw,18px)] leading-relaxed text-[var(--presentation-muted)]`}>
          {space.description}
        </p>}
        {location && (
          <p className="mt-2 text-sm text-[var(--presentation-muted)]">
            {location}
          </p>
        )}
      </div>
      <SubspaceInfo fields={space.subspaceFields} />
      {!!links.length && (
        <div className={`flex w-full flex-wrap gap-3 ${isStart ? 'justify-start' : isEnd ? 'justify-end' : 'justify-center'}`}>
          {links.map(link => {
            try {
              const url = new URL(link.url)
              if (url.protocol !== 'https:' || url.username || url.password || !link.label.trim()) return null
            } catch { return null }
            return <div key={link.id} className="flex max-w-full flex-col items-center gap-1">
              <a href={link.url} target="_blank" rel="noopener noreferrer"
              className="inline-flex min-h-12 max-w-full items-center justify-center rounded-[var(--presentation-radius)] bg-[var(--presentation-accent)] px-5 py-3 text-base font-medium text-[var(--presentation-accent-contrast)] transition-opacity hover:opacity-90 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--presentation-accent)] break-words">
              {link.label}<span aria-hidden="true" className="ml-2">↗</span>
              </a>
              {!link.visibleOnPage && <span className="text-xs text-[var(--presentation-muted)]">Private · Show in Booking to share</span>}
            </div>
          })}
        </div>
      )}
    </motion.div>
  )
}
