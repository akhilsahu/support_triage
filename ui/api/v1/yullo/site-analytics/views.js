import { isIP } from 'node:net'

// Mask before forwarding. Ignore ambiguous proxy chains or malformed addresses.
function networkPrefix(ip) {
  if (isIP(ip) === 4) return ip.split('.').slice(0, 3).join('.') + '.0/24'
  if (isIP(ip) !== 6 || ip.includes('%')) return null
  const [left, right] = ip.split('::')
  const groups = left ? left.split(':') : []
  if (right !== undefined) {
    const tail = right ? right.split(':') : []
    groups.push(...Array(8 - groups.length - tail.length - Number(right.includes('.'))).fill('0'), ...tail)
  }
  return groups.slice(0, 3).join(':') + '::/48'
}

// Vercel resolves this function before the generic external /api rewrite.
// Forward only the collection fields. Only the Yullo session cookie belongs on this first-party API request.
export async function POST(request) {
  const origin = request.headers.get('origin')
  if (!['https://yullo.co', 'https://www.yullo.co'].includes(origin) ||
      origin !== new URL(request.url).origin) return new Response(null, { status: 403 })
  if (!request.headers.get('content-type')?.startsWith('application/json')) {
    return new Response(null, { status: 415 })
  }
  if (request.headers.get('dnt') === '1' || request.headers.get('sec-gpc') === '1') {
    return new Response(null, { status: 204 })
  }
  const body = await request.text()
  if (body.length > 2048) return new Response(null, { status: 413 })
  const headers = new Headers({
    'Content-Type': 'application/json',
    'User-Agent': request.headers.get('user-agent') || '',
    Origin: origin,
  })
  if (request.headers.get('x-yullo-analytics') === '2') {
    headers.set('x-yullo-analytics', '2')
    const session = request.headers.get('cookie')?.match(/(?:^|;\s*)(__Host-yullo_session=[a-f0-9]{64})(?:;|$)/)
    if (session) {
      headers.set('cookie', session[1])
      headers.set('x-yullo-csrf', request.headers.get('x-yullo-csrf') || '')
    }
  }
  const network = networkPrefix(request.headers.get('x-vercel-forwarded-for') || request.headers.get('x-forwarded-for') || '')
  if (network) headers.set('x-yullo-network', network)
  for (const key of ['country', 'country-region', 'city']) {
    const hint = request.headers.get('x-vercel-ip-' + key)
    if (hint) headers.set('x-vercel-ip-' + key, hint)
  }
  const response = await fetch('https://api.support247.chat/api/v1/yullo/site-analytics/views', {
    method: 'POST', headers, body, redirect: 'error', signal: AbortSignal.timeout(5000),
  })
  return new Response(null, { status: response.status })
}
