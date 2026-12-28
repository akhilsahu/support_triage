import { useId, useRef, useState } from 'react';
import { Bot, ChevronDown, LockKeyhole } from 'lucide-react';
import { motion, useReducedMotion } from 'motion/react';

const bars = [5, 11, 18, 10, 24, 16, 8, 14, 5];
const starter = 'Keep replies short and friendly. Answer the main question first. If the request is unclear, ask one follow-up question. When helpful, suggest a next step using a link from this Space.';

export function AuraInstructions({ value, onChange }: { value: string; onChange: (value: string) => void }) {
  const id = useId();
  const field = useRef<HTMLTextAreaElement>(null);
  const [open, setOpen] = useState(false);
  const [focused, setFocused] = useState(false);
  const reduced = useReducedMotion();
  const active = value.trim().length > 0;
  const duration = reduced ? 0 : 0.26;

  return (
    <section className="px-6 py-4 sm:px-7">
      <button type="button" aria-expanded={open} aria-controls={id}
        onClick={() => setOpen(!open)}
        className="group flex w-full items-center gap-3 rounded-xl py-2 text-left focus-visible:outline focus-visible:outline-2 focus-visible:outline-[var(--accent-ink)]">
        <span aria-hidden="true" className="relative flex h-11 w-11 shrink-0 items-center justify-center gap-0.5 overflow-hidden rounded-xl bg-[var(--accent-soft)] text-[var(--accent-ink)]">
          <motion.span className="absolute inset-0 bg-[radial-gradient(circle,var(--accent-soft),transparent_70%)]"
            animate={{ scale: focused ? 1.8 : 1, opacity: open ? 1 : 0 }} transition={{ duration }} />
          {bars.map((height, i) => (
            <motion.span key={i} className="relative w-0.5 rounded-full bg-current"
              initial={false}
              animate={{ height: reduced ? height : open
                ? [height, 28 - height, focused ? height * 1.2 : height]
                : height * 0.72 }}
              transition={{ duration: duration * 1.6, delay: reduced ? 0 : i * 0.025 }} />
          ))}
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-sm font-semibold text-[var(--text-primary)]">Aura instructions</span>
          <span className="block text-xs leading-relaxed text-[var(--text-secondary)]">
            {active ? 'Custom guidance for this Space' : 'Guide how Aura replies to visitors'}
          </span>
        </span>
        <motion.span animate={{ rotate: open ? 180 : 0 }} transition={{ duration }} aria-hidden="true">
          <ChevronDown size={18} />
        </motion.span>
      </button>
      <motion.div id={id} initial={false} aria-hidden={!open}
        animate={{ height: open ? 'auto' : 0, opacity: open ? 1 : 0 }}
        transition={{ duration, ease: [0.22, 1, 0.36, 1] }} className="overflow-hidden">
        <div className="px-0.5 pb-2 pt-3">
          <div className="flex min-h-8 flex-wrap items-center justify-between gap-2">
            <label htmlFor={id + '-text'} className="text-sm font-medium">How should Aura respond?</label>
            {!active && (
              <button type="button" tabIndex={open ? 0 : -1}
                onClick={() => {
                  onChange(starter);
                  field.current?.focus();
                }}
                className="inline-flex cursor-pointer items-center gap-1.5 rounded-full border border-[var(--border)] bg-[var(--surface-soft)] px-3 py-1.5 text-xs font-semibold text-[var(--text-primary)] transition-colors hover:border-[var(--accent)] hover:bg-[var(--surface)] focus-visible:outline-[var(--accent-ink)]">
                <Bot size={14} aria-hidden="true" className="text-[var(--accent-ink)]" />
                Use example
              </button>
            )}
          </div>
          <textarea ref={field} id={id + '-text'} rows={4} maxLength={1000} value={value} tabIndex={open ? 0 : -1}
            aria-describedby={id + '-hint'} onFocus={() => setFocused(true)} onBlur={() => setFocused(false)}
            onChange={e => onChange(e.target.value)}
            placeholder="Keep replies short and friendly. When someone asks about availability, suggest my booking link."
            className="mt-2 block w-full resize-y rounded-xl border border-[var(--border)] bg-[var(--surface-soft)] p-3 text-base text-[var(--text-primary)] outline-none focus:border-[var(--accent-ink)] focus:ring-2 focus:ring-[var(--accent-soft)] sm:text-sm" />
          <div className="mt-2 flex items-start gap-2 text-xs leading-relaxed text-[var(--text-secondary)]">
            <LockKeyhole aria-hidden="true" size={14} className="mt-0.5 shrink-0" />
            <p id={id + '-hint'} className="flex-1">Only you can edit this. Leave blank for default replies. Keep sensitive details out.</p>
            <span className="tabular-nums">{value.length}/1000</span>
          </div>
        </div>
      </motion.div>
    </section>
  );
}
