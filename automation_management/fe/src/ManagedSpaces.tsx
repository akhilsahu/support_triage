import { useState } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Bot as BotIcon, BookOpen, Camera, Compass, HeartPulse, Pause, Play, Plus, ArrowUpRight } from 'lucide-react';
import { isAxiosError } from 'axios';
import { useBotApi } from './api';
import { SpaceEditor, type Profile } from './SpaceEditor';
import { Button } from './Button';

type Config = {
  instructions: string;
  interval_hours: number;
  daily_limit: number;
  timezone: string;
  sources: string[];
};
type Bot = {
  id: string;
  name: string;
  handle: string;
  kind: string;
  revision: number;
  parent_revision: number;
  active: boolean;
  live: boolean;
  designed: boolean;
  next_run: string;
  config: Config;
  sources: Record<string, string>;
};
type Evidence = { estimated_usd?: number; credit: string; image?: string; url: string; text: string };
type Run = {
  id: string;
  revision: number;
  state: string;
  message?: string;
  created: string;
  tokens?: number;
  model?: string;
  draft?: { title: string; body: string };
  evidence?: Evidence;
  post_id?: string;
  post_handle?: string;
};
type ExistingSpace = Pick<Bot, 'id' | 'name' | 'handle'> & { status: string };
type List = { spaces?: ExistingSpace[]; templates: Record<string, Profile>; bots: Bot[] };
type Action = (path: string, data: object, message: string, patch?: boolean) => Promise<void>;
export const publicOrigin = new URL(
  import.meta.env.VITE_PUBLIC_ORIGIN || (import.meta.env.DEV ? 'http://localhost:3000' : window.location.origin),
).origin;
const panel = 'rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-4 sm:p-6';
const field =
  'mt-2 block w-full rounded-xl border border-[var(--border-hover)] bg-[var(--surface-soft)] p-3 focus:outline-[var(--accent)]';
const muted = 'text-sm text-[var(--text-secondary)]';
const date = (value: string) =>
  new Date(value).toLocaleString(undefined, { dateStyle: 'medium', timeStyle: 'short' });

