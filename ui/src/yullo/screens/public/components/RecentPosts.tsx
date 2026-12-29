import { useRef, useState } from 'react'
import { PostQuestion } from './PostQuestion'
import { ArrowUpRight, MessageCircle } from 'lucide-react'
import type { PublicSpace } from '../../../services/aura/types'

export function RecentPosts({ posts }: { posts: NonNullable<PublicSpace['recentPosts']> }) {
  const [expanded, setExpanded] = useState(false)
  return (
    <section aria-label="Recent posts" className="my-6 w-full self-center text-start text-[var(--presentation-text)]" style={{ maxWidth: 'var(--presentation-content-width)' }}>
      <div className="mb-3 flex items-center justify-between gap-3">
        <h2 className="text-xl font-semibold">Recent posts</h2>
        {posts.length > 3 && <button type="button" aria-expanded={expanded} onClick={() => setExpanded(!expanded)}
          className="min-h-11 text-sm font-medium underline underline-offset-4">
          {expanded ? 'Show fewer' : `View all (${posts.length})`}
        </button>}
      </div>
      <div className="grid gap-3">
        {(expanded ? posts : posts.slice(0, 3)).map(post => (
          <PostCard key={post.id} post={post} />
        ))}
      </div>
    </section>
  )
}

function PostCard({ post }: { post: NonNullable<PublicSpace['recentPosts']>[number] }) {
  const card = useRef<HTMLElement>(null)
  const [selection, setSelection] = useState<{ quote: string }>()

  function ask() {
    const range = card.current?.ownerDocument.getSelection()
    const quote = range && card.current?.contains(range.anchorNode) && card.current.contains(range.focusNode)
      ? range.toString().trim().slice(0, 200) : ''
    setSelection({ quote })
  }

  return (
    <article ref={card} className="relative flex items-center gap-3 rounded-[var(--presentation-radius)] border border-[var(--presentation-border)] bg-[var(--presentation-surface)] p-3 transition-colors hover:border-[var(--presentation-accent-ink)] motion-reduce:transition-none">
      {post.imageUrl && <a href={post.url} target="_blank" rel="noopener noreferrer" aria-label={post.title} className="shrink-0">
        <img src={post.imageUrl} alt="" loading="lazy" className="h-20 w-20 rounded-lg object-cover sm:h-24 sm:w-28" />
      </a>}
      <div className="min-w-0 flex-1 space-y-1 break-words">
        {post.publishedAt && <time dateTime={post.publishedAt} className="text-xs text-[var(--presentation-muted)]">
          {new Date(post.publishedAt).toLocaleDateString(undefined, { day: 'numeric', month: 'short', year: 'numeric' })}
        </time>}
        <h3 className="line-clamp-2 font-semibold leading-snug">
          <a href={post.url} target="_blank" rel="noopener noreferrer" className="hover:underline">{post.title}</a>
        </h3>
        {post.excerpt && <p className="line-clamp-2 text-sm text-[var(--presentation-muted)]">{post.excerpt}</p>}
        <button type="button" aria-haspopup="dialog" aria-label={`Ask Aura about ${post.title}`}
          onMouseDown={event => event.preventDefault()} onClick={ask}
          className="inline-flex min-h-10 items-center gap-1.5 rounded-full bg-[var(--presentation-accent-soft)] px-3 text-sm font-medium text-[var(--presentation-accent-ink)]">
          <MessageCircle size={15} /> Ask Aura
        </button>
      </div>
      <a href={post.url} target="_blank" rel="noopener noreferrer" aria-label={`Open post · ${post.title}`}
        className="grid size-11 shrink-0 place-items-center rounded-full hover:bg-[var(--presentation-accent-soft)]">
        <ArrowUpRight size={18} aria-hidden="true" />
      </a>
      {selection && <PostQuestion post={post} selection={selection} />}
    </article>
  )
}
