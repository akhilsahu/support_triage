// Keep phone links in the same HTTPS format as other public profile links.
export const whatsappNumber = /^[1-9][0-9]{6,14}$/

export function whatsappLink(phone: string, message: string) {
  return 'https://wa.me/' + phone + (message ? '?text=' + encodeURIComponent(message) : '')
}

export function phoneLink(href: string) {
  const match = /^https:\/\/wa\.me\/(\d*)\/?(?:\?text=([^&#]*))?$/i.exec(href)
  if (!match) return null
  return { phone: match[1], message: new URL(href).searchParams.get('text') ?? '' }
}
