import { lazy, Suspense, useEffect, useState, type FormEvent } from 'react';
import axios, { type AxiosInstance } from 'axios';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Bot } from 'lucide-react';
import './panel.css';
import { Button } from './Button';
import { BotApi } from './api';
import ManagedSpaces from './ManagedSpaces';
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
  const [session, setSession] = useState<{ api: AxiosInstance; cache: QueryClient; load: LoadReport }>();
  const [error, setError] = useState('');
  const [busy, setBusy] = useState(false);

  async function login(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const key = String(new FormData(event.currentTarget).get('key')).trim();
    const api = axios.create({
      baseURL: '/management',
      adapter: 'fetch',
      withCredentials: false,
      headers: { Authorization: 'Bearer ' + key },
    });
    setBusy(true);
    setError('');
    try {
      const { data } = await api.get('/access', { baseURL: analytics ? analyticsApi : '/management' });
      if (data.enabled !== true) throw new Error();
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
      setSession({ api, cache, load });
    } catch (err) {
      setError(
        axios.isAxiosError(err) && err.response?.status === 401
          ? 'Check your operator key and try again.'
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
            <a className="underline underline-offset-4" href={analytics ? '/admin/bot/' : analyticsPath}
              onClick={event => {
                if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
                event.preventDefault();
                history.pushState(null, '', event.currentTarget.href);
                setAnalytics(isAnalytics());
              }}>{analytics ? 'Bot panel' : 'Site analytics'}</a>
            <Button
              variant="outline"
              size="sm"
              onClick={() => {
                session.cache.clear();
                setSession(undefined);
              }}
            >
              Sign out
            </Button>
          </nav>
        )}
      </header>
      {session && analytics && (
        <Suspense fallback={<p className="p-6">Loading analytics…</p>}>
          <Analytics load={session.load} />
        </Suspense>
      )}
      {session ? (
        <BotApi.Provider value={session.api}>
          <QueryClientProvider client={session.cache}>
            <div hidden={analytics}><ManagedSpaces active={!analytics} /></div>
          </QueryClientProvider>
        </BotApi.Provider>
      ) : (
        <main className="mx-auto max-w-md px-4 py-20">
          <form
            onSubmit={login}
            className="space-y-5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6"
          >
            <h1 className="text-2xl font-bold">{analytics ? 'Site analytics' : 'Bot panel'}</h1>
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
            <Button className="w-full" type="submit" isLoading={busy}>
              Sign in
            </Button>
          </form>
        </main>
      )}
    </div>
  );
}
