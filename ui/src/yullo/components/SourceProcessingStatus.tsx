import { Loader2 } from 'lucide-react'

const pendingStatuses = new Set(['uploaded', 'pending', 'queued', 'running', 'processing', 'parsing_preview'])

export function isSourceProcessing(source: { status: string }) {
  return pendingStatuses.has(source.status)
}

export function SourceProcessingStatus({ label }: { label: string }) {
  return <span role="status" className="mt-2 inline-flex max-w-full items-center gap-2 rounded-lg bg-[var(--accent-soft)] px-2.5 py-1 text-xs font-medium text-[var(--text-primary)] shadow-[0_0_18px_var(--accent-soft)]">
    <Loader2 size={14} aria-hidden="true" className="shrink-0 text-[var(--accent-ink)] motion-safe:animate-spin" />
    {label}
  </span>
}
