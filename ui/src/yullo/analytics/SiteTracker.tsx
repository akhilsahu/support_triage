import { useEffect } from 'react'
import { useLocation } from 'react-router-dom'

type View = { id: string; visitor: string; page: string; source: string; seconds: number }
type Sink = (view: View) => void

const collect: Sink = view => {
  void fetch('/api/v1/yullo/site-analytics/views', {
    method: 'POST', credentials: 'omit', referrerPolicy: 'no-referrer', keepalive: true,
    headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(view),
  }).catch(() => { /* Measurement must never interrupt navigation. */ })
}

let tab: string | undefined
function visitor() {
  if (tab) return tab
  const key = 'yullo.analytics.tab'
  let id = crypto.randomUUID() as string
  try {
    id = sessionStorage.getItem(key) || id
    sessionStorage.setItem(key, id)
  } catch { /* Use an in-memory tab identifier when storage is blocked. */ }
  tab = id
  return id
}

function referral() {
  try {
    const host = new URL(document.referrer).hostname.toLowerCase()
    if (/(^|\.)yullo\.co$/.test(host) || host.length > 160) return ''
    return /^(?:[a-z0-9-]+\.)+[a-z]{2,63}$/.test(host) ? host : ''
  } catch { return '' }
}

export function SiteTracker({ send = collect }: { send?: Sink }) {
  const { pathname } = useLocation()
  useEffect(() => {
    if (!['yullo.co', 'www.yullo.co'].includes(location.hostname) || !window.isSecureContext ||
        navigator.webdriver || navigator.doNotTrack === '1' ||
        ('globalPrivacyControl' in navigator && navigator.globalPrivacyControl) ||
        import.meta.env.VITE_YULLO_ANALYTICS === 'off') return

    const page = pathname.toLowerCase().replace(/\/+$/, '').replace(/^\/yullo\/spaces\/(?!new(?:\/|$))[^/]+/, '/yullo/spaces/space') || '/'
    if (/^\/(app|admin|management|support247|api)(\/|$)/.test(page) || page.length > 200 ||
        !/^\/[a-z0-9_/-]*$/.test(page)) return
    const view = { id: crypto.randomUUID(), visitor: visitor(), source: referral(), page }
    let visibleSince: number | undefined
    let elapsed = 0
    let timer: number | undefined
    function update() {
      const now = performance.now()
      if (visibleSince !== undefined) elapsed += now - visibleSince
      visibleSince = now
      send({ ...view, seconds: Math.min(86400, Math.floor(elapsed / 1000)) })
    }
    function pause() {
      window.clearInterval(timer)
      if (visibleSince !== undefined) update()
      visibleSince = undefined
    }
    function resume() {
      if (document.hidden || visibleSince !== undefined) return
      update()
      timer = window.setInterval(update, 60000)
    }
    const change = () => document.hidden ? pause() : resume()
    // Skip transient redirects and the development StrictMode mount.
    const start = window.setTimeout(resume, 0)
    document.addEventListener('visibilitychange', change)
    window.addEventListener('pagehide', pause)
    window.addEventListener('pageshow', resume)
    return () => {
      window.clearTimeout(start)
      pause()
      document.removeEventListener('visibilitychange', change)
      window.removeEventListener('pagehide', pause)
      window.removeEventListener('pageshow', resume)
    }
  }, [pathname, send])
  return null
}
