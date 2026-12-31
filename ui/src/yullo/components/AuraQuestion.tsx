import { useEffect, useRef, useState, type ReactNode } from 'react'
import { isAxiosError } from 'axios'
import { ArrowUp, Loader2 } from 'lucide-react'
import { yulloApiClient } from '../api/client'

import { OverviewMarkdown } from '../forms/subspaces/OverviewMarkdown'
import { safeUrl } from './generative-ui/shared/safeUrl'

type Reference = { id?: string; label: string; snippet?: string; sourceUrl?: string }
type Props = {
  endpoint: string
  prompts: string[]
  promptIcon?: ReactNode
  label: string
  disabled?: boolean
  onBusy?: (busy: boolean) => void
  beforeAsk?: () => Promise<unknown>
}

export function AuraQuestion({ endpoint, prompts, promptIcon, label, disabled, beforeAsk, onBusy }: Props) {
  const [question, setQuestion] = useState('')
  const [reply, setReply] = useState<{ question: string; answer: string; has_cards: boolean; citations: Reference[] }>()
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(false)
  const pending = useRef<AbortController>()
  useEffect(() => () => pending.current?.abort(), [])

  async function ask(value: string) {
    const text = value.trim()
    if (!text || disabled || pending.current) return
    const controller = new AbortController()
    pending.current = controller
    onBusy?.(true)
    setLoading(true)
    setQuestion(text)
    setError('')
    setReply(undefined)
    try {
      await beforeAsk?.()
      const { data } = await yulloApiClient.post(endpoint, { question: text }, {
        signal: controller.signal, timeout: 50000,
      })
      if (typeof data.answer !== 'string' || (!data.answer && !data.has_cards)) throw new Error()
      const references: Reference[] = Array.isArray(data.citations) ? data.citations : []
      const passages = references.filter(ref => ref.id && !ref.id.startsWith('fact_'))
      setReply({ question: text, answer: data.answer, has_cards: data.has_cards,
        citations: passages.length ? passages : references })
      setQuestion('')
    } catch (err) {
      if (!controller.signal.aborted) setError(isAxiosError(err) && err.response?.status === 429
        ? 'This preview has reached its limit. Try again later.'
        : 'We couldn’t get an answer. Try again in a moment.')
    } finally {
      pending.current = undefined
      onBusy?.(false)
      setLoading(false)
    }
  }

  return <form onSubmit={event => { event.preventDefault(); void ask(question) }} className="space-y-4">
    <div className="aura-prompts flex flex-wrap gap-2">
      {prompts.map(prompt => <button key={prompt} type="button" disabled={loading || disabled}
        onClick={() => void ask(prompt)}
        className="min-h-11 rounded-xl border border-[var(--border)] px-3 py-2 text-left text-sm font-medium hover:border-current disabled:opacity-50">
        {prompt}{promptIcon}
      </button>)}
    </div>
    <div aria-live="polite" className="text-sm leading-relaxed">
      {reply && <div className="space-y-3 [overflow-wrap:anywhere]">
        <p className="font-semibold">{reply.question}</p>
        <OverviewMarkdown text={reply.answer} />
        {reply.citations.some(ref => ref.id?.startsWith('provision_')) && <section aria-label="Matching provisions" className="space-y-2">
          <h3 className="font-semibold">Matching provisions</h3>
          {reply.citations.filter(ref => ref.id?.startsWith('provision_')).map(ref =>
            <blockquote key={ref.id} className="border-l-2 pl-3">
              {ref.snippet} <cite className="block text-xs">{ref.label}</cite>
            </blockquote>)}
        </section>}
        {reply.citations.some(ref => !ref.id?.startsWith('provision_')) && <details><summary>Retrieved references ({reply.citations.filter(ref => !ref.id?.startsWith('provision_')).length})</summary>
          {reply.citations.filter(ref => !ref.id?.startsWith('provision_')).map((ref, i) => {
            const href = safeUrl(ref.sourceUrl)
            return <div key={i}>{href ? <a className="underline" href={href} target="_blank" rel="noreferrer">{ref.label}</a> : ref.label}
              {ref.snippet && <blockquote>{ref.snippet}</blockquote>}</div>
          })}
        </details>}
        {reply.has_cards && <p>Visitors can also see related cards on the published page.</p>}
      </div>}
      {loading && <p>Aura is answering…</p>}
      {error && <p role="alert">{error}</p>}
    </div>
    <div className="aura-composer flex items-center gap-2 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-1.5 focus-within:border-[var(--accent)] focus-within:ring-1 focus-within:ring-current">
      <input aria-label={label} placeholder={label} maxLength={500} required value={question}
        onChange={event => setQuestion(event.target.value)} disabled={loading || disabled}
        className="min-w-0 flex-1 bg-transparent px-2 text-base outline-none focus-visible:!outline-none placeholder:text-[var(--text-muted)]" />
      <button type="submit" aria-label="Ask Aura" disabled={disabled || loading || !question.trim()}
        className="grid h-11 w-11 shrink-0 place-items-center rounded-xl border border-current bg-[var(--accent)] text-[var(--accent-on-solid)] disabled:opacity-60">
        {loading ? <Loader2 className="h-5 w-5 motion-safe:animate-spin" /> : <ArrowUp className="h-5 w-5" />}
      </button>
    </div>
    <p className="text-xs text-[var(--text-secondary)]">AI preview · Each question starts fresh. Leave out sensitive details.</p>
  </form>
}
