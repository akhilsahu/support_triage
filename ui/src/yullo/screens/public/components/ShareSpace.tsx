import { useRef, useState } from 'react'
import { Copy, Download, QrCode, Share, X } from 'lucide-react'
import { QRCodeCanvas } from 'qrcode.react'
import { SocialShareLinks } from '../../../components/SocialShareLinks'
import type { PublicSpace } from '../../../services/aura/types'

const action = 'inline-flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[var(--presentation-border)] px-3 text-sm font-medium hover:bg-[var(--presentation-accent-soft)]'

export function ShareSpace({ space, sectionId }: { space: PublicSpace; sectionId?: string }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const field = useRef<HTMLInputElement>(null)
  const canvas = useRef<HTMLCanvasElement>(null)
  const [status, setStatus] = useState('')
  const [qr, setQr] = useState(false)
  const path = sectionId && space.ownerPreview ? undefined : space.sharePath
  const url = path ? window.location.origin + '/' + path + (sectionId ? '#section-' + sectionId : '') : ''
  const label = sectionId ? 'Share this section' : 'Share this Space'
  async function copy(instagram = false) {
    try {
      await navigator.clipboard.writeText(url)
      setStatus(instagram ? 'Link copied. Choose a chat in Instagram and paste the link.' : 'Link copied')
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
    <button type="button" aria-haspopup="dialog" aria-label={label}
      onClick={() => { setStatus(''); setQr(false); dialog.current?.showModal() }}
      className="inline-flex min-h-11 items-center gap-1.5 text-sm font-medium text-[var(--presentation-text)] transition-opacity hover:opacity-70">
      <Share size={16} aria-hidden="true" /><span className="hidden sm:inline">Share</span>
    </button>
    <dialog ref={dialog} aria-label={label} className="m-auto max-h-[92dvh] w-[min(94vw,28rem)] overflow-y-auto rounded-2xl border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-4 text-[var(--presentation-text)] shadow-xl backdrop:bg-black/50 sm:p-5">
      <div className="flex items-center justify-between gap-2">
        <h2 className="min-w-0 break-words text-lg font-semibold">Share {space.displayName}</h2>
        <button type="button" aria-label="Close sharing" className="p-2" onClick={() => dialog.current?.close()}><X size={18}/></button>
      </div>
      {url ? <>
        <p className="text-sm text-[var(--presentation-muted)]">Only the live {sectionId ? 'section' : 'Space'} is shared. Your chat stays private.</p>
        {!qr && <SocialShareLinks url={url} onDestination={instagram => instagram ? copy(true) : setStatus('')} />}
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
          <QRCodeCanvas ref={canvas} value={sectionId ? url : `${window.location.origin}/api/v1/yullo/public/qr/${space.id}`} size={768} marginSize={4}
            style={{ width: 192, height: 192 }} aria-label={`QR code for ${space.displayName}`}/>
          <p className="text-sm text-[var(--presentation-muted)]">{['localhost','127.0.0.1','[::1]'].includes(window.location.hostname) ? 'Local preview only. Use the hosted Space to scan from a phone.' : 'Scan to open this Space and chat.'}</p>
          <button type="button" onClick={download} className={action}><Download size={16}/>Download PNG</button>
        </div>}
      </> : <p className="mt-2 text-sm">{sectionId && space.ownerPreview ? 'Open the live page to share this section.' : space.isSubspace ? 'Make this Space and its parent Spaces live before sharing.' : 'Choose Make live before sharing this Space.'}</p>}
    </dialog>
  </>
}
