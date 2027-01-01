import { photoSelection } from './PhotoQuestion'
import { ReaderChat } from './ReaderPage'
import { useContext, useRef, useState } from 'react'
import { ArrowUp } from 'lucide-react'

interface AuraComposerProps {
  onSend: (text: string) => void
  disabled?: boolean
  placeholder?: string
  maxLength?: number
  photos?: { key: string; src: string }[]
}

export function AuraComposer({ onSend, disabled, photos = [], placeholder = 'Ask anything...', maxLength }: AuraComposerProps) {
  const [input, setInput] = useState('')

  const picker = useRef<HTMLDialogElement>(null)
  const chat = useContext(ReaderChat)

  const handleSubmit = (e: React.SyntheticEvent) => {
    e.preventDefault()
    if (input.trim() && !disabled) {
      if (chat && !chat.preview && photos.length > 1 && input.length <= 500 &&
          /\b(pic|photo|picture|image|shot)\b/i.test(input) &&
          /\b(happening|doing|wearing|holding|describe|visible|background|colou?r|who|where|what.s going on)\b/i.test(input)) {
        picker.current?.showModal()
        return
      }
      onSend(input)
      setInput('')
    }
  }

  return (
    <div className="chat-compose-wrapper relative mx-auto w-full max-w-[820px]">
      {photos.length > 1 && <dialog ref={picker} aria-label="Choose a photo" className="m-auto w-[min(94vw,28rem)] max-h-[90dvh] rounded-2xl bg-[var(--presentation-surface)] p-4 text-[var(--presentation-text)] backdrop:bg-black/60">
        <h2 className="font-semibold">Which photo should Aura look at?</h2>
        <p className="my-3 break-words text-sm text-[var(--presentation-muted)]">{input}</p>
        <div className="grid grid-cols-3 gap-2">
          {photos.map(({ key, src }, i) => <button key={key} aria-label={`Ask about photo ${i + 1}`} disabled={disabled}
            onClick={() => {
              picker.current?.close()
              chat?.send(input.trim(), photoSelection(key))
              setInput('')
            }}>
            <img src={src} alt="" loading="lazy" className="aspect-square w-full rounded-lg object-cover"/>
          </button>)}
        </div>
        <div className="mt-3 flex justify-between text-sm">
          <button className="min-h-11" onClick={() => picker.current?.close()}>Cancel</button>
          <button className="min-h-11 underline" onClick={() => { picker.current?.close(); onSend(input); setInput('') }}>Send without photo</button>
        </div>
      </dialog>}
      <form onSubmit={handleSubmit} className="chat-compose relative">
        <input
          type="text"
          value={input}
          onChange={(e) => setInput(e.target.value)}
          disabled={disabled}
          onKeyDown={event => {
            if (event.key === 'Enter' && !event.nativeEvent.isComposing) handleSubmit(event)
          }}
          aria-label="Your message"
          placeholder={placeholder}
          maxLength={maxLength}
          className="w-full bg-[var(--presentation-surface)] border border-[var(--presentation-border)] text-[var(--presentation-text)] placeholder:text-[var(--presentation-muted)] rounded-2xl py-4 pl-6 pr-14 focus:outline-none focus:ring-2 focus:ring-[var(--presentation-accent-soft)] focus:border-[var(--presentation-accent)] shadow-[0_2px_12px_rgba(0,0,0,0.04)] text-base disabled:opacity-50 transition-colors"
        />
        <button
          type="button"
          onClick={handleSubmit}
          aria-label="Send message"
          disabled={disabled || !input.trim()}
          className="absolute right-3 top-1/2 -translate-y-1/2 w-9 h-9 flex items-center justify-center rounded-xl bg-[var(--presentation-accent)] text-[var(--presentation-accent-contrast)] disabled:opacity-40 transition-opacity hover:opacity-85"
        >
          <ArrowUp className="w-5 h-5" />
        </button>
      </form>
    </div>
  )
}
