import { SocialShareLinks } from './SocialShareLinks'
import { useRef, useState } from 'react'
import { useQuery } from '@tanstack/react-query'
import { QrCode, X } from 'lucide-react'
import { QRCodeSVG } from 'qrcode.react'
import { yulloApiClient } from '../api/client'
import { useYulloAppStore } from '../store/useYulloAppStore'

const inks = ['#111827', '#154734', '#183C85', '#762449', '#633B14']
const button = 'rounded-lg border border-[var(--border)] px-3 py-2 text-sm hover:bg-[var(--surface-soft)] focus-visible:outline-[var(--accent)]'

export function SpaceQr({ spaceId, name, live, profileLogo, publicPath }: { publicPath?: string; spaceId: string; name: string; live: boolean; profileLogo?: string | null }) {
  const dialog = useRef<HTMLDialogElement>(null)
  const artwork = useRef<SVGSVGElement>(null)
  const [open, setOpen] = useState(false)
  const [ink, setInk] = useState(inks[0])
  const [caption, setCaption] = useState(name.slice(0, 36))
  const [qrLogo, setQrLogo] = useState<string | null>(null)
  const logo = qrLogo ?? profileLogo ?? ''
  const [instagram, setInstagram] = useState<'copied' | 'manual' | null>(null)
  const shareUrl = window.location.origin + '/' + publicPath
  const [error, setError] = useState('')
  const owner = useYulloAppStore(state => state.user?.id)
  const url = new URL('/api/v1/yullo/public/qr/' + spaceId, window.location.origin).href
  const stats = useQuery({
    queryKey: ['yullo', 'qr-opens', owner, spaceId],
    enabled: open && !!owner,
    queryFn: async () => (await yulloApiClient.get<{ opens: number | null }>(`/home/spaces/${spaceId}/qr-opens`)).data,
    retry: false,
  })

  async function exportCode(format: 'png' | 'svg' | 'print') {
    if (!artwork.current) return
    setError('')
    const printable = artwork.current.cloneNode(true) as SVGSVGElement
    printable.removeAttribute('style')
    const printTab = format === 'print' ? window.open('', '_blank') : null
    let source = ''
    let png = ''
    try {
      const image = printable.querySelector('image')
      if (image && logo && !logo.startsWith('data:')) {
        const response = await fetch(logo, { credentials: 'omit' })
        if (!response.ok) throw new Error('Could not load the profile logo for export.')
        const file = await response.blob()
        if (!file.type.startsWith('image/')) throw new Error('Could not read the profile logo for export.')
        const encoded = await new Promise<string>((resolve, reject) => {
          const reader = new FileReader()
          reader.onload = () => resolve(String(reader.result))
          reader.onerror = reject
          reader.readAsDataURL(file)
        })
        image.setAttribute('href', encoded)
      }
      const blob = new Blob([new XMLSerializer().serializeToString(printable)], { type: 'image/svg+xml' })
      source = URL.createObjectURL(blob)
      if (format === 'print') {
        if (!printTab) throw new Error()
        printTab.document.title = name
        const image = printTab.document.createElement('img')
        image.style.cssText = 'display:block;width:90%;max-width:480px;margin:40px auto'
        image.src = source
        printTab.document.body.append(image)
        await image.decode()
        printTab.print()
        return
      }
      if (format === 'png') {
        const image = new Image()
        image.src = source
        await image.decode()
        const canvas = document.createElement('canvas')
        canvas.width = image.width * 4
        canvas.height = image.height * 4
        const context = canvas.getContext('2d')
        if (!context) throw new Error()
        context.drawImage(image, 0, 0, canvas.width, canvas.height)
        png = canvas.toDataURL('image/png')
      }
      const link = document.createElement('a')
      link.href = png || source
      link.download = name + '-QR.' + format
      link.click()
    } catch {
      printTab?.close()
      setError(format === 'print' && !printTab ? 'Allow pop-ups to print this code.' : 'Could not export the QR code. Try uploading a logo to the Space or removing it from the QR.')
    } finally {
      if (source) window.setTimeout(() => URL.revokeObjectURL(source), 30000)
    }
  }

  return <>
    <button type="button" aria-label="Space QR code" title="Space QR code"
      className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md text-[var(--text-secondary)] hover:bg-[var(--surface-soft)] hover:text-[var(--text-primary)] focus-visible:outline-[var(--accent)]"
      onClick={() => { setOpen(true); setInstagram(null); dialog.current?.showModal() }}>
      <QrCode size={17} />
    </button>
    <dialog ref={dialog} onClose={() => setOpen(false)} aria-label="Space QR code"
      className="m-auto w-[min(92vw,400px)] max-h-[92dvh] overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-5 text-[var(--text-primary)] backdrop:bg-black/60">
      <div className="flex items-center justify-between">
        <h2 className="text-lg font-semibold">Space QR code</h2>
        <button aria-label="Close QR code" className="p-2" onClick={() => dialog.current?.close()}><X size={18}/></button>
      </div>
      <p className="text-sm">{live ? 'Scan to open this Space and chat.' : 'Visitors can use this code once the Space and its parent pages are live.'}</p>
      {['localhost', '127.0.0.1', '[::1]'].includes(location.hostname) &&
        <p className="mt-1 text-xs text-[var(--text-secondary)]">Local preview only. Use the hosted Space for a code that works on phones.</p>}
      {open && <svg ref={artwork} width="360" height="400" viewBox="0 0 360 400" role="img" aria-label={name + ' QR code'}
        style={{ display: 'block', width: 'min(100%, 264px)', height: 'auto', margin: '16px auto', borderRadius: 12 }}>
        <rect width="360" height="400" fill="#fff"/>
        <QRCodeSVG value={url} size={360} level="Q" marginSize={4} fgColor={ink} />
        {logo && <image href={logo} x="14" y="349" width="40" height="40" />}
        <text x={logo ? 203 : 180} y="377" fill={ink} fontFamily="sans-serif" fontWeight="bold" textAnchor="middle"
          fontSize={Math.min(21, (logo ? 272 : 320) / Math.max(1, caption.length))}>{caption}</text>
      </svg>}
      {live && publicPath && <div className="mb-3">
        <p className="text-sm font-medium">Share Space link</p>
        <SocialShareLinks compact url={shareUrl} onDestination={async isInstagram => {
          setInstagram(null)
          if (!isInstagram) return
          try {
            await navigator.clipboard.writeText(shareUrl)
            setInstagram('copied')
          } catch {
            setInstagram('manual')
          }
        }} />
        {instagram && <p role="status" className="text-xs">{instagram === 'copied'
          ? 'Link copied. Choose a chat in Instagram and paste the link.'
          : 'Copy this link for Instagram.'}</p>}
        {instagram === 'manual' && <input readOnly aria-label="Space link for Instagram" value={shareUrl}
          onFocus={event => event.currentTarget.select()} className="w-full bg-transparent text-sm" />}
      </div>}
      <div className="mb-3 flex items-center gap-2">
        {inks.map((color,i) => <button key={color} aria-label={['Charcoal','Forest','Blue','Berry','Brown'][i]}
          aria-pressed={color === ink} onClick={() => setInk(color)} style={{ backgroundColor: color }}
          className="h-7 w-7 rounded-full border border-[var(--border)] aria-pressed:outline aria-pressed:outline-offset-2 aria-pressed:outline-[var(--accent)]" />)}
        {logo ? <button className={button} onClick={() => setQrLogo('')}>Remove logo</button> :
          <label className={button + ' relative ml-auto cursor-pointer focus-within:outline'}>Add logo
            <input type="file" accept="image/png,image/jpeg,image/webp" className="sr-only" onChange={event => {
              const file = event.target.files?.[0]
              if (!file) return
              event.target.value = ''
              if (!/^image\/(png|jpeg|webp)$/.test(file.type) || file.size > 2000000) {
                setError('Choose a PNG, JPG or WebP logo under 2 MB.')
                return
              }
              const reader = new FileReader()
              reader.onload = () => { setQrLogo(String(reader.result)); setError('') }
              reader.onerror = () => setError('Could not read the logo.')
              reader.readAsDataURL(file)
            }} />
          </label>}
      </div>
      {qrLogo !== null && profileLogo && <button type="button" className={button + ' mb-3'} onClick={() => setQrLogo(null)}>
        Use profile logo
      </button>}
      <label className="text-sm">Caption
        <input className="mt-1 block w-full rounded-lg border border-[var(--border)] bg-transparent px-3 py-2 focus:border-[var(--accent)]"
          maxLength={36} value={caption} onChange={event => setCaption(event.target.value)}/>
      </label>
      <div className="my-3 flex flex-wrap gap-2">
        <button className={button} onClick={() => exportCode('png')}>Download PNG</button>
        <button className={button} onClick={() => exportCode('svg')}>SVG</button>
        <button className={button} onClick={() => exportCode('print')}>Print</button>
      </div>
      {error && <p role="alert" className="text-sm text-[var(--critical)]">{error}</p>}
      <p className="text-xs text-[var(--text-secondary)]">QR link opens · Last 30 days · {stats.isLoading ? 'Loading…' : stats.data?.opens ?? 'Unavailable'}</p>
    </dialog>
  </>
}
