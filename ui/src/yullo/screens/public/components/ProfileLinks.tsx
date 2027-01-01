import {
  faAmazon, faSpotify, faStripe, faFacebookF, faGithub, faInstagram, faLinkedinIn, faPinterestP, faRedditAlien,
  faSnapchat, faTelegram, faThreads, faTiktok, faWhatsapp, faXTwitter, faYoutube,
} from '@fortawesome/free-brands-svg-icons'
import { Bot, Globe, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { phoneLink, whatsappLink, whatsappNumber } from '../../../services/whatsapp'
import type { MouseEvent } from 'react'

const networks = [
  ['Instagram', faInstagram, ['instagram.com']],
  ['LinkedIn', faLinkedinIn, ['linkedin.com']],
  ['YouTube', faYoutube, ['youtube.com', 'youtu.be']],
  ['X', faXTwitter, ['x.com', 'twitter.com']],
  ['Facebook', faFacebookF, ['facebook.com', 'fb.com']],
  ['TikTok', faTiktok, ['tiktok.com']],
  ['Threads', faThreads, ['threads.net', 'threads.com']],
  ['WhatsApp', faWhatsapp, ['whatsapp.com', 'wa.me']],
  ['Telegram', faTelegram, ['t.me', 'telegram.me']],
  ['Pinterest', faPinterestP, ['pinterest.com']],
  ['Snapchat', faSnapchat, ['snapchat.com']],
  ['Reddit', faRedditAlien, ['reddit.com']],
  ['GitHub', faGithub, ['github.com']],
  ['Spotify', faSpotify, ['spotify.com']],
  ['Amazon', faAmazon, ['amazon.com', 'amazon.in']],
  ['Stripe', faStripe, ['stripe.com']],
] as const

// Studio's sandboxed frame cannot open new tabs. Keep navigation in the host.
export function openPreviewLink(event: MouseEvent<HTMLAnchorElement>) {
  if (event.currentTarget.ownerDocument === document) return
  event.preventDefault()
  const url = new URL(event.currentTarget.getAttribute('href')!, window.location.origin)
  if (/^https?:$/.test(url.protocol)) window.open(url.href, '_blank', 'noopener,noreferrer')
}

type Enquiry = (signal: AbortSignal) => Promise<string>

export function ProfileLinks({ links, enquiry }: { links: string[]; enquiry?: Enquiry }) {
  return (
    <nav aria-label="Profile links" className="mb-4 flex max-w-full flex-wrap justify-center gap-1 sm:gap-2">
      {links.map(href => {
        let url: URL
        try { url = new URL(href) } catch { return null }
        if (!/^https?:$/.test(url.protocol) || url.username || url.password) return null
        const host = url.hostname.replace(/^www\./, '')
        const network = networks.find(([, , domains]) => domains.some(domain => host === domain || host.endsWith('.' + domain)))
        const icon = network?.[1].icon
        const contact = phoneLink(href)
        if (contact && whatsappNumber.test(contact.phone)) {
          return <WhatsAppContact key={href} {...contact} enquiry={enquiry}
            showNumber={links.filter(link => phoneLink(link)?.phone).length > 1} />
        }
        const label = (network?.[0] ?? host) + (url.pathname === '/' ? '' : ' · ' + url.pathname.slice(1).replace(/\/$/, ''))
        return (
          <a key={href} href={href} target="_blank" rel="noopener noreferrer" onClick={openPreviewLink}
            aria-label={label} title={label}
            className="grid h-11 w-11 place-items-center rounded-full border border-[var(--presentation-border)] bg-[var(--presentation-surface)] text-[var(--presentation-text)] hover:border-[var(--presentation-accent-ink)] focus-visible:outline-offset-2">
            {icon ? <svg aria-hidden="true" width="20" height="20" fill="currentColor" viewBox={`0 0 ${icon[0]} ${icon[1]}`}><path d={String(icon[4])} /></svg> : <Globe aria-hidden="true" size={20} />}
          </a>
        )
      })}
    </nav>
  )
}

function WhatsAppContact({ phone, message, enquiry, showNumber }: {
  phone: string; message: string; enquiry?: Enquiry; showNumber: boolean
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const pending = useRef<AbortController | null>(null)
  const [draft, setDraft] = useState(message)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState(false)
  const icon = faWhatsapp.icon
  useEffect(() => () => pending.current?.abort(), [])

  async function summarize() {
    if (!enquiry || busy) return
    const controller = new AbortController()
    pending.current = controller
    setBusy(true)
    setError(false)
    try {
      const text = await enquiry(controller.signal)
      if (!controller.signal.aborted) setDraft(text)
    } catch {
      if (!controller.signal.aborted) setError(true)
    } finally {
      if (!controller.signal.aborted) setBusy(false)
    }
  }

  return <>
    <button type="button" aria-haspopup="dialog" onClick={() => {
      setDraft(message)
      setError(false)
      setBusy(false)
      dialog.current?.showModal()
    }} className="inline-flex min-h-11 max-w-full flex-wrap items-center justify-center gap-2 rounded-full border border-[var(--presentation-border)] bg-[var(--presentation-surface)] px-4 py-2 text-sm font-semibold text-[var(--presentation-text)] hover:border-[var(--presentation-accent-ink)]">
      <svg aria-hidden="true" width="19" height="19" fill="currentColor" viewBox={`0 0 ${icon[0]} ${icon[1]}`}><path d={String(icon[4])} /></svg>
      Continue on WhatsApp {showNumber && <span className="text-xs">+{phone}</span>}
    </button>
    <dialog ref={dialog} aria-label="WhatsApp enquiry" onClose={() => pending.current?.abort()}
      className="m-auto max-h-[90dvh] w-[min(92vw,24rem)] space-y-3 overflow-auto rounded-2xl border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-4 text-left text-sm text-[var(--presentation-text)] shadow-xl backdrop:bg-black/50 backdrop:backdrop-blur-sm">
      <div className="flex items-center justify-between">
        <div><strong>WhatsApp enquiry</strong><p className="text-xs text-[var(--presentation-muted)]">+{phone}</p></div>
        <button type="button" aria-label="Close" className="grid size-9 place-items-center rounded-full hover:bg-[var(--presentation-accent-soft)]" onClick={() => dialog.current?.close()}><X size={16}/></button>
      </div>
      {enquiry && <div className="space-y-2">
        <button type="button" disabled={busy} onClick={summarize}
          className="inline-flex min-h-9 items-center gap-2 rounded-full border border-[var(--presentation-border)] px-3 text-xs font-semibold hover:border-[var(--presentation-accent)] disabled:opacity-60">
          <Bot size={16}/>{busy ? 'Summarizing…' : 'Summarize with Aura'}
        </button>
        <p className="text-xs text-[var(--presentation-muted)]">Replaces the draft using your recent messages in this chat.</p>
      </div>}
      {error && <p role="alert" className="text-xs">Couldn't create a summary. Try again or write your own message.</p>}
      <label className="block text-xs font-medium">Your message
        <textarea rows={4} maxLength={500} readOnly={busy} placeholder="What would you like to ask?"
          value={draft} onChange={event => setDraft(event.target.value)}
          className="mt-1 w-full rounded-xl border border-[var(--presentation-border)] bg-transparent p-3 text-sm focus:outline-[var(--presentation-accent)]" />
      </label>
      <p className="text-xs text-[var(--presentation-muted)]">Check the details before opening WhatsApp. You choose when to send.</p>
      <a href={busy ? undefined : whatsappLink(phone, draft)} aria-disabled={busy} onClick={event => {
        if (busy) return event.preventDefault()
        openPreviewLink(event)
        dialog.current?.close()
      }} target="_blank" rel="noopener noreferrer"
        className="flex min-h-10 items-center justify-center rounded-full bg-[var(--presentation-accent)] font-semibold text-[var(--presentation-accent-contrast)] aria-disabled:opacity-50">Open WhatsApp</a>
    </dialog>
  </>
}