export default function ManagedSpaces({ active = true }: { active?: boolean }) {
  const cache = useQueryClient();
  const [editor, edit] = useState<string>();
  const [id, select] = useState('');
  const [notice, notify] = useState('');
  const [busy, setBusy] = useState(false);
  const api = useBotApi();
  const key = ['managed'];
  const list = useQuery({
    queryKey: [...key, 'list'],
    retry: false,
    enabled: active,
    refetchInterval: 15000,
    queryFn: async () => (await api.get<List>('/bots')).data,
  });
  const bots = list.data?.bots ?? [];
  const spaces = list.data?.spaces ?? [];
  const bot = bots.find((b) => b.id === id) ?? bots[0];
  const runs = useQuery({
    queryKey: [...key, bot?.id],
    enabled: active && !!bot,
    refetchInterval: 8000,
    queryFn: async () => (await api.get<Run[]>('/bots/' + bot.id + '/runs')).data,
  });
  const action: Action = async (path, data, message, patch) => {
    setBusy(true);
    notify('');
    try {
      const result = await api.request({ method: patch ? 'patch' : 'post', url: path, data });
      if (path === '/bots' || path.endsWith('/enable')) select(result.data.id);
      notify(result.data?.created === false && path.endsWith('/enable') ? 'Bot already enabled.' : message);
    } catch (e) {
      const detail = isAxiosError(e) && e.response?.data?.detail;
      notify(typeof detail === 'string' ? detail : 'Could not save. Check the fields and try again.');
    } finally {
      await cache.invalidateQueries({ queryKey: key });
      setBusy(false);
    }
  };
  return (
    <div className="text-[var(--text-primary)]">
      <main className="mx-auto max-w-5xl space-y-4 px-4 py-5 sm:px-6">
        {!editor && <div className="flex items-center justify-between gap-2">
          <h1 className="text-xl font-bold tracking-tight">Bot panel</h1>
          {list.data?.templates && !editor && <Button disabled={busy} onClick={() => edit('new')}><Plus size={17}/>Add bot</Button>}
        </div>}
        {editor && list.data?.templates ? (
          <SpaceEditor key={editor} id={editor} templates={list.data.templates}
            handles={[...bots, ...spaces].map(b => b.handle)} cancel={() => edit(undefined)}
            done={(saved) => {
              select(saved);
              notify(editor === 'new' ? 'Private Space created. Drafting is paused.' : 'Space saved.');
              edit(undefined);
              void cache.invalidateQueries({ queryKey: key });
            }} />
        ) : list.isError ? (
          <p role="alert">Managed Spaces unavailable for this account.</p>
        ) : !list.data ? (
          <p>Loading…</p>
        ) : (
          <fieldset disabled={busy} className="min-w-0 space-y-5">
            {spaces.length > 0 && <section aria-label="Existing Spaces" className="space-y-2">
              <h2 className="text-sm font-semibold">Existing Spaces <span className={muted}>({spaces.length})</span></h2>
              <div className="max-h-56 divide-y divide-[var(--border)] overflow-auto rounded-lg border border-[var(--border)] bg-[var(--surface)]">
                {spaces.map(space => <div key={space.id} className="flex items-center gap-2 pe-2">
                  <a
                  href={publicOrigin + '/yullo/spaces/' + space.id} target="_blank" rel="noopener noreferrer"
                  className="flex min-w-0 flex-1 items-center gap-3 px-3 py-2 text-sm hover:bg-[var(--surface-soft)] focus-visible:-outline-offset-2">
                  <span className="min-w-0 flex-1"><strong className="block truncate">{space.name}</strong>
                    <span className="block truncate text-xs text-[var(--text-secondary)]">@{space.handle}</span>
                  </span>
                  <span className="text-xs">{space.status === 'live' ? 'Live' : 'Draft'}</span>
                  <span className="hidden items-center gap-1 text-xs font-medium sm:inline-flex">Open Space <ArrowUpRight size={14}/></span>
                  </a>
                  <Button size="sm" onClick={() => action('/spaces/' + space.id + '/enable', {}, 'Bot added. Schedule paused.')}>Enable bot</Button>
                </div>)}
              </div>
              <p className="text-xs text-[var(--text-secondary)]">Your Space stays unchanged. Select Resume after enabling a bot to start drafting.</p>
            </section>}
            <h2 className="text-sm font-semibold">Managed Spaces ({bots.length})</h2>
            {!bots.length && !spaces.length && <p className={muted}>Choose Add bot to create a managed Space.</p>}
            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
              {bots.map(item => {
                const kind = item.kind;
                const Icon = kind === 'custom' ? BotIcon : kind === 'travel' ? Compass : kind === 'fitness' ? HeartPulse : kind === 'education' ? BookOpen : Camera;
                return (
                  <button
                    key={item.id}
                    aria-pressed={bot.id === item.id}
                    onClick={() => {
                      select(item.id);
                      notify('');
                    }}
                    className={
                      panel +
                      ' flex items-center gap-3 text-left aria-pressed:ring-2 aria-pressed:ring-[var(--accent)] aria-pressed:bg-[var(--accent-soft)]'
                    }
                  >
                    <Icon size={22} />
                    <span className="min-w-0 break-words">
                      <strong>{item.name}</strong>
                      <span className={"block " + muted}>@{item.handle}</span>
                      <span className={'block ' + muted}>
                        {item.active ? 'Active' : 'Paused'} · {item.live ? 'Live' : 'Private'}
                      </span>
                    </span>
                  </button>
                );
              })}
            </div>
            <div role="status" className="text-sm font-medium empty:hidden">
              {busy ? 'Working…' : notice}
            </div>
            {bot && <Workspace edit={() => edit(bot.id)} key={bot.id} bot={bot} runs={runs.data ?? []} action={action} />}
            {runs.isError && <p role="alert">Could not load activity.</p>}
          </fieldset>
        )}
      </main>
    </div>
  );
}

