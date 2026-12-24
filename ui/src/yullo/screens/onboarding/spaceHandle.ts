// Match the server's ASCII namespace. Availability still requires server validation.
export function spaceHandle(name: string, draftId?: string | null) {
  const base = name.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase()
    .replace(/['’]/g, '').replace(/[^a-z0-9]+/g, '-').slice(0, 50).replace(/^-+|-+$/g, '')
  if (!base) return name.trim() && draftId ? 'space-' + draftId.slice(0, 8) : ''
  if (base.startsWith('draft-')) return ('my-' + base).slice(0, 50).replace(/-+$/, '')
  return base.length < 3 ? base + '-space' : base
}
