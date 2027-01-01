import { useContext, useEffect, useRef, useState } from 'react'
import { Quote, X } from 'lucide-react'
import { useAuraChat } from '../../../hooks/useAuraChat'
import { auraProvider } from '../../../services/aura'
import type { PublicSpace } from '../../../services/aura/types'
import { useYulloAppStore } from '../../../store/useYulloAppStore'
import { AuraComposer } from './AuraComposer'
import { MessageList } from './MessageList'
import { ReaderChat } from './ReaderPage'

type Post = NonNullable<PublicSpace['recentPosts']>[number]

export function PostQuestion({ post, selection }: {
  post: Post; selection: { quote: string }
}) {
  const dialog = useRef<HTMLDialogElement>(null)
  const [space, setSpace] = useState<PublicSpace>()
  const [failed, setFailed] = useState(false)
  const preview = !!useContext(ReaderChat)?.preview

  useEffect(() => {
    dialog.current?.showModal()
    let active = true
    setFailed(false)
    auraProvider.getPublicSpace(post.url.slice(1)).then(child => {
      if (!active) return
      if (!child?.id || child.id !== post.id || !child.isSubspace || !child.auraEnabled) {
        setFailed(true)
        return
      }
      setSpace({ ...child, ownerPreview: preview })
    }).catch(() => { if (active) setFailed(true) })
    return () => { active = false }
  }, [selection, post.id, post.url, preview])

  return <dialog ref={dialog} aria-label="Ask about this post"
    className="m-auto w-[min(94vw,32rem)] max-h-[85dvh] overflow-hidden rounded-2xl border border-[var(--presentation-border)] bg-[var(--presentation-canvas)] text-[var(--presentation-text)] shadow-xl backdrop:bg-black/50">
    <div className="flex max-h-[85dvh] flex-col">
      <div className="flex shrink-0 items-center gap-3 border-b border-[var(--presentation-border)] p-3">
        {post.imageUrl && <img src={post.imageUrl} alt="" className="size-12 rounded-lg object-cover" />}
        <h3 className="line-clamp-2 min-w-0 flex-1 break-words text-base font-semibold">{post.title}</h3>
        <button type="button" aria-label="Close post chat" className="grid size-11 place-items-center" onClick={() => dialog.current?.close()}><X size={18}/></button>
      </div>
      {failed ? <p role="alert" className="p-5">This post is unavailable for questions right now.</p>
        : space ? <PostThread space={space} selection={selection} />
        : <p role="status" className="p-5">Opening post…</p>}
    </div>
  </dialog>
}

function PostThread({ space, selection }: { space: PublicSpace; selection: { quote: string } }) {
  const accountId = useYulloAppStore(state => state.user?.id)
  // The post has its own session. Never replace the parent chat URL or reuse its messages.
  const chat = useAuraChat(space, { persist: false, network: !space.ownerPreview, accountId })
  const [quote, setQuote] = useState(selection.quote)
  const content = useRef<HTMLDivElement>(null)
  useEffect(() => {
    setQuote(selection.quote)
    content.current?.parentElement?.querySelector('input')?.focus()
  }, [selection])
  useEffect(() => {
    if (content.current) content.current.scrollTop = content.current.scrollHeight
  }, [chat.messages, chat.isTyping])
  const prefix = quote ? `“${quote}”\n\n` : ''
  return <ReaderChat.Provider value={{ preview: space.ownerPreview,
    profile: { handle: space.handle, displayName: space.displayName, avatar: space.avatarUrl },
    busy: chat.isSending, send: chat.sendMessage }}>
    <div ref={content} className="min-h-0 overflow-y-auto overscroll-contain">
      {chat.messages.length > 0 && <MessageList space={space} messages={chat.messages} isTyping={chat.isTyping} onRetry={chat.retryLastMessage} />}
    </div>
    <div className="shrink-0 p-3">
      {quote && <div className="mb-2 flex items-center gap-2 rounded-lg bg-[var(--presentation-accent-soft)] px-3 text-sm">
        <Quote size={15} /><span className="line-clamp-2 min-w-0 flex-1 break-words">{quote}</span>
        <button type="button" aria-label="Remove quote" className="py-3" onClick={() => setQuote('')}><X size={16}/></button>
      </div>}
      <AuraComposer disabled={chat.isSending} maxLength={(space.ownerPreview ? 500 : 1000) - prefix.length}
        placeholder={chat.messages.length ? 'Ask a follow-up…' : 'Ask about this post…'}
        onSend={text => { void chat.sendMessage(prefix + text.trim()); setQuote('') }} />
    </div>
  </ReaderChat.Provider>
}
