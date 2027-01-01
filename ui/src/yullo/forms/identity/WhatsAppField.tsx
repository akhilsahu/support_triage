import { phoneLink, whatsappLink } from '../../services/whatsapp'

const input = 'mt-1 w-full rounded-lg border border-[var(--border)] bg-[var(--surface-soft)] px-3 py-2 text-sm focus:outline-[var(--accent)]'

export function WhatsAppField({ value, change }: { value: string; change: (value: string) => void }) {
  const { phone, message } = phoneLink(value)!
  return (
    <div className="min-w-0 flex-1 space-y-2 text-xs">
      <label className="block font-medium">WhatsApp number with country code
        <input type="tel" autoComplete="off" placeholder="+91 98765 43210" className={input}
          value={phone ? '+' + phone : ''} onChange={event => {
            const digits = event.target.value.replace(/[\s()+.-]/g, '')
            if (/^\d*$/.test(digits)) change(whatsappLink(digits, message))
          }} />
      </label>
      <label className="block font-medium">Prefilled message (optional)
        <textarea rows={2} placeholder="Hi, I’d like to know more about your services." className={input}
          value={message} onChange={event => change(whatsappLink(phone, event.target.value))} />
      </label>
      <p className="text-[var(--text-secondary)]">This number is public. Visitors can edit the message or ask Aura to summarize their enquiry.</p>
    </div>
  )
}
