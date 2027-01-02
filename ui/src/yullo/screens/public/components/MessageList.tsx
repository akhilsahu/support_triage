import { AuraMessage as AuraMessageType, PublicSpace } from '../../../services/aura/types'
import { AuraMessage } from './AuraMessage'
import { UserMessage } from './UserMessage'
import { ProfileCover } from './ProfileCover'
import { AuraMark, YulloWordmark } from '../../../components/YulloLogo'
import { safeUrl } from '../../../components/generative-ui/shared/safeUrl'
import './chat-styles.css'

interface MessageListProps {
  space: PublicSpace
  cover?: string
  messages: AuraMessageType[]
  isTyping: boolean
  onRetry: () => void
}

function isWaitingForContent(message: AuraMessageType) {
  return message.role === 'aura' && message.status === 'streaming'
    && !message.text.trim() && message.ui.length === 0
}

function ShowcaseHeader({ space, cover }: Pick<MessageListProps, 'space' | 'cover'>) {
  const avatar = safeUrl(space.avatarUrl)
  const artwork = safeUrl(cover)
  // The fixed page header already identifies a Space without cover artwork.
  if (!artwork) return null
  return (
    <div className="showcase-heading">
      <div className="showcase-cover">
        <img src={artwork} alt="" referrerPolicy="no-referrer" />
        <YulloWordmark className="absolute left-5 top-4 w-16 text-white" decorative />
      </div>
      <div className="showcase-title">
        <span aria-hidden="true">{avatar ? <img src={avatar} alt="" referrerPolicy="no-referrer" /> : Array.from(space.displayName)[0]}</span>
        <h2>{space.displayName}</h2>
      </div>
    </div>
  )
}

export function MessageList({ space, cover, messages, isTyping, onRetry }: MessageListProps) {
  const style = space.presentationConfig?.chatStyle ?? 'classic'
  const profile = style === 'profile' || style === 'profile2' || style === 'products'
  const latestMessage = messages[messages.length - 1]
  // message.start reserves a reply before its first visible text/card arrives.
  const showLoading = isTyping || Boolean(latestMessage && isWaitingForContent(latestMessage))

  return (
    <div data-chat-style={profile ? 'profile' : style} className={style === 'showcase' || profile ? 'w-full' : 'w-full px-4 py-6'}>
      <div className="chat-thread flex flex-col gap-2 w-full max-w-[900px] mx-auto pb-4">
        {profile && <div className="profile-masthead">
          <div className="profile-credit"><YulloWordmark className="block w-[70px]" /><span>@{space.handle}</span></div>
          {style !== 'profile2' && style !== 'products' && space.presentationConfig?.sections.some(section => section.type === 'identity' && section.visible) &&
            <ProfileCover space={space} cover={cover} />}
        </div>}
        {style === 'showcase' && <ShowcaseHeader space={space} cover={cover} />}
        {messages.map((msg) => (
          isWaitingForContent(msg) ? null : msg.role === 'user'
            ? <UserMessage key={msg.id} space={space} message={msg} />
            : <AuraMessage key={msg.id} spaceId={space.id!} space={space} message={msg} onRetry={onRetry} />
        ))}
        
        {showLoading && (
          <div role="status" aria-live="polite" aria-atomic="true" className="flex gap-4 w-full mx-auto py-6">
            <AuraMark />
            <div aria-hidden="true" className="flex items-center gap-1.5 h-8">
              <span className="w-1.5 h-1.5 bg-[var(--presentation-accent)] rounded-full motion-safe:animate-bounce [animation-delay:-0.3s]"
                style={{ backgroundColor: 'color-mix(in srgb, var(--presentation-accent), var(--presentation-text) 25%)' }} />
              <span className="w-1.5 h-1.5 bg-teal-500 rounded-full motion-safe:animate-bounce [animation-delay:-0.15s]"
                style={{ backgroundColor: 'oklch(from var(--presentation-accent) 0.65 0.16 calc(h + 120))' }} />
              <span className="w-1.5 h-1.5 bg-rose-500 rounded-full motion-safe:animate-bounce"
                style={{ backgroundColor: 'oklch(from var(--presentation-accent) 0.65 0.16 calc(h + 240))' }} />
            </div>
            <span className="self-center text-sm text-[var(--presentation-muted)]">
              {isTyping ? 'Preparing reply…' : 'Writing reply…'}
            </span>
          </div>
        )}
      </div>
    </div>
  )
}
