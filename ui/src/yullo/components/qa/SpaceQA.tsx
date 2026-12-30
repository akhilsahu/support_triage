import { createContext, useContext, useId, useRef, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { createPortal } from 'react-dom'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { ChevronDown, MessageCircleQuestion, MessagesSquare, Plus, Minus, Send, Search, ThumbsDown, ThumbsUp, X } from 'lucide-react'
import * as Switch from '@radix-ui/react-switch'
import { useYulloAppStore } from '../../store/useYulloAppStore'
import { spaceBoard, type Kind, type Post, type QAProvider, type Settings } from './provider'
import './qa.css'

// Register an alternate adapter once above the Space routes or override a single panel.
export const QAProviderFactory = createContext<typeof spaceBoard>(spaceBoard)

type Props = {
  spaceId: string
  view: 'owner' | 'settings' | 'public' | 'preview'
  slot?: HTMLElement | null
  signInHref?: string
  provider?: QAProvider
}
type Draft = { id: string; kind: Kind; parent?: string; original?: Post; body: string }
const labels = { question: 'Ask a question', answer: 'Answer', reply: 'Reply' }

export function SpaceQA(props: Props) {
  const account = useYulloAppStore(s => s.user?.id)
  const factory = useContext(QAProviderFactory)
  const board = props.provider ?? factory(props.spaceId, account, props.view)
  return <Board key={[board.key,props.spaceId,account,props.view].join(':')} {...props} board={board} account={account} />
}

function Board({ spaceId, view, slot, signInHref, board, account }: Props & { board: QAProvider; account?: string }) {
  const manage = view === 'owner' || view === 'settings'
  const client = useQueryClient()
  const dialog = useRef<HTMLDialogElement>(null)
  const reducedMotion = useReducedMotion()
  const threadPrefix = useId()
  const [expanded, setExpanded] = useState<Record<string, boolean>>({})
  const [detailsOpen, showDetails] = useState(false)
  const [question, setQuestion] = useState({ title: '', details: '' })
  const questionId = useRef<string>()
  const body = [question.title.trim(), question.details.trim()].filter(Boolean).join('\n\n')
  const [draft, setDraft] = useState<Draft>()
  const [confirm, setConfirm] = useState<string>()
  const [offset, page] = useState(0)
  const [search, setSearch] = useState('')
  const [message, say] = useState('')
  const [busy, setBusy] = useState(false)
  const prefix = ['yullo','qa',board.key,spaceId]
  const feed = useQuery({
    queryKey: [...prefix, account ?? 'guest', view, offset, search],
    queryFn: ({signal}) => board.load(manage,offset,search,signal),
    retry: false, gcTime: 0,
  })
  const data = feed.data
  const reset = () => { setDraft(undefined); setConfirm(undefined); say('') }
  async function save(work: () => Promise<void>, success = '', clear = false) {
    if (busy) return
    setBusy(true)
    say('')
    try {
      await work()
      if (clear) reset()
      say(success)
      await client.invalidateQueries({ queryKey: prefix })
    } catch {
      say('Could not save. Check for changes and try again.')
      await feed.refetch()
    } finally { setBusy(false) }
  }
  function configure(changes: Partial<Settings>) {
    if (!data) return
    const { enabled, ranking, revision } = data
    void save(() => board.configure({ enabled, ranking, revision, ...changes }), 'Settings saved.', true)
  }
  function start(kind: Kind, parent?: string, original?: Post) {
    reset()
    setDraft({ kind, parent, original, id: crypto.randomUUID(), body: original?.body ?? '' })
  }
  function questionEditor() {
    if (view !== 'public' || !data?.enabled) return null
    if (!account) return <div className="qa-invite">
      <p>Sign in to ask, answer or vote.</p>
      <a className="qa-primary" href={signInHref}>Sign in</a>
    </div>
    return <form className="qa-new" onSubmit={event => {
      event.preventDefault()
      if (!question.title.trim() || body.length > 1500) return
      const id = questionId.current ??= crypto.randomUUID()
      void save(async () => {
        await board.create({id,kind:'question',body})
        setQuestion({ title: '', details: '' })
        showDetails(false)
        questionId.current = undefined
        page(0)
        setSearch('')
      }, data.owner ? 'Question published.' : 'Sent for owner approval.')
    }}>
      <input aria-label="Ask a question" required maxLength={300} placeholder="Ask a question…" value={question.title}
        onChange={e => setQuestion({...question,title:e.target.value})} />
      {detailsOpen && <textarea autoFocus aria-label="Question details" rows={2} maxLength={1500}
        placeholder="Add context or an example…" value={question.details}
        onChange={e => setQuestion({...question,details:e.target.value})} />}
      <div className="qa-row">
        <button className="qa-details" type="button" aria-expanded={detailsOpen} onClick={() => showDetails(!detailsOpen)}>
          {detailsOpen ? <Minus size={14} aria-hidden /> : <Plus size={14} aria-hidden />}
          {detailsOpen ? 'Hide details' : question.details.trim() ? 'Show details' : 'Add details'}
        </button>
        {body.length > 0 && <span className="qa-count" role={body.length > 1500 ? 'alert' : undefined}>{body.length} / 1500</span>}
        <button type="submit" className="qa-primary" disabled={!question.title.trim() || body.length > 1500}>
          <Send size={15} aria-hidden />{data.owner ? 'Post question' : 'Submit question'}
        </button>
      </div>
      {body.length > 0 && <small>{data.owner ? 'Your question will be public.' : 'Public after owner approval. Leave out personal details.'}</small>}
    </form>
  }
  function composer(entry: Draft) {
    return <form className="qa-compose" onSubmit={event => {
      event.preventDefault()
      const {original,id,kind,parent} = entry
      const body = entry.body.trim()
      if (!body) return
      void save(() => original ? board.change(original,'edit',body) : board.create({id,kind,parent,body}),
        data?.owner ? 'Saved.' : 'Sent for owner approval.', true)
    }}>
      <textarea autoFocus aria-label={labels[entry.kind]} rows={3} required maxLength={1500} value={entry.body}
        placeholder={entry.kind === 'question' ? 'What would you like to know?' : 'Write your response…'}
        onChange={event => setDraft({...entry,body:event.target.value})}/>
      <p>{data?.owner ? 'Visible publicly when published.' : 'Public after owner approval. Leave out personal details.'}</p>
      <div className="qa-row">
        <button type="button" onClick={reset}>Cancel</button>
        <button type="submit" className="qa-primary" disabled={!entry.body.trim()}>{entry.original ? 'Save changes' : data?.owner ? 'Publish' : 'Submit'}</button>
      </div>
    </form>
  }
  function renderPost(item: Post, ancestorsVisible = true): React.ReactNode {
    const visible = ancestorsVisible && item.status === 'public'
    const canInteract = view !== 'preview' && visible && data?.enabled && !!account
    const next = item.kind === 'question' ? 'answer' : 'reply'
    const isQuestion = !manage && item.kind === 'question'
    const [title, ...details] = isQuestion ? item.body.split('\n\n') : []
    const open = !isQuestion || (expanded[item.id] ?? Boolean(search))
    const threadId = threadPrefix + item.id
    const editing = draft?.original?.id === item.id
    const content = open && (
      <div className="qa-thread-content">
        <div className="qa-meta">
          {item.owner ? <strong>Space owner</strong> : item.mine ? 'You' : 'Visitor'}
          {manage && item.status !== 'public' && <span>{item.status === 'pending' ? 'Needs approval' : 'Hidden'}</span>}
          {manage && !ancestorsVisible && <span>Parent unpublished</span>}
        </div>
        {isQuestion ? <>
          {details.length > 0 && <p className="qa-body">{details.join('\n\n')}</p>}
        </> : <p className="qa-body">{item.body}</p>}
        <div className="qa-row">
          {([1,-1] as const).map(direction => {
            const Icon = direction === 1 ? ThumbsUp : ThumbsDown
            const count = direction === 1 ? item.up : item.down
            return <button type="button" key={direction} aria-label={direction === 1 ? 'Thumbs up, ' + count : 'Thumbs down, ' + count}
              aria-pressed={item.vote === direction} disabled={!canInteract || item.mine}
              onClick={() => void save(() => board.vote(item.id, item.vote === direction ? 0 : direction))}>
              <Icon size={13} aria-hidden />{count}
            </button>
          })}
          {canInteract && item.kind !== 'reply' && <button type="button" onClick={() => start(next,item.id)}>{labels[next]}</button>}
          {canInteract && item.mine && <button type="button" onClick={() => start(item.kind,undefined,item)}>Edit</button>}
          {manage && <>
            {item.status !== 'public' && <button type="button" disabled={!ancestorsVisible}
              onClick={() => void save(() => board.change(item,'publish'),'Published.',true)}>{item.status === 'pending' ? 'Approve' : 'Restore'}</button>}
            {item.status !== 'hidden' && <button type="button" onClick={() => void save(() => board.change(item,'hide'),'Hidden.',true)}>Hide</button>}
            <button type="button" onClick={() => setConfirm(item.id)}>Delete</button>
          </>}
        </div>
        {confirm === item.id && <div className="qa-row">
          Delete this post and all responses?
          <button type="button" onClick={() => setConfirm(undefined)}>Cancel</button>
          <button type="button" onClick={() => void save(() => board.change(item,'delete'),'Deleted.',true)}>Confirm deletion</button>
        </div>}
        {draft && (editing || draft.parent === item.id) && composer(draft)}
        {item.children.map(child => renderPost(child,visible))}
      </div>
    )
    return <article key={item.id} data-question-id={item.id} className={'qa-' + item.kind}>
      {isQuestion && <h4>
        <button type="button" className="qa-disclosure" aria-expanded={open} aria-controls={threadId}
          onClick={() => setExpanded(previous => ({ ...previous, [item.id]: !open }))}>
          <span className="qa-title">{title}</span>
          <span className="qa-answer-count"><MessagesSquare size={14} aria-hidden />
            {item.children.length} {item.children.length === 1 ? 'answer' : 'answers'}</span>
          <ChevronDown size={18} aria-hidden />
        </button>
      </h4>}
      {isQuestion ? <div id={threadId} aria-hidden={!open}>
        <AnimatePresence initial={false}>
          {open && <motion.div
            key="thread" className="qa-panel"
            initial={{ height: 0, opacity: 0 }}
            animate={{ height: 'auto', opacity: 1 }}
            exit={{ height: 0, opacity: 0 }}
            transition={{ duration: reducedMotion ? 0 : 0.22, ease: [0.22, 1, 0.36, 1] }}
            style={{ overflow: 'hidden' }}
          >{content}</motion.div>}
        </AnimatePresence>
      </div> : content}
    </article>
  }
  const settings = manage && data && <div className="qa-row qa-settings">
    <label>Public Q&amp;A
      <Switch.Root aria-label="Public Q&A" checked={data.enabled} onCheckedChange={enabled => configure({enabled})}>
        <Switch.Thumb />
      </Switch.Root>
    </label>
    <select aria-label="Answer order" value={data.ranking} onChange={e => configure({ranking:e.target.value as Settings['ranking']})}>
      <option value="likes">Most likes</option><option value="owner">Owner first</option>
    </select>
  </div>
  const content = <fieldset disabled={busy} className="min-w-0">
    {settings}
    {message && <p role="status">{message}</p>}
    {feed.isError ? <p role="alert">Q&amp;A unavailable. <button type="button" onClick={() => void feed.refetch()}>Retry</button></p>
    : !data ? <p>Loading…</p> : view === 'settings' ? <p>Changes save immediately. Manage submissions in Conversations.</p> : <>
      {manage && <p>{data.enabled ? 'Approve visitor posts to make them public. Owner answers win ties.' : 'Turn on Q&A to accept questions. Saved threads stay private.'}</p>}
      {questionEditor()}
      {(manage || search || offset > 0 || data.items.length > 0) && <div className="qa-row qa-tools">
        {!manage && <h3>Discussion</h3>}
        <form onSubmit={e => {
          e.preventDefault()
          const term = new FormData(e.currentTarget).get('search')
          reset(); setExpanded({}); page(0); setSearch(String(term || '').trim())
        }}>
          <input type="search" key={search} defaultValue={search} name="search" maxLength={100} placeholder="Search Q&A" aria-label="Search Q&A" />
          <button type="submit" aria-label="Search"><Search size={15}/></button>
        </form>
        {search && <button type="button" onClick={() => { reset(); setExpanded({}); page(0); setSearch('') }}>Clear</button>}
        {manage && data.enabled && (account ? <button className="qa-primary" type="button" onClick={() => start('question')}>Ask a question</button>
          : <a href={signInHref}>Sign in to participate</a>)}
      </div>}
      {draft?.kind === 'question' && !draft.original && composer(draft)}
      {!data.items.length && (manage || search || offset ? <p>{search ? 'No matching questions.' : 'No questions yet.'}</p>
        : <div className="qa-empty"><MessagesSquare size={25} aria-hidden />
            <span>No questions yet</span>
            {view === 'public' && account && <small>Start the discussion with the first question.</small>}
          </div>)}
      {data.items.map(item => renderPost(item))}
      {(offset>0 || data.more) && <div className="qa-row">
        <button type="button" disabled={!offset} onClick={() => {reset();page(offset-10)}}>Previous</button>
        <button type="button" disabled={!data.more} onClick={() => {reset();page(offset+10)}}>Next</button>
      </div>}
    </>}
  </fieldset>
  if (manage) return <section className="space-qa qa-admin" aria-label="Questions and answers">{content}</section>
  if (data && !data.enabled) return null
  if (!data && !search && !offset && !dialog.current?.open) return null
  const trigger = <button type="button" className="qa-open" aria-haspopup="dialog" onClick={() => {
    dialog.current?.showModal()
    dialog.current?.scrollTo(0, 0)
  }}>
    <MessageCircleQuestion size={14} aria-hidden /> Q&amp;A
  </button>
  const answered = data?.items.filter(q => q.children.length).slice(0,2) ?? []
  return <>
    {slot ? createPortal(trigger,slot) : <div className="flex justify-center my-3">{trigger}</div>}
    {answered.length > 0 && !search && !offset && <section className="space-qa qa-summary">
      <h3>Questions &amp; answers</h3>
      {answered.map(q => <button key={q.id} type="button" onClick={() => {
        setExpanded({[q.id]:true})
        dialog.current?.showModal()
        dialog.current?.querySelector('[data-question-id="' + CSS.escape(q.id) + '"]')?.querySelector<HTMLButtonElement>('.qa-disclosure')?.focus()
      }}>
        <strong>{q.body}</strong><span>{q.children[0].body}</span>
      </button>)}
    </section>}
    <dialog className="space-qa qa-dialog" ref={dialog} aria-label="Questions and answers" onClose={() => {reset();setExpanded({});page(0);setSearch('')}}>
      <div className="qa-row qa-header"><h2><MessageCircleQuestion size={25} aria-hidden />Questions &amp; answers</h2>
        <button type="button" aria-label="Close questions" onClick={() => dialog.current?.close()}><X size={16}/></button>
      </div>
      {content}
    </dialog>
  </>
}
