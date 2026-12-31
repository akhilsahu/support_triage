import { yulloConfig } from './index'

export function setProductIcons(isYullo: boolean) {
  const icon = document.head.querySelector<HTMLLinkElement>('link[rel="icon"]')
  if (icon) {
    icon.type = isYullo ? 'image/svg+xml' : 'image/jpeg'
    icon.href = isYullo ? yulloConfig.assets.favicon : '/favicon.jpg'
  }
  const touch = document.head.querySelector<HTMLLinkElement>('link[rel="apple-touch-icon"]')
  if (touch) touch.href = isYullo ? yulloConfig.assets.touchIcon : '/favicon.jpg'
}
