import { useRef, useState } from 'react'
import { Copy, Download, QrCode, Share, X } from 'lucide-react'
import { QRCodeCanvas } from 'qrcode.react'
import { faFacebookF, faInstagram, faLinkedinIn, faRedditAlien, faTelegram, faThreads, faWhatsapp, faXTwitter } from '@fortawesome/free-brands-svg-icons'
import type { PublicSpace } from '../../../services/aura/types'

const action = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[var(--presentation-border)] px-3 text-sm font-medium hover:bg-[var(--presentation-accent-soft)]'

export function ShareSpace({ space }: { space: PublicSpace }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [status, setStatus] = useState('')
  const [qr, setQr] = useState(false)
  const url = space.sharePath ? `${window.location.origin}/${space.sharePath}` : ''
  const link = encodeURIComponent(url)
  const destinations = [
    { name: 'WhatsApp', icon: faWhatsapp, color: '#108946', href: `https://wa.me/?text=${link}` },
    { name: 'Instagram', icon: faInstagram, color: 'linear-gradient(45deg,#f89c27,#de2369,#6739ce)' },
    { name: 'Facebook', icon: faFacebookF, color: '#0866ff', href: `https://www.facebook.com/sharer/sharer.php?u=${link}` },
    { name: 'X', icon: faXTwitter, color: '#101010', href: `https://twitter.com/intent/tweet?url=${link}` },
    { name: 'LinkedIn', icon: faLinkedinIn, color: '#0a66c2', href: `https://www.linkedin.com/sharing/share-offsite/?url=${link}` },
    { name: 'Telegram', icon: faTelegram, color: '#148cca', href: `https://t.me/share/url?url=${link}` },
    { name: 'Threads', icon: faThreads, color: '#101010', href: `https://www.threads.net/intent/post?text=${link}` },
    { name: 'Reddit', icon: faRedditAlien, color: '#e64100', href: `https://www.reddit.com/submit?url=${link}` },
  ]

  async function copy(instagram = false) {
    try {
      await navigator.clipboard.writeText(url)
      setStatus(instagram ? 'Link copied. Paste it into an Instagram message or Story link sticker.' : 'Link copied')
    } catch {
      field.current?.select()
      setStatus('Copy the selected link manually.')
    }
  }

  async function share() {
    try {
      await navigator.share({ title: space.displayName, url })
      dialog.current?.close()
    } catch (error) {
      if (!(error instanceof Error && error.name === 'AbortError')) setStatus('Sharing unavailable. Copy the link instead.')
    }
  }

  function download() {
    if (!canvas.current) return
    const anchor = document.createElement('a')
    anchor.href = canvas.current.toDataURL('image/png')
    anchor.download = `${space.handle}-qr.png`
    anchor.click()
  }

  return <>
    <button type="button" aria-haspopup="dialog" aria-label="Share this Space"
      onClick={() => { setStatus(''); setQr(false); dialog.current?.showModal() }}
      className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-[var(--presentation-text)] transition-opacity hover:opacity-70">
      <Share size={16} aria-hidden="true" /><span className="hidden sm:inline">Share</span>
    </button>
    <dialog ref={dialog} aria-label="Share this Space" className="m-auto max-h-[92dvh] w-[min(94vw,28rem)] overflow-y-auto rounded-2xl border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-4 text-[var(--presentation-text)] shadow-xl backdrop:bg-black/50 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="min-w-0 break-words text-lg font-semibold">Share {space.displayName}</h2>
        <button type="button" aria-label="Close sharing" className="p-2" onClick={() => dialog.current?.close()}><X size={18}/></button>
      </div>
      {url ? <>
        <p className="text-sm text-[var(--presentation-muted)]">Only the live Space is shared. Your chat stays private.</p>
        {!qr && <div className="my-4 grid grid-cols-4 gap-y-2">
          {destinations.map(({ name, icon, color, href }) => (
            <button key={name} type="button" title={href ? 'Share on ' + name : 'Copy link for Instagram'}
              className="flex flex-col items-center gap-1.5 rounded-xl py-2 text-xs font-medium hover:bg-[var(--presentation-accent-soft)] focus-visible:outline-[var(--presentation-accent)]"
              onClick={() => href ? window.open(href, '_blank', 'noopener,noreferrer') : copy(true)}>
              <span className="grid h-11 w-11 place-items-center rounded-full text-white" style={{ background: color }}>
                <svg aria-hidden="true" width="23" height="23" fill="currentColor" viewBox={`0 0 ${icon.icon[0]} ${icon.icon[1]}`}><path d={String(icon.icon[4])}/></svg>
              </span>
              {name}
            </button>
          ))}
        </div>}
        <div className="mt-3 flex items-center gap-2 rounded-xl border border-[var(--presentation-border)] bg-[var(--presentation-canvas)] p-1.5">
          <input ref={field} aria-label="Public Space link" readOnly value={url} onFocus={e => e.currentTarget.select()}
            className="min-w-0 flex-1 bg-transparent px-2 py-2 text-sm"/>
          <button type="button" onClick={() => copy()} className="inline-flex min-h-11 items-center gap-2 rounded-lg bg-[var(--presentation-accent)] px-3 text-sm font-semibold text-[var(--presentation-accent-contrast)]"><Copy size={15}/>Copy link</button>
        </div>
        <p role="status" className="mt-2 text-sm empty:hidden">{status}</p>
        <div className="mt-3 flex gap-2">
          <button type="button" aria-expanded={qr} onClick={() => { setStatus(''); setQr(!qr) }} className={action + ' flex-1'}>{qr ? <><Share size={16}/>Social apps</> : <><QrCode size={17}/>QR code</>}</button>
          {typeof navigator.share === 'function' && <button type="button" onClick={share} className={action + ' flex-1'}><Share size={16}/>Share via…</button>}
        </div>
        {qr && <div className="mt-4 flex flex-col items-center gap-3 text-center">
          <QRCodeCanvas ref={canvas} value={`${window.location.origin}/api/v1/yullo/public/qr/${space.id}`} size={768} marginSize={4}
            style={{ width: 192, height: 192 }} aria-label={`QR code for ${space.displayName}`}/>
          <p className="text-sm text-[var(--presentation-muted)]">{['localhost','127.0.0.1','[::1]'].includes(window.location.hostname) ? 'Local preview only. Use the hosted Space to scan from a phone.' : 'Scan to open this Space and chat.'}</p>
          <button type="button" onClick={download} className={action}><Download size={16}/>Download PNG</button>
        </div>}
      </> : <p className="mt-2 text-sm">{space.isSubspace ? 'Make this Space and its parent Spaces live before sharing.' : 'Choose Make live before sharing this Space.'}</p>}
    </dialog>
  </>
}
