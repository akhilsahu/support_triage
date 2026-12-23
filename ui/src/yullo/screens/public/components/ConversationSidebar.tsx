import type { PublicSpace } from '../../../services/aura/types'
import { ReaderBook, resourceTitle } from './CollectionReader'
import { PublicResources, SourceToggle } from './PublicResources'
import { useEffect, useRef, useState } from 'react'
import { motion, useReducedMotion } from 'framer-motion'
import { History, LogOut, MessageSquare, Plus, UserRound, X } from 'lucide-react'
import './conversationSidebar.css'
import type { ConversationHistoryItem } from '../../../services/aura/conversationCache'

interface ConversationSidebarProps {
  id: string
  spaceId?: string
  previewFiles?: PublicSpace["readerResources"]
  open: boolean
  onOpenChange: (open: boolean) => void
  history: ConversationHistoryItem[]
  conversationId: string | null
  isSending: boolean
  onSelect: (id: string) => void
  onNew: () => void
  accountName?: string
  signInHref?: string
  onSignOut?: () => void
  loading?: boolean
  hasMore?: boolean
  onLoadMore?: () => void
  onRetry?: () => void
  error?: string
}

export function ConversationSidebar({ id, spaceId, previewFiles, open, onOpenChange, history, conversationId, isSending, onSelect, onNew, accountName, signInHref, onSignOut, loading, hasMore, onLoadMore, onRetry, error }: ConversationSidebarProps) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [expanded, setExpanded] = useState(false)
  useEffect(() => { if (!open) setExpanded(false) }, [open])
  const reduceMotion = useReducedMotion()
  const transition = { duration: reduceMotion ? 0.12 : 0.22, ease: [0.32, 0.72, 0, 1] as const }
  useEffect(() => {
    if (open && !dialog.current?.open) dialog.current?.showModal()
  }, [open])

  return (
    <dialog
      ref={dialog}
      id={id}
      aria-labelledby={`${id}-title`}
      aria-describedby={`${id}-description`}
      onClose={event => { if (event.target === event.currentTarget) onOpenChange(false) }}
      onCancel={event => {
        if (event.target !== event.currentTarget) return
        // Keep native focus containment until the exit animation finishes.
        event.preventDefault()
        onOpenChange(false)
      }}
      onClick={event => { if (event.target === event.currentTarget) onOpenChange(false) }}
      className="fixed inset-0 m-0 h-[100dvh] max-h-[100dvh] w-full max-w-none overflow-hidden border-0 bg-transparent p-0 text-[var(--presentation-text)] backdrop:bg-transparent"
    >
      <motion.div aria-hidden="true" className="absolute inset-0 bg-black/25 backdrop-blur-[2px]"
        initial={false} animate={{ opacity: open ? 1 : 0 }} transition={transition}
        onClick={() => onOpenChange(false)} />
      <motion.div
        initial={false}
        animate={{ opacity: open ? 1 : 0, transform: open || reduceMotion ? 'translateX(0%)' : 'translateX(-100%)' }}
        transition={transition}
        onAnimationComplete={() => {
          if (!open && dialog.current?.open) dialog.current.close()
        }}
        className="yullo-chat-drawer relative h-full w-[min(22rem,calc(100vw-1rem))] border-r border-[var(--presentation-border)] bg-[var(--presentation-canvas)] shadow-xl"
      >
      <div className="flex h-full flex-col pb-[env(safe-area-inset-bottom)]">
        <div className="yullo-chat-drawer__header flex items-center justify-between gap-3 px-5 py-5">
          <h2 id={`${id}-title`} className="text-[22px] font-bold tracking-tight">Explore & chat</h2>
          <button type="button" autoFocus onClick={() => onOpenChange(false)} aria-label="Close chat history"
            className="yullo-chat-drawer__close flex h-11 w-11 shrink-0 items-center justify-center rounded-full hover:bg-[var(--presentation-surface)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--presentation-accent)]">
            <X size={20} aria-hidden="true" />
          </button>
        </div>
        <div className="px-5 pb-5 pt-1">
          <button type="button" onClick={onNew} disabled={isSending}
            className="yullo-chat-drawer__new flex min-h-14 w-full items-center gap-3 rounded-2xl border border-[var(--presentation-border)] bg-[var(--presentation-surface)] px-4 py-3 text-sm font-medium hover:border-[var(--presentation-accent)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--presentation-accent)] disabled:cursor-wait disabled:opacity-50">
            <span className="yullo-chat-drawer__new-icon"><Plus size={21} strokeWidth={2.5} aria-hidden="true" /></span><span className="text-[15px] font-semibold">New chat</span>
          </button>
        </div>
        {previewFiles ? (
          <section aria-label="Sources" className="yullo-chat-drawer__sources shrink-0 border-b border-[var(--presentation-border)] px-5 pb-5">
            <SourceToggle expanded={expanded} listId={`${id}-files`} count={previewFiles.length} onToggle={() => setExpanded(value => !value)} />
            <div id={`${id}-files`} hidden={!expanded} className="max-h-[30vh] overflow-y-auto overscroll-contain pt-2">
              {open && expanded && previewFiles.map(file => <ReaderBook key={file.href} compact owner files={[file]} label={resourceTitle(file.title)} />)}
              {!previewFiles.length && <p>No documents to preview yet.</p>}
            </div>
          </section>
        ) : spaceId && <PublicResources key={spaceId} spaceId={spaceId} open={open} portalContainer={dialog.current} />}
        <nav aria-label="Chat history" className="min-h-0 flex-1 overflow-y-auto overscroll-contain px-5 pb-5 pt-5">
          <p className="yullo-chat-drawer__section-title"><History size={16} aria-hidden="true" />Recent chats</p>
          {history.length ? (
            <ul className="space-y-1">
              {history.map(item => (
                <li key={item.id}>
                  <button type="button" onClick={() => onSelect(item.id)} disabled={isSending}
                    aria-current={conversationId === item.id ? 'page' : undefined}
                    title={item.title}
                    className={`yullo-chat-drawer__conversation flex min-h-12 w-full items-start gap-3 rounded-lg border-l-2 px-3 py-3 text-left text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--presentation-accent)] disabled:cursor-wait disabled:opacity-50 ${conversationId === item.id
                      ? 'border-[var(--presentation-accent)] bg-[var(--presentation-accent-soft)] font-semibold'
                      : 'border-transparent hover:bg-[var(--presentation-surface)]'}`}>
                    <span className="yullo-chat-drawer__chat-icon"><MessageSquare size={17} aria-hidden="true" /></span>
                    <span className="min-w-0 flex-1">
                      <span className="block truncate">{item.title}</span>
                      {item.updatedAt && <time dateTime={new Date(item.updatedAt).toISOString()} className="mt-1 block text-xs font-normal text-[var(--presentation-muted)]">
                        {new Date(item.updatedAt).toLocaleDateString(undefined, { month: 'short', day: 'numeric' })}
                      </time>}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          ) : !loading && !error && <div className="yullo-chat-drawer__empty"><span className="yullo-chat-drawer__empty-icon"><MessageSquare size={25} aria-hidden="true" /></span><p className="mt-4 text-base font-semibold">Your next conversation starts here.</p><p className="mt-2 text-sm leading-6 text-[var(--presentation-muted)]">Ask a question. Your chats will appear here so you can pick up where you left off.</p></div>}
          {loading && <p role="status" className="px-3 py-4 text-sm text-[var(--presentation-muted)]">Loading saved chats…</p>}
          {hasMore && <button type="button" disabled={loading} onClick={onLoadMore} className="min-h-11 px-3 text-sm underline">More chats</button>}
          {error && <p role="status" className="px-3 py-3 text-sm text-[var(--presentation-muted)]">{error} <button type="button" disabled={loading || isSending} onClick={onRetry} className="underline disabled:opacity-50">Try again</button></p>}
        </nav>
        {previewFiles ? <p id={`${id}-description`} className="border-t border-[var(--presentation-border)] px-5 py-4 text-sm text-[var(--presentation-muted)]">Preview chats clear when you leave. Visitors see shared files only.</p> : <div className="yullo-chat-drawer__footer border-t border-[var(--presentation-border)] px-5 py-5 text-[13px] leading-relaxed text-[var(--presentation-muted)]">
          {isSending && <p role="status" className="mb-2">You can switch chats when the reply finishes.</p>}
          <p id={`${id}-description`}>{accountName ? 'Chats sync with your Yullo account. Drafts stay in this browser.' : 'Saved in this browser. Sign in to keep chats across devices.'}</p>
          {accountName ? <div className="mt-3 flex items-center justify-between gap-3">
            <span className="flex min-w-0 items-center gap-2.5 text-sm font-semibold text-[var(--presentation-text)]"><span className="yullo-chat-drawer__account-icon"><UserRound size={17} aria-hidden="true" /></span><span className="truncate">{accountName}</span></span>
            <button type="button" onClick={onSignOut} disabled={isSending} className="yullo-chat-drawer__sign-out flex min-h-11 shrink-0 items-center gap-1.5 rounded-lg px-2 font-medium disabled:opacity-50"><LogOut size={15} aria-hidden="true" />Sign out</button>
          </div> : signInHref && <a href={signInHref} aria-disabled={isSending || undefined} onClick={event => { if (isSending) event.preventDefault() }}
            className={`mt-3 inline-flex min-h-11 items-center text-sm font-medium text-[var(--presentation-text)] underline ${isSending ? 'opacity-50' : ''}`}>Sign in to Yullo</a>}
        </div>}
      </div>
      </motion.div>
    </dialog>
  )
}