function Workspace({ bot, runs, action, edit }: { edit: () => void; bot: Bot; runs: Run[]; action: Action }) {
  const [tab, setTab] = useState('Review');
  const path = '/bots/' + bot.id;
  const pending = runs.filter((r) => r.state === 'review');
  const running = runs.some((r) => ['queued', 'running'].includes(r.state));
  const latest = [...runs].sort((a, b) => b.created.localeCompare(a.created))[0];
  const command = (name: string) =>
    action(
      path + '/' + name,
      { revision: bot.revision },
      name === 'run' ? 'Source check requested.' : 'Schedule updated.',
    );
  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h2 className="text-xl font-semibold">{bot.name}</h2>
          <p className={muted}>
            {running ? 'Preparing a draft…' : bot.active ? 'Next check ' + date(bot.next_run) : 'Schedule paused'}
          </p>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <Button variant="outline" onClick={edit}>Edit Space</Button>
          <a href={publicOrigin + '/yullo/spaces/' + bot.id + '/appearance'}
             target="_blank" rel="noopener noreferrer"
             className="inline-flex min-h-11 items-center gap-1 px-2 text-sm underline">
            Appearance <ArrowUpRight size={14} />
          </a>
          {bot.live && (
            <a
              target="_blank"
              rel="noopener noreferrer"
              className="inline-flex min-h-11 items-center gap-1 px-2 text-sm underline"
              href={publicOrigin + '/' + encodeURIComponent(bot.handle)}
            >
              View live Space <ArrowUpRight size={14} />
            </a>
          )}
          <Button size="sm" variant="outline" onClick={() => command(bot.active ? 'pause' : 'resume')}>
            {bot.active ? (
              <>
                <Pause size={14} />
                Pause
              </>
            ) : (
              <>
                <Play size={14} />
                Resume
              </>
            )}
          </Button>
          <Button size="sm" disabled={!bot.active || running} onClick={() => command('run')}>
            Run now
          </Button>
        </div>
      </div>
      <nav aria-label="Bot controls" className="flex flex-wrap gap-2">
        {['Review', 'Content', 'Activity', 'Settings'].map((t) => (
          <Button
            size="sm"
            key={t}
            aria-pressed={tab === t}
            variant={tab === t ? 'primary' : 'ghost'}
            onClick={() => setTab(t)}
          >
            {t}
            {t === 'Review' && ' (' + pending.length + ')'}
          </Button>
        ))}
      </nav>
      {tab === 'Settings' && (
        <section className={panel + ' space-y-4'}>
          <h3 className="font-semibold">Public profile</h3>
          {!bot.designed && bot.kind === 'travel' && <p className={muted}>Open Appearance in the Space to generate the first design once the guide is ready.</p>}
          {!bot.designed && bot.kind !== 'travel' && bot.kind !== 'custom' && (
            <div>
              <p className={muted}>
                Add a logo, cover, three illustrated lessons, a public PDF and a source link. Existing designs are
                protected.
              </p>
              <Button
                onClick={() =>
                  action(
                    path + '/profile',
                    { revision: bot.revision, parent_revision: bot.parent_revision },
                    'Profile created. Aura is indexing the guide and link.',
                  )
                }
              >
                Set up profile
              </Button>
            </div>
          )}
          <form
            className="space-y-3"
            onSubmit={(event) => {
              event.preventDefault();
              void action(
                path + '/booking',
                {
                  revision: bot.revision,
                  parent_revision: bot.parent_revision,
                  url: new FormData(event.currentTarget).get('url'),
                },
                'Booking link added.',
              );
            }}
          >
            <label className="block">
              Public booking link (optional)
              <input
                className={field}
                name="url"
                type="url"
                required
                pattern="https://.+"
                placeholder="https://"
                maxLength={500}
              />
            </label>
            <p className={muted}>Only add a scheduling page you manage. Visitors will see it on the live Space.</p>
            <Button type="submit" variant="outline">
              Add booking link
            </Button>
          </form>
        </section>
      )}
      {tab === 'Settings' && <Settings key={bot.revision} bot={bot} action={action} />}
      {tab === 'Review' && !pending.length && (
        <div className={panel}>
          <strong>{running ? 'Checking sources' : 'No drafts waiting'}</strong>
          <p className={muted}>
            {latest
              ? 'Latest check · ' + date(latest.created) + ' · ' + (latest.message || latest.state)
              : bot.kind === 'custom' ? 'Add a description in Edit Space, then resume the bot to draft an introduction.'
              : 'Resume this profile to start the first check.'}
          </p>
        </div>
      )}
      {tab === 'Content' && !runs.some((r) => r.post_id) && <p>No published posts yet.</p>}
      {tab === 'Activity' && (
        <div className={panel}>
          <p>
            Reported tokens in this list · {runs.reduce((sum, r) => sum + (r.tokens ?? 0), 0).toLocaleString()}
          </p>
          {runs.map((r) => (
            <div className="mt-3 border-t border-[var(--border)] pt-3" key={r.id}>
              <strong className="capitalize">{r.state}</strong> · {date(r.created)}
              <p className={muted}>
                {r.message || r.model} {r.tokens != null && ' · ' + r.tokens + ' tokens'}
                {r.evidence?.estimated_usd != null && ' · est. $' + r.evidence.estimated_usd.toFixed(5)}
              </p>
            </div>
          ))}
        </div>
      )}
      {runs
        .filter((r) => (tab === 'Review' ? r.state === 'review' : tab === 'Content' && r.post_id))
        .map((r) => (
          <article
            className={panel + ' grid items-start gap-5 break-words md:grid-cols-[minmax(0,2fr)_minmax(0,3fr)]'}
            key={r.id + r.revision}
          >
            {r.evidence && <Source item={r.evidence} />}
            <div className="min-w-0 space-y-3">
              {r.post_id ? (
                <>
                  <h3 className="font-semibold">{r.draft?.title}</h3>
                  <p>{r.draft?.body}</p>
                  {r.post_handle && (
                    <a
                      target="_blank"
                      rel="noopener noreferrer"
                      className="inline-block underline"
                      href={publicOrigin + '/' + encodeURIComponent(r.post_handle)}
                    >
                      View live post
                    </a>
                  )}
                </>
              ) : (
                <Editor bot={bot} row={r} action={action} />
              )}
            </div>
          </article>
        ))}
    </section>
  );
}

