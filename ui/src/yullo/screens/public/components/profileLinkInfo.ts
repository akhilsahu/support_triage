import {
  faAmazon, faSpotify, faStripe, faFacebookF, faGithub, faInstagram, faLinkedinIn, faPinterestP, faRedditAlien,
  faSnapchat, faTelegram, faThreads, faTiktok, faWhatsapp, faXTwitter, faYoutube,
} from '@fortawesome/free-brands-svg-icons'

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

export function linkInfo(href: string) {
  let url: URL
  try { url = new URL(href) } catch { return }
  if (!/^https?:$/.test(url.protocol) || url.username || url.password) return
  const host = url.hostname.replace(/^www\./, '')
  const path = url.pathname.replace(/\/$/, '')
  const network = networks.find(([, , domains]) => domains.some(domain => host === domain || host.endsWith('.' + domain)))
  const brand = network?.[0]
  const home = host === 'yullo.co' && !path
  const explore = host === 'yullo.co' && path === '/yullo/explore'
  const instagram = brand === 'Instagram' && /^\/[a-zA-Z0-9_.]+$/.test(path)
  const name = home ? 'Yullo' : explore ? 'Explore profiles' : brand || host
  const detail = home ? 'Create your own profile' : explore ? 'Browse the Yullo directory'
    : instagram ? '@' + path.slice(1) : path ? path.slice(1).split('/').join(' / ') : host
  return { name, host, path, detail, home, explore, brand, icon: network?.[1].icon }
}
