import { useState, type FormEvent } from 'react';
import axios, { type AxiosInstance } from 'axios';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { Bot } from 'lucide-react';
import './panel.css';
import { Button } from './Button';
import { BotApi } from './api';
import ManagedSpaces from './ManagedSpaces';

export default function BotPanel() {
  const [session, setSession] = useState<{ api: AxiosInstance; cache: QueryClient }>();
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
      const { data } = await api.get('/access');
      if (data.enabled !== true) throw new Error();
      const cache = new QueryClient({ defaultOptions: { queries: { retry: false } } });
      api.interceptors.response.use(undefined, (err) => {
        if ([401, 403].includes(err.response?.status)) {
          cache.clear();
          setSession((current) => (current?.api === api ? undefined : current));
        }
        return Promise.reject(err);
      });
      setSession({ api, cache });
    } catch (err) {
      setError(
        axios.isAxiosError(err) && err.response?.status === 401
          ? 'Check your operator key and try again.'
          : 'Could not open the bot panel. Try again later.',
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="min-h-screen bg-[var(--canvas)] text-[var(--text-primary)]">
      <header className="flex items-center justify-between border-b border-[var(--border)] px-5 py-4">
        <strong className="flex items-center gap-2">
          <Bot aria-hidden /> Yullo Automation
        </strong>
        {session && (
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
        )}
      </header>
      {session ? (
        <BotApi.Provider value={session.api}>
          <QueryClientProvider client={session.cache}>
            <ManagedSpaces />
          </QueryClientProvider>
        </BotApi.Provider>
      ) : (
        <main className="mx-auto max-w-md px-4 py-20">
          <form
            onSubmit={login}
            className="space-y-5 rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6"
          >
            <h1 className="text-2xl font-bold">Bot panel</h1>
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
