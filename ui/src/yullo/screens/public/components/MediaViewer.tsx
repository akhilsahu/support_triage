import { useContext, useLayoutEffect, useRef, useState, type ReactNode } from 'react'
import { createPortal } from 'react-dom'
import { ArrowUpRight, ChevronDown, Instagram, X } from 'lucide-react'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import { openPreviewLink } from './ProfileLinks'
import { ReaderChat } from './ReaderPage'
import './media-viewer.css'

type ViewerProps = {
  trigger: HTMLButtonElement
  onClose: () => void
  title: string
  label: string
  closeLabel: string
  image?: string | null
  video?: string
  source?: string
  embed?: boolean
  children?: ReactNode
  footer?: ReactNode
}

export function MediaViewer({ trigger, onClose, title, label, closeLabel, image, video, source, embed, children, footer }: ViewerProps) {
  const profile = useContext(ReaderChat)?.profile
  const dialog = useRef<HTMLDialogElement>(null)
  const [failed, setFailed] = useState(false)
  const [showCaption, setShowCaption] = useState(false)
  const original = safeUrl(source)
  const href = original?.startsWith('https://') ? original : undefined
  const instagram = href && /^https:\/\/(?:www\.)?instagram\.com\/(?:reel|p)\/[\w-]+\/$/.test(href)
  const frame = embed && instagram && (!video || failed)
  const avatar = safeUrl(profile?.avatar)
  useLayoutEffect(() => {
    const viewer = dialog.current
    if (viewer && !viewer.open) {
      viewer.showModal()
      viewer.querySelector<HTMLInputElement>('.yp-player-ask input')?.focus()
    }
  }, [])

  // Keep the viewer in the current Space's theme and preview document, outside thumbnail styling.
  return createPortal(
    <dialog ref={dialog} className="yp-player" aria-label={label}
      onCancel={event => event.stopPropagation()}
      onClose={event => {
        // A photo can open on top of a featured section or the chat history dialog.
        event.stopPropagation()
        onClose()
      }}
      onClick={event => {
        event.stopPropagation()
        if (event.target === event.currentTarget) dialog.current?.close()
      }}>
      {image && <img className="yp-ambient" src={image} alt="" referrerPolicy="no-referrer" />}
      <button type="button" className="yp-player-close" aria-label={closeLabel} onClick={() => dialog.current?.close()}><X /></button>
      {children ? <div className="yp-player-reader">{children}</div>
        : frame ? <iframe src={href + 'embed/'} title={title} allow="fullscreen; encrypted-media; autoplay" allowFullScreen />
        : failed || (!video && !image) ? <p className="yp-player-error" role="alert">
          {video ? 'This video couldn’t play here.' : 'This image couldn’t load.'}{href && ' Try opening the original.'}
        </p>
        : video ? <video playsInline controls autoPlay src={video} poster={image || undefined}
          aria-label={title} onError={() => setFailed(true)} />
        : <img className="yp-player-photo" src={image || undefined} alt={title} referrerPolicy="no-referrer" onError={() => setFailed(true)} />}
      <div className="yp-player-info">
        <div className="yp-player-author">
          <span aria-hidden="true">
            {profile?.displayName.slice(0, 1) || 'Y'}
            {avatar && <img src={avatar} alt="" referrerPolicy="no-referrer" onError={e => { e.currentTarget.hidden = true }} />}
          </span>
          <b>{profile?.handle ? '@' + profile.handle : profile?.displayName || 'Yullo'}</b>
          <button type="button" aria-label={video || frame ? 'Video caption' : 'Photo caption'} aria-expanded={showCaption}
            onClick={() => setShowCaption(!showCaption)}><ChevronDown size={18}/></button>
        </div>
        <p data-expanded={showCaption || undefined}>{title}</p>
        {href && <a href={href} onClick={openPreviewLink} target="_blank" rel="noopener noreferrer"
          aria-label={instagram ? 'Open Instagram' : 'Open original'}>
          {instagram && <Instagram size={19} />}
          <span>{instagram ? 'Open Instagram' : 'Open original'}</span>
          <ArrowUpRight size={18} />
        </a>}
        {footer}
      </div>
    </dialog>,
    trigger.closest('.yullo-public') || trigger.ownerDocument.body
  )
}
