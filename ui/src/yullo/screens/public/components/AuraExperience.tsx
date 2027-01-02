import { ProfileLinks } from './ProfileLinks'
import { phoneLink, whatsappNumber } from '../../../services/whatsapp'
import { recentPhotos } from './PhotoQuestion'
import { useLayoutEffect, useRef } from 'react'
import { PublicSpace } from '../../../services/aura/types'
import { AuraViewState } from '../PublicYulloLink'
import { useAuraChat } from '../../../hooks/useAuraChat'
import { AuraIntro } from './AuraIntro'
import { MessageList } from './MessageList'
import { AuraComposer } from './AuraComposer'
import type { SpacePresentationConfig } from '../../appearance/presentation/schema'

import { AppearancePreviewContent } from '../../appearance/preview/types'

interface AuraExperienceProps {
  questions?: React.ReactNode
  reviews?: React.ReactNode
  space: PublicSpace
  presentation: SpacePresentationConfig
  headerIdentity?: boolean
  heroAssetUrl?: string
  heroAssetAltText?: string
  viewState: AuraViewState
  chat: ReturnType<typeof useAuraChat>
  onMessageSent: (text: string) => void
  onIdentityVisibilityChange: (isVisible: boolean) => void
  previewContent?: AppearancePreviewContent
}

export function AuraExperience({ questions, reviews, space, presentation, headerIdentity, heroAssetUrl, heroAssetAltText, viewState, chat, onMessageSent, onIdentityVisibilityChange, previewContent }: AuraExperienceProps) {
  const contacts = space.socialLinks?.filter(link => whatsappNumber.test(phoneLink(link)?.phone ?? ''))
  const hasMessages = chat.messages.length > 0 || viewState === 'conversation' || viewState === 'transitioning'
  const viewportRef = useRef<HTMLDivElement>(null)
  const followOutputRef = useRef(true)
  const lastHeight = useRef(0)
  const lastMessageRef = useRef<string>()

  useLayoutEffect(() => {
    const viewport = viewportRef.current
    if (!viewport || !chat.messages.length) return
    const latest = chat.messages[chat.messages.length - 1]
    if (latest.role === 'user' && latest.id !== lastMessageRef.current) followOutputRef.current = true
    lastMessageRef.current = latest.id
    // Scroll only the transcript, without restarting a smooth scroll for every token.
    if (followOutputRef.current) viewport.scrollTop = viewport.scrollHeight
  }, [chat.messages, chat.isTyping])

  // Image loads and responsive grid changes can move the latest reply after it renders.
  useLayoutEffect(() => {
    const viewport = viewportRef.current
    if (!viewport || !hasMessages || typeof ResizeObserver === 'undefined') return
    const observer = new ResizeObserver(() => {
      lastHeight.current = viewport.scrollHeight
      if (followOutputRef.current) viewport.scrollTop = viewport.scrollHeight
    })
    observer.observe(viewport)
    for (const child of Array.from(viewport.children)) observer.observe(child)
    return () => observer.disconnect()
  }, [hasMessages, chat.messagesBefore, chat.messages.length])

  const handleSend = (text: string) => {
    if (chat.isSending) return
    onMessageSent(text)
    chat.sendMessage(text)
  }

  return (
    <div className="min-h-0 flex-1 w-full flex flex-col relative overflow-hidden">
      
      {/* Scrollable Viewport */}
      <div ref={viewportRef} className="min-h-0 flex-1 overflow-y-auto overscroll-contain w-full"
        onScroll={event => {
          const viewport = event.currentTarget
          // Browser scroll anchoring can fire before ResizeObserver on a width change.
          if (followOutputRef.current && lastHeight.current !== viewport.scrollHeight && typeof ResizeObserver !== 'undefined') return
          followOutputRef.current = viewport.scrollHeight - viewport.clientHeight - viewport.scrollTop < 64
        }}>
        <AuraIntro
          enquiry={chat.enquiry}
          space={space} 
          presentation={presentation}
          headerIdentity={headerIdentity}
          heroAssetUrl={heroAssetUrl}
          heroAssetAltText={heroAssetAltText}
          onSelectPrompt={handleSend} 
          onIdentityVisibilityChange={onIdentityVisibilityChange}
          previewContent={previewContent}
        />
        {reviews}
        {questions}
        {chat.messagesBefore && <button type="button" disabled={chat.isSending} onClick={() => { followOutputRef.current = false; void chat.loadOlderMessages() }}
          className="mx-auto block min-h-11 px-4 text-sm text-[var(--presentation-text)] underline">Earlier messages</button>}
        
        {hasMessages && (
          <MessageList
            cover={heroAssetUrl}
            space={space}
            messages={chat.messages} 
            isTyping={chat.isTyping} 
            onRetry={chat.retryLastMessage}
          />
        )}
        {chat.enquiry && !!contacts?.length && (
          <ProfileLinks links={contacts} enquiry={chat.enquiry} />
        )}
      </div>

      {/* Reserve the same composer space before and after sending. */}
      <div className={`chat-dock w-full shrink-0 border-t py-4 ${
        hasMessages 
          ? 'bg-[color:var(--presentation-surface)]/90 backdrop-blur-md border-[var(--presentation-border)]'
          : 'border-transparent'
      }`} style={{ paddingInline: 'var(--profile-gutter, clamp(16px, 4vw, 48px))' }}>
        <div className="w-full mx-auto pointer-events-auto" style={{ maxWidth: 'var(--presentation-content-width)' }}>
          <AuraComposer
            placeholder={presentation.chatStyle === 'products' ? 'Ask about these products…' : presentation.chatStyle === 'profile2' ? 'Ask Aura about ' + space.displayName.split(' · ')[0].slice(0, 32) + '…' : undefined}
            photos={recentPhotos(space, chat.messages)}
            onSend={handleSend}
            disabled={chat.isSending}
          />
        </div>
      </div>
    </div>
  )
}
