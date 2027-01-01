import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'

export function reelUrl(raw: string) {
  const href = safeUrl(raw.trim())
  if (!href?.startsWith('https://') || href.length > 2083) return
  const url = new URL(href)
  if (url.port) return
  if (url.hostname === 'www.instagram.com' || url.hostname === 'instagram.com') {
    if (!/^\/(?:reel|p)\/[\w-]+\/?$/.test(url.pathname)) return
    url.search = ''
    url.hash = ''
    return url
  }
  if (/\.(mp4|webm|m4v|ogv)$/i.test(url.pathname)) return url
}