function Source({ item }: { item: Evidence }) {
  return (
    <div className="space-y-2">
      {item.image && (
        <img
          className="max-h-96 w-full rounded-xl object-contain"
          src={item.image}
          alt="Photograph for review"
          referrerPolicy="no-referrer"
        />
      )}
      <a className="text-sm font-medium underline" href={item.url} target="_blank" rel="noreferrer">
        {item.credit} ↗
      </a>
      <details className={muted}>
        <summary className="cursor-pointer">Source excerpt</summary>
        {item.text}
      </details>
    </div>
  );
}

function Editor({ bot, row, action }: { bot: Bot; row: Run; action: Action }) {
  const [draft, change] = useState(row.draft!);
  const path = '/content/' + row.id;
  const dirty = draft.title !== row.draft?.title || draft.body !== row.draft.body;
  return (
    <>
      <label className="block">
        Title
        <input
          className={field}
          value={draft.title}
          maxLength={100}
          onChange={(e) => change({ ...draft, title: e.target.value })}
        />
      </label>
      <label className="block">
        Post
        <textarea
          className={field}
          rows={6}
          maxLength={1500}
          value={draft.body}
          onChange={(e) => change({ ...draft, body: e.target.value })}
        />
      </label>
      <p className={muted}>
        Check the source and usage rights. Approval publishes {bot.live ? 'the post' : 'this profile and post'} and
        activates a worldwide Beacon for 24 hours.
      </p>
      <div className="flex flex-wrap gap-2">
        {dirty ? (
          <Button onClick={() => action(path, { revision: row.revision, draft }, 'Draft saved.', true)}>
            Save edits
          </Button>
        ) : (
          <Button
            disabled={!bot.active}
            onClick={() => {
              if (window.confirm('Publish publicly and feature worldwide for 24 hours?'))
                void action(
                  path + '/approve',
                  { revision: row.revision, parent_revision: bot.parent_revision },
                  'Published. Aura is indexing the post.',
                );
            }}
          >
            Approve and publish
          </Button>
        )}
        <Button
          variant="outline"
          onClick={() => action(path + '/reject', { revision: row.revision }, 'Draft rejected.')}
        >
          Reject
        </Button>
      </div>
    </>
  );
}

