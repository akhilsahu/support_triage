import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react';
import axios, { type AxiosInstance } from 'axios';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Bot } from 'lucide-react';
import './panel.css';
import { Button } from './Button';
import { BotApi } from './api';
import ManagedSpaces, { publicOrigin } from './ManagedSpaces';
import type { LoadReport } from './analytics/report';

const Analytics = lazy(() => import('./analytics/Dashboard'));
const analyticsPath = '/admin/analytics';
const analyticsApi = '/api/v1/yullo/site-analytics';
const isAnalytics = () => location.pathname.replace(/\/$/, '') === analyticsPath;

export default function BotPanel() {
  const [analytics, setAnalytics] = useState(isAnalytics);
  useEffect(() => {
    const sync = () => setAnalytics(isAnalytics());
    window.addEventListener('popstate', sync);
    return () => window.removeEventListener('popstate', sync);
  }, []);
  useEffect(() => {
    document.title = analytics ? 'Site analytics · Yullo' : 'Bot panel · Yullo Automation';
  }, [analytics]);
  const [session, setSession] = useState<{ api: AxiosInstance; cache: QueryClient; admin: boolean; load: LoadReport }>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!isAnalytics() && new URLSearchParams(location.search).get('signedIn') === '1') {
      history.replaceState(null, '', location.pathname);
      void connect('', true);
    }
  }, []);

  function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const key = String(new FormData(event.currentTarget).get('key')).trim();
    if (key) void connect(key);
  }

  async function connect(key: string, returning = false) {
    if (analytics && !key) return;
    const api = axios.create({
      baseURL: '/management',
      adapter: 'fetch',
      withCredentials: !key,
      headers: key ? { Authorization: 'Bearer ' + key } : {},
    });
    setBusy(true);
    setError('');
    try {
      const { data } = await api.get('/access', { baseURL: analytics ? analyticsApi : '/management' });
      if (data.enabled !== true) throw new Error();
      if (!key) {
        if (!data.account_id) throw new Error();
        api.defaults.headers.common['X-Yullo-Chat-Account'] = data.account_id;
        let csrf: string | undefined;
        api.interceptors.request.use(async config => {
          if (config.method !== 'get') {
            csrf ??= (await api.get('/me', { baseURL: '/api/v1/yullo/auth' })).data.csrf_token;
            config.headers.set('X-Yullo-CSRF', csrf);
          }
          return config;
        });
        // Another Yullo tab can rotate the token. Retry only rejected CSRF checks.
        api.interceptors.response.use(undefined, err => {
          if (err.response?.status === 403 && err.response.data?.detail === 'Invalid CSRF token'
            && err.config && !err.config.csrfRetried) {
            csrf = undefined;
            return api.request({ ...err.config, csrfRetried: true });
          }
          return Promise.reject(err);
        });
      }
      const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      api.interceptors.response.use(undefined, (err) => {
        if ([401, 403].includes(err.response?.status)) {
          cache.clear();
          setSession((current) => (current?.api === api ? undefined : current));
        }
        return Promise.reject(err);
      });
      const load: LoadReport = async (start, end, signal, sessionPage) =>
        (await api.get('/report', { baseURL: analyticsApi, params: { start, end, session_page: sessionPage }, signal })).data;
      setSession({ api, cache, load, admin: Boolean(key) });
    } catch (err) {
      if (!key && !returning && axios.isAxiosError(err) && err.response?.status === 401) {
        location.assign(publicOrigin + '/yullo/auth?intent=bot');
        return;
      }
      setError(
        axios.isAxiosError(err) && err.response?.status === 401
          ? key ? 'Check your operator key and try again.' : 'Please sign in to Yullo again.'
          : 'Could not open the panel. Try again later.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--canvas)] text-[var(--text-primary)]">
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--border)] px-5 py-4">
        <strong className="flex items-center gap-2">
          <Bot aria-hidden /> Yullo Automation
        </strong>
        {session && (
          <nav className="flex items-center gap-4 text-sm font-semibold">
            {session.admin && <a className="underline underline-offset-4" href={analytics ? '/admin/bot/' : analyticsPath}
              onClick={event => {
                if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                history.pushState(null, '', event.currentTarget.href);
                setAnalytics(isAnalytics());
              }}>{analytics ? 'Bot panel' : 'Site analytics'}</a>}
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                session.cache.clear();
                setSession(undefined);
              }}
            >
              {session.admin ? 'Sign out' : 'Exit panel'}
            </Button>
          </nav>
        )}
      </header>
      {session?.admin && analytics && (
        <Suspense fallback={<p className="p-6">Loading analytics…</p>}>
          <Analytics load={session.load} />
        </Suspense>
      )}
      {session ? (
        <BotApi.Provider value={session.api}>
          <QueryClientProvider client={session.cache}>
            <div hidden={session.admin && analytics}><ManagedSpaces active={!session.admin || !analytics} /></div>
          </QueryClientProvider>
        </BotApi.Provider>
      ) : (
        <main className="mx-auto max-w-md px-4 py-20">
          <form
            onSubmit={login}
            className="space-y-5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6"
          >
            <h1 className="text-2xl font-bold">{analytics ? 'Site analytics' : 'Bot panel'}</h1>
            {!analytics && <>
              <Button className="w-full" disabled={busy} onClick={() => void connect('')}>Continue with Yullo</Button>
              <p className="border-t border-[var(--border)] pt-4 text-xs text-[var(--text-secondary)]">Admin access</p>
            </>}
            <label className="block text-sm font-medium">
              Operator key
              <input
                required
                name="key"
                autoComplete="current-password"
                type="password"
                className="mt-2 block w-full rounded-xl border border-[var(--border-hover)] bg-[var(--surface-soft)] p-3 focus:outline-[var(--accent)]"
              />
            </label>
            {error && <p role="alert">{error}</p>}
            <Button variant={analytics ? "primary" : "outline"} className="w-full" type="submit" isLoading={busy}>
              Sign in
            </Button>
          </form>
        </main>
      )}
    </div>
  );
}
