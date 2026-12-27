import { faFacebookF, faInstagram, faLinkedinIn, faRedditAlien, faTelegram, faThreads, faWhatsapp, faXTwitter } from '@fortawesome/free-brands-svg-icons'

export function SocialShareLinks({ url, onDestination, compact = false }: {
  url: string; onDestination: (instagram: boolean) => void; compact?: boolean
}) {
  const link = encodeURIComponent(url)
  const destinations = [
    { name: 'WhatsApp', icon: faWhatsapp, color: '#108946', href: `https://wa.me/?text=${link}` },
    { name: 'Instagram', icon: faInstagram, color: 'linear-gradient(45deg,#f89c27,#de2369,#6739ce)', href: 'https://www.instagram.com/direct/inbox/' },
    { name: 'Facebook', icon: faFacebookF, color: '#0866ff', href: `https://www.facebook.com/sharer/sharer.php?u=${link}` },
    { name: 'X', icon: faXTwitter, color: '#101010', href: `https://twitter.com/intent/tweet?url=${link}` },
    { name: 'LinkedIn', icon: faLinkedinIn, color: '#0a66c2', href: `https://www.linkedin.com/sharing/share-offsite/?url=${link}` },
    { name: 'Telegram', icon: faTelegram, color: '#148cca', href: `https://t.me/share/url?url=${link}` },
    { name: 'Threads', icon: faThreads, color: '#101010', href: `https://www.threads.net/intent/post?text=${link}` },
    { name: 'Reddit', icon: faRedditAlien, color: '#e64100', href: `https://www.reddit.com/submit?url=${link}` },
  ]

  return (
    <div role="group" aria-label="Share Space link" className={compact ? 'flex flex-wrap justify-center' : 'my-4 grid grid-cols-4 gap-y-2'}>
      {destinations.map(({ name, icon, color, href }) => {
        const instagram = icon === faInstagram
        const label = instagram ? 'Copy link and open Instagram messages' : 'Share on ' + name
        return (
          <a key={name} href={href} target="_blank" rel="noopener noreferrer" title={label} aria-label={compact ? label : undefined}
            className={compact
              ? 'grid h-11 w-11 place-items-center rounded-full hover:bg-[var(--surface-soft)] focus-visible:outline-[var(--accent-ink)]'
              : 'flex flex-col items-center gap-1.5 rounded-xl py-2 text-xs font-medium hover:bg-[var(--presentation-accent-soft)] focus-visible:outline-[var(--presentation-accent)]'}
            onClick={event => {
              onDestination(instagram)
              // Studio renders inside a sandboxed iframe through a React portal.
              if (event.currentTarget.ownerDocument !== document) {
                event.preventDefault()
                window.open(href, '_blank', 'noopener,noreferrer')
              }
            }}>
            <span className={`grid place-items-center rounded-full text-white ${compact ? 'h-8 w-8' : 'h-11 w-11'}`} style={{ background: color }}>
              <svg aria-hidden="true" width={compact ? 18 : 23} height={compact ? 18 : 23} fill="currentColor" viewBox={`0 0 ${icon.icon[0]} ${icon.icon[1]}`}><path d={String(icon.icon[4])}/></svg>
            </span>
            {!compact && name}
          </a>
        )
      })}
    </div>
  )
}
