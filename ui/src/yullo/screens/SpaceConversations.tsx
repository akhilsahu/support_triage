import { useInfiniteQuery, useQuery } from '@tanstack/react-query';
import { ArrowLeft, MessageSquare } from 'lucide-react';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { yulloApiClient } from '../api/client';
import { YulloAppHeader } from '../components/YulloAppHeader';
import { useYulloAppStore } from '../store/useYulloAppStore';

import type { AuraMessage } from '../services/aura/types';
import type { ConversationHistoryItem } from '../services/aura/conversationCache';

type ConversationActivity = { spaceName: string; total: number; uniqueVisitors: number; guestSessions: number; totalExchanges: number; items: (string | { lastActive: string; loggedIn: boolean | null })[] };
const activityTime = new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export default function SpaceConversations() {
  const { spaceId } = useParams();
  const ownerId = useYulloAppStore(state => state.user?.id);
  const [params, setParams] = useSearchParams();
  const ownChats = params.get('view') === 'mine';
  const selected = ownChats ? params.get('session') : null;
  const history = useInfiniteQuery({
    queryKey: ['yullo', 'admin-own-chat-history', ownerId, spaceId],
    enabled: ownChats && Boolean(ownerId && spaceId),
    initialPageParam: null as string | null,
    queryFn: async ({ signal, pageParam }) => {
      const { data } = await yulloApiClient.get<{ items: ConversationHistoryItem[]; before: string | null }>(
        `/public/spaces/${spaceId}/aura/sessions`, {
          signal, params: { before: pageParam || undefined }, headers: { 'X-Yullo-Chat-Account': ownerId },
        });
      if (useYulloAppStore.getState().user?.id !== ownerId) throw new Error('Account changed');
      return data;
    },
    getNextPageParam: page => page.before || undefined,
    retry: false,
  });
  const transcript = useInfiniteQuery({
    queryKey: ['yullo', 'admin-own-chat', ownerId, spaceId, selected],
    enabled: Boolean(ownerId && spaceId && selected),
    initialPageParam: null as string | null,
    queryFn: async ({ signal, pageParam }) => {
      const { data } = await yulloApiClient.get<{ messages: AuraMessage[]; before: string | null }>(
        `/public/spaces/${spaceId}/aura/sessions/${encodeURIComponent(selected!)}`, {
          signal, params: { before: pageParam || undefined }, headers: { 'X-Yullo-Chat-Account': ownerId },
        });
      if (useYulloAppStore.getState().user?.id !== ownerId) throw new Error('Account changed');
      return data;
    },
    getNextPageParam: page => page.before || undefined,
    retry: false,
  });
  const sessions = history.data?.pages.flatMap(page => page.items) || [];
  const messages = transcript.data?.pages.slice().reverse().flatMap(page => page.messages) || [];

  const { data, isPending, isError, refetch } = useQuery({
    queryKey: ['yullo', 'space-conversations', ownerId, spaceId],
    enabled: Boolean(ownerId && spaceId),
    queryFn: async ({ signal }) => {
      const response = await yulloApiClient.get<ConversationActivity>(`/home/spaces/${spaceId}/conversations`, {
        signal, headers: { 'X-Yullo-Chat-Account': ownerId },
      });
      if (useYulloAppStore.getState().user?.id !== ownerId) throw new Error('Account changed');
      return response.data;
    },
    retry: false,
  });

  return <div className="yullo-app min-h-screen bg-[var(--canvas)] text-[var(--text-primary)]">
    <YulloAppHeader spaceId={spaceId} />
    <main className="mx-auto max-w-4xl px-6 py-8">
      <Link to={`/yullo/spaces/${spaceId}`} className="inline-flex min-h-11 items-center gap-2 text-sm text-[var(--text-secondary)] hover:underline">
        <ArrowLeft size={16} aria-hidden="true" /> Back to Space
      </Link>
      <h1 className="mt-2 text-3xl font-semibold">Visitor conversations</h1>
      <p className="mt-2 text-sm text-[var(--text-secondary)]">Conversation activity in this Space over the last 7 days.</p>
      {data && data.uniqueVisitors != null && <dl aria-label="Visitor summary for the last 7 days" className="mt-5 grid grid-cols-1 gap-2 sm:grid-cols-3">
        {[
          { label: 'Total conversations', value: data.total, detail: 'Visitor sessions active in this period' },
          { label: 'Unique visitors', value: data.uniqueVisitors, detail: data.guestSessions
            ? `Signed-in visitors only · ${data.guestSessions} guest sessions` : 'Signed-in visitors only' },
          { label: 'Total exchanges', value: data.totalExchanges, detail: 'Replies Aura completed for visitors' },
        ].map(metric => <div key={metric.label} className="rounded-xl border border-[var(--border)] bg-[var(--surface)] px-4 py-3">
          <dt className="text-sm font-medium">{metric.label}</dt>
          <dd className="mt-1 text-2xl font-semibold tabular-nums">{metric.value.toLocaleString()}</dd>
          <dd className="mt-1 text-xs text-[var(--text-secondary)]">{metric.detail}</dd>
        </div>)}
      </dl>}
      <nav aria-label="Conversation views" className="mt-5 flex flex-wrap gap-2">
        <button type="button" aria-pressed={!ownChats} onClick={() => setParams({})}
          className="rounded-lg border border-[var(--border)] px-4 py-2 text-sm aria-pressed:bg-[var(--surface-soft)]">Visitor activity</button>
        <button type="button" aria-pressed={ownChats} onClick={() => setParams({ view: 'mine' })}
          className="rounded-lg border border-[var(--border)] px-4 py-2 text-sm aria-pressed:bg-[var(--surface-soft)]">My chats</button>
      </nav>
      {ownChats ? <div className="mt-5 grid gap-4 md:h-[clamp(24rem,calc(100dvh-28rem),46rem)] md:grid-cols-[minmax(13rem,0.8fr)_minmax(0,2fr)]">
        <section aria-label="My chat sessions" tabIndex={0} className="min-h-0 max-h-44 overflow-y-auto overscroll-y-contain md:max-h-none rounded-xl border border-[var(--border)] bg-[var(--surface)] p-3">
          {history.isPending && <p role="status" className="p-2">Loading your chats…</p>}
          {history.isError && <p role="alert" className="p-2 text-sm">Your chats couldn’t be loaded. The Space must be live to open its chats.</p>}
          {history.isSuccess && !sessions.length && <p className="p-2 text-sm">You have no chats in this Space yet.</p>}
          {sessions.map(session => <button key={session.id} type="button" aria-pressed={selected === session.id}
            onClick={() => setParams({ view: 'mine', session: session.id })}
            className="flex w-full items-start gap-2 rounded-lg px-3 py-2.5 text-left hover:bg-[var(--surface-soft)] aria-pressed:bg-[var(--surface-soft)]">
            <MessageSquare size={16} className="mt-1 shrink-0" aria-hidden="true" />
            <span className="min-w-0"><span className="line-clamp-2 break-words text-sm font-medium" title={session.title}>{session.title || 'Chat'}</span>
              {session.updatedAt && <time className="text-xs text-[var(--text-secondary)]">{activityTime.format(new Date(session.updatedAt))}</time>}
            </span>
          </button>)}
          {history.hasNextPage && <button type="button" disabled={history.isFetchingNextPage} onClick={() => void history.fetchNextPage()} className="p-2 text-sm underline">Load more chats</button>}
        </section>
        <section aria-label="Selected conversation"
          className="flex h-[clamp(20rem,62dvh,36rem)] min-h-0 min-w-0 flex-col overflow-hidden rounded-xl border border-[var(--border)] bg-[var(--surface)] md:h-full">
          <h2 className="shrink-0 border-b border-[var(--border)] px-4 py-3 break-words font-semibold">
            {sessions.find(session => session.id === selected)?.title || 'Conversation'}
          </h2>
          <div key={selected} role="region" aria-label="Conversation messages" tabIndex={0}
            className="min-h-0 flex-1 overflow-y-auto overscroll-y-contain p-4 focus-visible:outline focus-visible:-outline-offset-2">
            {!selected ? <p className="text-sm text-[var(--text-secondary)]">Choose a chat to open it here.</p> : <>
              {transcript.isPending && <p role="status">Loading conversation…</p>}
              {transcript.isError && <p role="alert">This conversation is unavailable to your account.</p>}
              {transcript.hasNextPage && <button type="button" disabled={transcript.isFetchingNextPage}
                onClick={() => void transcript.fetchNextPage()} className="mb-3 text-sm underline">Load earlier messages</button>}
              <ol className="space-y-3">
                {messages.map(message => <li key={message.id} className={`w-fit max-w-[90%] rounded-2xl border border-[var(--border)] px-4 py-3 ${message.role === 'user' ? 'ml-auto bg-[var(--surface-soft)]' : ''}`}>
                  <span className="block text-xs font-semibold">{message.role === 'user' ? 'You' : 'Aura'}</span>
                  <p className="mt-1 whitespace-pre-wrap break-words text-sm">{message.text}</p>
                </li>)}
              </ol>
            </>}
          </div>
        </section>
      </div> : <>
      {isPending && <p role="status" className="mt-6">Loading conversation activity…</p>}
      {isError && <div className="mt-6">
        <p role="alert">Could not load conversation activity.</p>
        <button type="button" className="min-h-11 underline" onClick={() => void refetch()}>Try again</button>
      </div>}
      {data && <section className="mt-6 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-5">
        <h2 className="text-xl font-semibold">{data.total} visitor {data.total === 1 ? 'conversation' : 'conversations'}</h2>
        {!data.items.length ? <p className="mt-2 text-sm text-[var(--text-secondary)]">No visitor conversations in the last 7 days.</p> : <>
          <p className="mt-2 text-sm text-[var(--text-secondary)]">
            {data.total > data.items.length ? `Showing the latest ${data.items.length}. ` : ''}
            Visitor chat content is private. This list shows when each conversation was last active.
          </p>
          <ul className="mt-4 divide-y divide-[var(--border)]">
            {data.items.map((item, index) => {
              const timestamp = typeof item === 'string' ? item : item.lastActive;
              const loggedIn = typeof item === 'string' ? null : item.loggedIn;
              return (
              <li key={`${timestamp}-${index}`} className="flex items-center gap-3 py-3 text-sm">
                <span className="grid h-9 w-9 shrink-0 place-items-center rounded-lg bg-[var(--surface-soft)]"><MessageSquare size={16} aria-hidden="true" /></span>
                <div><p className="font-medium">Visitor chat
                  <span className="ml-2 text-xs font-normal text-[var(--text-secondary)]">
                    {loggedIn === null ? 'Sign-in status unavailable' : loggedIn ? 'Last active signed in' : 'Last active as a guest'}
                  </span>
                </p>
                  <time className="text-[var(--text-secondary)]" dateTime={timestamp}>{activityTime.format(new Date(timestamp))}</time>
                </div>
              </li>
              );
            })}
          </ul>
        </>}
      </section>}
      </>}
    </main>
  </div>;
}
