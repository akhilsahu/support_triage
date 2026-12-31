import {
  faAmazon, faSpotify, faStripe, faFacebookF, faGithub, faInstagram, faLinkedinIn, faPinterestP, faRedditAlien,
  faSnapchat, faTelegram, faThreads, faTiktok, faWhatsapp, faXTwitter, faYoutube,
} from '@fortawesome/free-brands-svg-icons'
import { Globe } from 'lucide-react'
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

export function ProfileLinks({ links }: { links: string[] }) {
  return (
    <nav aria-label="Profile links" className="mb-4 flex max-w-full flex-wrap justify-center gap-1 sm:gap-2">
      {links.map(href => {
        let url: URL
        try { url = new URL(href) } catch { return null }
        if (!/^https?:$/.test(url.protocol) || url.username || url.password) return null
        const host = url.hostname.replace(/^www\./, '')
        const network = networks.find(([, , domains]) => domains.some(domain => host === domain || host.endsWith('.' + domain)))
        const icon = network?.[1].icon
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
