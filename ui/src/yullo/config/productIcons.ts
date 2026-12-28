import { yulloConfig } from './index'

export function setProductIcons(isYullo: boolean) {
  const href = isYullo ? yulloConfig.assets.logo : '/favicon.jpg'
  const icon = document.head.querySelector<HTMLLinkElement>('link[rel="icon"]')
  if (icon) {
    icon.type = isYullo ? 'image/png' : 'image/jpeg'
    icon.href = href
  }
  const touch = document.head.querySelector<HTMLLinkElement>('link[rel="apple-touch-icon"]')
  if (touch) touch.href = href
}
