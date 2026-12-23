import { Check, Copy } from 'lucide-react';
import { useEffect, useState } from 'react';
import { yulloApiClient } from '../api/client';
import { useYulloAppStore } from '../store/useYulloAppStore';

export function CopyProfileLink({ spaceId, url, compact = false }: { spaceId: string; url: string; compact?: boolean }) {
  const ownerId = useYulloAppStore(state => state.user?.id);
  const [status, setStatus] = useState('');

  useEffect(() => {
    if (!compact || !status) return;
    const timer = window.setTimeout(() => setStatus(''), 2500);
    return () => window.clearTimeout(timer);
  }, [compact, status]);

  async function copy() {
    try {
      await navigator.clipboard.writeText(url);
    } catch {
      setStatus('Select the profile link and copy it manually.');
      return;
    }
    setStatus('Link copied');
    if (!ownerId || useYulloAppStore.getState().user?.id !== ownerId) return;
    // A failed measurement must never turn a successful copy into an error.
    void yulloApiClient.post(`/home/spaces/${spaceId}/link-copy`, null, {
      headers: { 'X-Yullo-Chat-Account': ownerId },
    }).catch(() => undefined);
  }

  if (compact) {
    const label = status || 'Copy link';
    return (
      <span className="relative inline-flex shrink-0">
        <button type="button" aria-label="Copy link" title={label} onClick={copy}
          className="inline-flex h-8 w-8 items-center justify-center rounded-md text-[var(--text-secondary)] hover:bg-[var(--surface-soft)] hover:text-[var(--text-primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--accent)]">
          {status === 'Link copied' ? <Check size={15} aria-hidden="true" /> : <Copy size={15} aria-hidden="true" />}
        </button>
        <span role="status" className={status && status !== 'Link copied' ? 'absolute right-0 top-full z-10 w-40 rounded-md bg-[var(--surface)] p-2 text-xs shadow' : 'sr-only'}>{status}</span>
      </span>
    );
  }

  return (
    <div className="flex flex-wrap items-center gap-3">
      <button type="button" onClick={copy}
        className="min-h-11 rounded-xl bg-[var(--accent)] px-4 font-semibold text-[var(--accent-on-solid)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--accent)]">
        Copy link
      </button>
      <span role="status" className="text-sm">{status}</span>
    </div>
  );
}