function Settings({ bot, action }: { bot: Bot; action: Action }) {
  const api = useBotApi();
  const [url, setUrl] = useState('');
  const [sample, show] = useState<Evidence>();
  const [status, set] = useState('');
  const path = '/bots/' + bot.id;
  return (
    <form
      className={panel + ' space-y-4'}
      onSubmit={(event) => {
        event.preventDefault();
        const f = new FormData(event.currentTarget);
        void action(
          path,
          {
            revision: bot.revision,
            config: {
              sources: f.getAll('sources'),
              instructions: f.get('instructions'),
              daily_limit: Number(f.get('daily_limit')),
              interval_hours: Number(f.get('interval_hours')),
              timezone: f.get('timezone'),
            },
          },
          'Settings saved.',
          true,
        );
      }}
    >
      <strong>Approved sources</strong>
      {bot.kind === 'custom' && <>
        <input type="hidden" name="sources" value="Space description" />
        <p className={muted}>Space description · Update it in Edit Space for a new draft. Knowledge links, files and private notes are excluded.</p>
      </>}
      {Object.entries(bot.sources).map(([name, url]) => (
        <label key={name} className="flex items-center gap-2">
          <input
            type="checkbox"
            name="sources"
            className="size-5 accent-[var(--accent)]"
            value={name}
            defaultChecked={bot.config.sources.includes(name)}
          />
          <span className="min-w-0 break-all">
            {name.startsWith('https://') ? name : name + ' · ' + new URL(url).hostname}
          </span>
        </label>
      ))}
      {bot.kind !== 'photography' && bot.kind !== 'travel' && bot.kind !== 'custom' && (
        <div className="flex flex-wrap items-end gap-2">
          <label className="min-w-0 flex-1">
            {bot.kind === 'fitness' ? 'WHO fact sheet URL' : 'MIT OpenCourseWare course URL'}
            <input
              className={field}
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              placeholder="https://"
              maxLength={256}
            />
          </label>
          <Button
            size="sm"
            variant="outline"
            disabled={!url.trim()}
            onClick={() => action(path + '/sources', { url, revision: bot.revision }, 'Source added.')}
          >
            Add source
          </Button>
        </div>
      )}
      <Button
        variant="outline"
        size="sm"
        disabled={status === 'Checking…'}
        onClick={async () => {
          set('Checking…');
          show(undefined);
          try {
            show((await api.post(path + '/sources/test')).data);
            set('');
          } catch {
            set('No usable source found.');
          }
        }}
      >
        Test saved sources
      </Button>{' '}
      <span role="status">{status}</span>
      {sample && <Source item={sample} />}
      <label className="block">
        Draft instructions
        <textarea
          className={field}
          name="instructions"
          defaultValue={bot.config.instructions}
          required
          minLength={5}
          maxLength={1000}
        />
      </label>
      <div className="grid gap-4 sm:grid-cols-3">
        <label>
          Check every (hours)
          <input
            className={field}
            type="number"
            required
            min={1}
            max={24}
            name="interval_hours"
            defaultValue={bot.config.interval_hours}
          />
        </label>
        <label>
          Daily draft limit
          <input
            className={field}
            type="number"
            required
            min={1}
            max={8}
            name="daily_limit"
            defaultValue={bot.config.daily_limit}
          />
        </label>
        <label>
          Time zone
          <input className={field} name="timezone" required defaultValue={bot.config.timezone} />
        </label>
      </div>
      <Button type="submit">Save settings</Button>
    </form>
  );
}
