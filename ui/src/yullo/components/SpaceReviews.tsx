import './space-reviews.css'
import { createPortal } from 'react-dom'
import * as Switch from '@radix-ui/react-switch'
import { useId, useLayoutEffect, useRef, useState } from 'react'
import { useQuery, useQueryClient } from '@tanstack/react-query'
import { isAxiosError } from 'axios'
import { ArrowUpRight, Flag, Star, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import { yulloApiClient } from '../api/client'
import { useYulloAppStore } from '../store/useYulloAppStore'

type Review = {
  id: string
  rating: number
  comment: string
  reply: string
  revision: number
  created: string
  hidden?: boolean
  mine: boolean
  firstName?: string | null
  reported?: boolean
  reports?: Record<string, number>
}
type Feed = {
  availableFirstName?: string | null
  owner: boolean
  enabled: boolean
  settingsRevision: number | null
  mine: Review | null
  count: number
  average: number | null
  items: Review[]
  more: boolean
}
type Props = { spaceId: string; view: 'public' | 'owner' | 'preview'; signInHref?: string; reviewSlot?: HTMLSpanElement | null }
const action =
  'inline-flex min-h-10 sm:min-h-8 items-center justify-center gap-1.5 rounded-full px-3 text-xs font-medium hover:underline disabled:opacity-50 focus-visible:outline-current'
const primary = action + ' border border-current bg-[var(--review-ink)] text-[var(--review-bg)]'
const field =
  'w-full rounded-lg border border-[var(--review-line)] bg-[var(--review-bg)] px-3 py-2 text-base sm:text-sm focus-visible:outline-current'
const panel = 'rounded-xl border border-[var(--review-line)] bg-[var(--review-bg)] p-3'
const control = action + ' border border-[var(--review-line)] hover:bg-[var(--surface-soft)]'
const date = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium' })

function Stars({ rating }: { rating: number }) {
  return <span className="inline-flex shrink-0 gap-0.5" aria-label={rating + ' out of 5'} role="img">
    {[1, 2, 3, 4, 5].map(n => (
      <Star size={13} key={n} aria-hidden className={n <= rating ? 'review-star' : 'opacity-50'}
        fill={n <= rating ? 'currentColor' : 'none'} />
    ))}
  </span>
}

export function SpaceReviews({ spaceId, view, signInHref, reviewSlot }: Props) {
  const account = useYulloAppStore((state) => state.user?.id)
  const client = useQueryClient()
  const [saving, setSaving] = useState(false)
  const [settingsError, setSettingsError] = useState('')
  const manage = view === 'owner'
  const visitor = view === 'public'
  const [offset, page] = useState(0)
  const allReviews = useRef<HTMLDialogElement>(null)
  const list = useRef<HTMLDivElement>(null)
  const [selected, selectReview] = useState<string | null>(null)
  const [edit, setEdit] = useState<Pick<Review, 'rating' | 'comment' | 'revision' | 'id'> & { shareFirstName: boolean }>()
  const [reply, setReply] = useState<{ id: string; revision: number; text: string }>()
  const [flag, setFlag] = useState<string>()
  const [remove, confirmRemove] = useState(false)
  const [busy, setBusy] = useState(false)
  const [notice, say] = useState('')
  const url = '/spaces/' + spaceId + '/reviews'
  const headers = { 'X-Yullo-Chat-Account': account || 'guest' }
  const pageOptions = (offset: number) => ({
    queryKey: ['yullo', 'reviews', spaceId, account || 'guest', view, offset],
    queryFn: async ({ signal }: { signal: AbortSignal }) =>
      (await yulloApiClient.get<Feed>(url, { signal, headers, params: { view, offset } })).data,
    retry: false,
    gcTime: 0,
  })
  const feed = useQuery(pageOptions(manage ? offset : 0))
  const extra = useQuery({ ...pageOptions(offset), enabled: !manage && offset > 0 })
  const data = feed.data
  const current = !manage && offset ? extra : feed
  function openAll(id?: string) {
    say('')
    selectReview(id ?? '')
    allReviews.current?.showModal()
    const container = list.current
    if (!container) return
    container.scrollTop = 0
    if (id) {
      const target = container.querySelector<HTMLElement>('[data-review="' + CSS.escape(id) + '"]')
      target?.focus({ preventScroll: true })
      target?.scrollIntoView({ block: 'nearest' })
    }
  }

  async function toggleReviews() {
    if (!manage || !data?.settingsRevision || busy || saving) return
    setSaving(true)
    setSettingsError('')
    try {
      await yulloApiClient.patch(url, { enabled: !data.enabled, revision: data.settingsRevision }, { headers })
      await Promise.all(['reviews', 'appearance', 'appearance-live-preview'].map(key =>
        client.invalidateQueries({ queryKey: ['yullo', key, spaceId] }),
      ))
    } catch (error) {
      await feed.refetch()
      setSettingsError(isAxiosError(error) && error.response?.status === 409
        ? 'The Space changed. Check the current setting and try again.'
        : 'Could not update reviews. Please try again.')
    } finally {
      setSaving(false)
    }
  }

  function clearEditors() {
    setEdit(undefined)
    setReply(undefined)
    setFlag(undefined)
    confirmRemove(false)
  }
  async function send(method: string, path: string, body: object, message: string) {
    if (busy) return
    setBusy(true)
    say('')
    try {
      await yulloApiClient.request({ method, url: url + path, headers, data: body })
      clearEditors()
      say(message)
      if (!manage && offset) await current.refetch()
      else if (offset) page(0)
      else await feed.refetch()
    } catch (e) {
      const status = isAxiosError(e) && e.response?.status
      if (status === 409) {
        clearEditors()
        await current.refetch()
      }
      say(
        status === 409
          ? 'The review changed. Check the latest version and try again.'
          : status === 429
            ? 'Too many attempts. Try again later.'
            : 'Could not save. Check your connection and try again.',
      )
    } finally {
      setBusy(false)
    }
  }
  const style = manage
    ? '[--review-bg:var(--surface)] [--review-ink:var(--text-primary)] [--review-line:var(--border)]'
    : '[--review-bg:var(--presentation-surface)] [--review-ink:var(--presentation-text)] [--review-line:var(--presentation-border)] px-4'
  const mine = data?.mine
  const starGradient = useId()
  const fillLevel = (mine?.rating ?? 0) / 5
  const editor = useRef<HTMLDialogElement>(null)
  const editing = Boolean(edit && data && !feed.isError)
  useLayoutEffect(() => {
    const dialog = editor.current
    if (!editing || !dialog) return
    dialog.showModal()
    const rating = dialog.querySelector<HTMLInputElement>('input:checked')
      ?? dialog.querySelector<HTMLInputElement>('input[type="radio"]')
    rating?.focus({ preventScroll: true })
    return () => dialog.close()
  }, [editing])
  const showSummary = manage || Boolean(data?.count)
  if (!manage && !feed.isError && (!data || (!showSummary && !visitor))) return null
  // Keep a single entry point and editor, even when the portfolio is reordered.
  const triggerClass = reviewSlot
    ? 'inline-flex min-h-8 items-center gap-1.5 rounded-full border border-[var(--presentation-border)] bg-[var(--presentation-surface)] px-3 text-xs font-medium text-[var(--presentation-text)] hover:border-current focus-visible:outline-current'
    : showSummary && account ? primary : action + ' border border-[var(--review-line)]'
  const reviewAction = visitor && data && (
    <button type="button" aria-haspopup="dialog" disabled={busy} className={triggerClass}
      title={mine ? `Your rating: ${mine.rating} out of 5` : undefined} onClick={() => {
      clearEditors()
      say('')
      setEdit(mine
        ? { id: mine.id, rating: mine.rating, comment: mine.comment, revision: mine.revision, shareFirstName: !!mine.firstName && mine.firstName === data.availableFirstName }
        : { id: '', rating: 0, comment: '', revision: 0, shareFirstName: false })
    }}>
      <Star size={14} aria-hidden fill={mine ? `url(#${starGradient})` : 'none'}>
        {mine && (
          <defs>
            <linearGradient id={starGradient} x1="0" y1="1" x2="0" y2="0">
              <stop offset={fillLevel} stopColor="#ffb21c" />
              <stop offset={fillLevel} stopColor="#ffb21c" stopOpacity="0" />
            </linearGradient>
          </defs>
        )}
      </Star>
      {reviewSlot ? 'Rate me' : mine ? 'Edit my review' : account ? 'Write a review' : 'Sign in to review'}
    </button>
  )
  const shortcut = reviewSlot && reviewAction ? createPortal(reviewAction, reviewSlot) : null
  const compact = shortcut && !showSummary && !mine?.hidden && (!notice || edit) && !feed.isError
  const entries = current.isError ? (
    <p role="alert">Reviews unavailable. <button type="button" className={action} onClick={() => void current.refetch()}>Retry</button></p>
  ) : !current.data || !data ? <p role="status">Loading reviews…</p> : (
    <>
      {current.data.items.map((item) => {
        const patch = (fields: object) =>
          send('patch', '/' + item.id, { revision: item.revision, ...fields }, 'Review updated.')
        return (
          <article key={item.id} data-review={item.id} tabIndex={manage ? undefined : -1}
            data-selected={selected === item.id || undefined} className={manage ? 'space-y-2 break-words border-t border-[var(--border)] pt-3' : panel + ' space-y-2 break-words'}>
            <div className="flex flex-wrap items-center gap-2 text-sm">
              <strong>{item.firstName || 'Reviewer'}</strong>
              <Stars rating={item.rating} />
              <time className="ml-auto text-xs opacity-80" dateTime={item.created}>
                {date.format(new Date(item.created))}
              </time>
            </div>
            {item.comment && <p className="whitespace-pre-wrap">{item.comment}</p>}
            {item.reply && (
              <div className="border-l-2 border-current pl-3">
                <strong className="text-sm">Response</strong>
                <p className="whitespace-pre-wrap">{item.reply}</p>
              </div>
            )}
            {manage && (
              <>
                {item.hidden && <strong className="inline-block rounded-full bg-[var(--surface-soft)] px-2 py-0.5 text-xs font-medium">Hidden</strong>}
                {item.reports && Object.keys(item.reports).length > 0 && (
                  <p className="text-sm font-semibold">
                    Reported · {Object.entries(item.reports).map(([reason, count]) => reason + ' (' + count + ')').join(', ')}
                  </p>
                )}
                <div className="flex flex-wrap gap-1.5">
                  <button
                    className={control}
                    onClick={() => setReply({ id: item.id, text: item.reply, revision: item.revision })}
                  >
                    {item.reply ? 'Edit reply' : 'Reply'}
                  </button>
                  <button className={control} onClick={() => void patch({ hidden: !item.hidden })}>
                    {item.hidden ? 'Restore' : 'Hide'}
                  </button>
                  {item.reports && Object.keys(item.reports).length > 0 && (
                    <button className={control} onClick={() => void patch({ resolve: true })}>
                      Resolve reports
                    </button>
                  )}
                </div>
                {reply?.id === item.id && (
                  <form
                    className="space-y-2"
                    onSubmit={(e) => {
                      e.preventDefault()
                      void patch({ reply: reply.text, revision: reply.revision })
                    }}
                  >
                    <textarea
                      className={field}
                      aria-label="Public owner reply"
                      maxLength={1500}
                      rows={2}
                      value={reply.text}
                      onChange={(e) => setReply({ ...reply, text: e.target.value })}
                    />
                    <button className={primary} disabled={!reply.text.trim() && !item.reply}>
                      {reply.text.trim() || !item.reply ? 'Save public reply' : 'Remove reply'}
                    </button>
                    <button className={action} type="button" onClick={clearEditors}>
                      Cancel
                    </button>
                  </form>
                )}
              </>
            )}
            {visitor &&
              account &&
              !item.mine &&
              !data.owner &&
              (item.reported ? (
                <p className="text-sm">Reported</p>
              ) : flag === item.id ? (
                <form
                  className="flex flex-wrap gap-2"
                  onSubmit={(e) => {
                    e.preventDefault()
                    void send(
                      'post',
                      '/' + item.id + '/reports',
                      { revision: item.revision, reason: new FormData(e.currentTarget).get('reason') },
                      'Reported to the Space owner.',
                    )
                  }}
                >
                  <select className={field} aria-label="Report reason" name="reason">
                    {['Spam', 'Abuse', 'Personal information', 'Other'].map((r) => (
                      <option key={r}>{r}</option>
                    ))}
                  </select>
                  <button className={primary}>Send report</button>
                  <button type="button" className={action} onClick={clearEditors}>
                    Cancel
                  </button>
                </form>
              ) : (
                <button
                  className={action}
                  onClick={() => {
                    clearEditors()
                    setFlag(item.id)
                  }}
                >
                  <Flag size={13} />
                  Report
                </button>
              ))}
          </article>
        )
      })}
      {(offset > 0 || current.data.more) && (
        <div className="flex gap-2">
          <button
            className={action}
            disabled={!offset}
            onClick={() => {
              clearEditors()
              selectReview('')
              if (list.current) list.current.scrollTop = 0
              page(offset - 10)
            }}
          >
            Previous
          </button>
          <button
            className={action}
            disabled={!current.data.more}
            onClick={() => {
              clearEditors()
              selectReview('')
              if (list.current) list.current.scrollTop = 0
              page(offset + 10)
            }}
          >
            Next
          </button>
        </div>
      )}
    </>
  )
  return (
    <section
      aria-label="Visitor reviews"
      style={{ maxWidth: 'var(--presentation-content-width, 100%)' }}
      className={(compact ? 'contents ' : 'mx-auto my-3 w-full text-start text-sm text-[var(--review-ink)] ') + style}
    >
      {feed.isError ? (
        <p role="alert">
          Reviews unavailable.{' '}
          <button className={action} onClick={() => void feed.refetch()}>
            Retry
          </button>
        </p>
      ) : !data ? (
        <p role="status">Loading reviews…</p>
      ) : (
        <fieldset className={manage ? 'min-w-0 space-y-3 rounded-2xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3 shadow-sm' : compact ? 'contents' : 'min-w-0 space-y-2'} disabled={busy || saving}>
          {shortcut}
          {(showSummary || !reviewSlot) && (
            <div className={'flex flex-wrap items-center gap-2 ' + (showSummary ? 'justify-between' : 'justify-center')}>
              {showSummary && (
                <div>
                  <h2 className="text-sm font-semibold tracking-tight">Visitor reviews</h2>
                  <p className={manage ? 'text-xs text-[var(--text-secondary)]' : 'text-xs'}>
                    {data.count > 0 ? (
                      <span className="flex items-center gap-1">
                        <Star aria-hidden size={12} fill="currentColor" />
                        <strong>{data.average?.toFixed(1)}</strong> · {data.count} public{' '}
                        {data.count === 1 ? 'review' : 'reviews'}
                      </span>
                    ) : 'No public reviews yet'}
                  </p>
                </div>
              )}
              {!manage && showSummary && (
                <button type="button" aria-haspopup="dialog" className={action + ' ms-auto'} onClick={() => openAll()}>
                  View all <ArrowUpRight size={13} aria-hidden />
                </button>
              )}
              {!reviewSlot && reviewAction}
              {manage && (
                <div className="flex w-full items-center justify-between gap-3 min-[500px]:w-auto">
                  <label className="inline-flex min-h-9 cursor-pointer items-center gap-2 text-xs font-medium">
                    {saving ? 'Saving…' : 'Accept reviews'}
                    <Switch.Root
                      data-slot="switch"
                      aria-label="Accept reviews"
                      checked={data.enabled}
                      disabled={saving || busy}
                      aria-busy={saving}
                      aria-describedby="review-visibility"
                      onCheckedChange={toggleReviews}
                      className="inline-flex h-[18px] w-8 shrink-0 items-center rounded-full border border-transparent bg-[var(--text-secondary)] shadow-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)] disabled:opacity-60 data-[state=checked]:bg-[var(--accent)] motion-safe:transition-colors"
                    >
                      <Switch.Thumb data-slot="switch-thumb"
                        className="pointer-events-none block size-4 rounded-full bg-[var(--canvas)] shadow-sm data-[state=checked]:translate-x-3.5 data-[state=checked]:bg-[var(--accent-fg)] motion-safe:transition-transform" />
                    </Switch.Root>
                  </label>
                  <span id="review-visibility" className="sr-only">
                    Turning this off hides reviews and stops submissions. Saved reviews are kept.
                  </span>
                  <Link className={control + ' !min-h-8'} to={'/yullo/spaces/' + spaceId + '/appearance'}>
                    Appearance <ArrowUpRight size={13} aria-hidden />
                  </Link>
                </div>
              )}
            </div>
          )}
          {manage && settingsError && <p role="alert" className="text-xs">{settingsError}</p>}
          {mine?.hidden && <p className="text-sm">Your review is hidden from visitors.</p>}
          {edit && (
            <dialog
              ref={editor}
              aria-label={edit.id ? 'Edit my review' : 'Write a review'}
              className="yullo-review-dialog m-auto max-h-[90dvh] w-[min(92vw,20rem)] overflow-y-auto overscroll-contain rounded-2xl border border-[var(--review-line)] bg-[var(--review-bg)] px-4 py-3 text-start text-sm text-[var(--review-ink)] shadow-2xl backdrop:bg-black/45 backdrop:backdrop-blur-sm"
              onCancel={event => {
                event.preventDefault()
                if (!busy) clearEditors()
              }}
              onClick={event => {
                if (busy || event.target !== event.currentTarget) return
                const rect = event.currentTarget.getBoundingClientRect()
                if (event.clientX < rect.left || event.clientX > rect.right ||
                    event.clientY < rect.top || event.clientY > rect.bottom) clearEditors()
              }}
            >
              <div className="flex items-center gap-2">
                <h2 className="text-sm font-semibold tracking-tight">{edit.id ? 'Edit review' : 'Write a review'}</h2>
                <button type="button" aria-label="Close review" className="-me-1.5 ms-auto grid size-8 place-items-center rounded-full text-[var(--presentation-muted)] hover:bg-[color-mix(in_srgb,currentColor_8%,transparent)] focus-visible:outline-current" onClick={clearEditors}>
                  <X size={15} aria-hidden />
                </button>
              </div>
              <form className="space-y-2.5" onSubmit={event => {
                event.preventDefault()
                if (!account) return
                void send('put', '/mine', edit, 'Review saved.')
              }}>
                {!account ? (
                  <>
                    <p>Sign in to rate this Space and leave a comment.</p>
                    <a href={signInHref} className={primary}>Sign in to review</a>
                  </>
                ) : (
                  <>
                    <fieldset className="flex items-center justify-between gap-1">
                      <legend className="sr-only">Your rating</legend>
                      <div className="-ms-2 flex">
                        {[1, 2, 3, 4, 5].map((n) => (
                          <label key={n} className="relative grid h-10 w-9 cursor-pointer place-items-center">
                            <input
                              className="peer sr-only"
                              type="radio"
                              required
                              name="rating"
                              value={n}
                              aria-label={n + ' out of 5'}
                              checked={edit.rating === n}
                              onChange={() => setEdit({ ...edit, rating: n })}
                            />
                            <Star
                              aria-hidden
                              className={`rounded-sm motion-safe:transition-transform motion-safe:hover:scale-110 peer-focus-visible:outline peer-focus-visible:outline-offset-2 ${n <= edit.rating ? 'review-star' : 'text-[var(--presentation-muted)] opacity-60'}`}
                              fill={n <= edit.rating ? 'currentColor' : 'none'}
                              size={21}
                            />
                          </label>
                        ))}
                      </div>
                      <span aria-hidden className={edit.rating ? 'review-score text-xs font-semibold' : 'text-xs text-[var(--presentation-muted)]'}>
                        {['Tap to rate', 'Poor', 'Fair', 'Good', 'Very good', 'Excellent'][edit.rating]}
                      </span>
                    </fieldset>
                    <textarea
                      className="block w-full resize-none rounded-xl border border-[var(--review-line)] bg-[color-mix(in_srgb,var(--review-ink)_5%,transparent)] px-3 py-2 text-base leading-5 placeholder:text-[var(--presentation-muted)] focus:border-[var(--presentation-accent-ink)] focus:outline-none sm:text-sm [@media(pointer:fine)]:text-sm"
                      aria-label="Review comment"
                      rows={2}
                      maxLength={1500}
                      placeholder="Add a comment (optional)"
                      value={edit.comment}
                      onChange={(e) => setEdit({ ...edit, comment: e.target.value })}
                    />
                    {data.availableFirstName ? (
                      <label className="flex items-center gap-2 text-xs">
                        <input type="checkbox" className="accent-[var(--presentation-accent)]" checked={edit.shareFirstName}
                          onChange={event => setEdit({ ...edit, shareFirstName: event.target.checked })} />
                        <span className="break-all">Show my first name ({data.availableFirstName}) publicly</span>
                      </label>
                    ) : <p className="text-xs text-[var(--presentation-muted)]">Posted as Reviewer. Leave out personal details.</p>}
                    <div className="flex flex-wrap items-center justify-end gap-1">
                      {edit.id && (
                        <button
                          type="button"
                          className={action + ' me-auto !min-h-8 !px-1'}
                          onClick={() =>
                            remove
                              ? void send('delete', '/' + edit.id + '?revision=' + edit.revision, {}, 'Review deleted.')
                              : confirmRemove(true)
                          }
                        >
                          {remove ? 'Confirm deletion' : 'Delete review'}
                        </button>
                      )}
                      <button type="button" className={action + ' !min-h-8'} onClick={clearEditors}>
                        Cancel
                      </button>
                      <button type="submit" className={primary + ' !min-h-8'} disabled={busy || !edit.rating}>
                        {edit.id ? 'Save changes' : 'Post review'}
                      </button>
                    </div>
                  </>
                )}
                {notice && <p role="alert" className="text-xs">{notice}</p>}
              </form>
            </dialog>
          )}
          {notice && !edit && (manage || selected === null) && (
            <p role="status" className="text-sm">
              {notice}
            </p>
          )}
          {manage ? entries : showSummary && <>
            <div className="review-strip" role="group" aria-label="Review highlights">
              {data.items.map(item => (
                <button type="button" className="review-snippet" key={item.id} aria-haspopup="dialog"
                  onClick={() => openAll(item.id)}>
                  <span className="flex items-center justify-between gap-2">
                    <strong className="truncate">{item.firstName || 'Reviewer'}</strong>
                    <Stars rating={item.rating} />
                  </span>
                  {item.comment && <span className="line-clamp-2 break-words">{item.comment}</span>}
                  <span className="mt-auto flex items-center justify-between gap-2 text-xs opacity-75">
                    <time dateTime={item.created}>{date.format(new Date(item.created))}</time>
                    {item.reply && <span>1 reply</span>}
                  </span>
                </button>
              ))}
            </div>
            <dialog ref={allReviews} aria-label="All reviews"
              className="yullo-review-dialog m-auto w-[min(92vw,30rem)] overflow-hidden rounded-2xl border p-4 text-start text-sm text-[var(--review-ink)] backdrop:bg-black/45 backdrop:backdrop-blur-sm"
              onClose={() => { page(0); selectReview(null); setFlag(undefined); say('') }}>
              <div className="mb-3 flex items-center justify-between gap-2">
                <h2 className="font-semibold">All reviews ({data.count})</h2>
                <button type="button" aria-label="Close all reviews" className="grid size-8 place-items-center rounded-full hover:bg-black/10"
                  onClick={() => allReviews.current?.close()}><X size={16} aria-hidden /></button>
              </div>
              {notice && <p role="status" className="mb-2 text-xs">{notice}</p>}
              <div ref={list} className="review-list max-h-[65dvh] space-y-2 overflow-y-auto overscroll-contain">
                {entries}
              </div>
            </dialog>
          </>}
        </fieldset>
      )}
    </section>
  )
}
