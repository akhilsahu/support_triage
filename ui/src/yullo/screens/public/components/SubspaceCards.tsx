import { ArrowUpRight } from 'lucide-react'
import type { PublicSpace } from '../../../services/aura/types'
import { openPreviewLink } from './ProfileLinks'

export function SubspaceCards({ cards }: { cards: NonNullable<PublicSpace['subspaceCards']> }) {
  return (
    <section aria-label="More to explore" className="my-6 w-full self-center text-start text-[var(--presentation-text)]" style={{ maxWidth: 'var(--presentation-content-width)' }}>
      <h2 className="mb-4 text-xl font-semibold">More to explore</h2>
      <div className="grid gap-3 [grid-template-columns:repeat(auto-fit,minmax(min(100%,250px),1fr))]">
        {cards.map(card => (
          <a key={card.url} href={card.url} target="_blank" rel="noopener noreferrer" onClick={openPreviewLink}
            className="flex min-w-0 items-center gap-3 rounded-[var(--presentation-radius)] border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-3 hover:border-[var(--presentation-accent-ink)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--presentation-accent-ink)]">
            <span aria-hidden="true" className="grid size-14 shrink-0 place-items-center overflow-hidden rounded-xl bg-[var(--presentation-accent-soft)] text-xl font-bold text-[var(--presentation-accent-ink)]">
              {card.imageUrl ? <img src={card.imageUrl} alt="" loading="lazy" className="size-full object-cover" /> : Array.from(card.title)[0]}
            </span>
            <span className="min-w-0 flex-1 break-words">
              <span className="block text-xs text-[var(--presentation-muted)]">{card.label}</span>
              <strong className="font-semibold">{card.title}</strong>
            </span>
            <ArrowUpRight size={18} aria-hidden="true" className="shrink-0" />
          </a>
        ))}
      </div>
    </section>
  )
}
