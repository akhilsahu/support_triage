import { useEffect, useRef, useState, type MouseEvent, type ReactNode } from 'react';
import { Link } from 'react-router-dom';
import { Archive, ArrowRight, MoreHorizontal, Trash2 } from 'lucide-react';
import { useMutation, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import * as Dialog from '@radix-ui/react-dialog';
import { formsApi } from '../../api/forms';
import type { HomeSpace } from '../../home/types';

const revealWidth = 88;

function SpaceRow({ space, open, onReveal, onRemove, children }: {
  space: HomeSpace;
  children?: ReactNode;
  open: boolean;
  onReveal: (show: boolean) => void;
  onRemove: () => void;
}) {
  const isDraft = space.status === 'draft';
  const needsAttention = space.auraStatus === 'attention';
  const count = space.conversationCount7d;
  const row = useRef<HTMLElement>(null);
  const start = useRef<{ id: number; x: number; y: number } | null>(null);
  const suppressClick = useRef(false);
  const [drag, setDrag] = useState<number | null>(null);
  const offset = drag ?? (open ? -revealWidth : 0);

  // A swipe or a click to dismiss the reveal must never open or share a profile.
  function guardClick(event: MouseEvent) {
    const swiped = suppressClick.current && event.detail !== 0;
    if (!open && !swiped) return;
    event.preventDefault();
    event.stopPropagation();
    if (!swiped) onReveal(false);
  }

  // Two-finger trackpad swipes arrive as wheel events, not pointer drags.
  useEffect(() => {
    const node = row.current!;
    let distance = 0;
    let last = 0;
    const swipe = (event: WheelEvent) => {
      if (event.ctrlKey || Math.abs(event.deltaX) <= Math.abs(event.deltaY) * 1.5) return;
      if (event.cancelable) event.preventDefault();
      if (event.timeStamp - last > 160 || distance * event.deltaX < 0) distance = 0;
      last = event.timeStamp;
      distance += event.deltaX;
      if (Math.abs(distance) >= 36) {
        onReveal(distance > 0);
        distance = 0;
      }
    };
    node.addEventListener('wheel', swipe, { passive: false });
    return () => node.removeEventListener('wheel', swipe);
  }, [onReveal]);

  useEffect(() => {
    if (!open) return;
    const dismiss = (event: PointerEvent) => {
      if (!row.current?.contains(event.target as Node)) onReveal(false);
    };
    document.addEventListener('pointerdown', dismiss);
    return () => document.removeEventListener('pointerdown', dismiss);
  }, [open, onReveal]);

  return (
    <article ref={row} aria-label={space.name} className="relative overflow-clip border-b border-[var(--border)] last:border-0"
      onKeyDown={event => { if (event.key === 'Escape') onReveal(false); }}>
      <div className="relative flex select-none items-center gap-1 py-4 motion-safe:transition-transform motion-safe:duration-200"
        style={{ touchAction: 'pan-y pinch-zoom', transform: `translateX(${offset}px)`, transitionDuration: drag === null ? undefined : '0s' }}
        onPointerDown={event => {
          if (!event.isPrimary || event.button !== 0) return;
          suppressClick.current = false;
          start.current = { id: event.pointerId, x: event.clientX, y: event.clientY };
        }}
        onPointerMove={event => {
          const origin = start.current;
          if (!origin || origin.id !== event.pointerId || !event.buttons) return;
          const dx = event.clientX - origin.x;
          const dy = event.clientY - origin.y;
          if (!suppressClick.current) {
            if (Math.max(Math.abs(dx), Math.abs(dy)) < 8) return;
            if (Math.abs(dy) >= Math.abs(dx)) { start.current = null; return; }
            suppressClick.current = true;
            event.currentTarget.setPointerCapture(event.pointerId);
          }
          setDrag(Math.max(-revealWidth, Math.min(0, dx - (open ? revealWidth : 0))));
        }}
        onPointerUp={event => {
          if (start.current?.id !== event.pointerId) return;
          if (suppressClick.current) onReveal(event.clientX - start.current.x < (open ? 36 : -36));
          start.current = null;
          setDrag(null);
        }}
        onPointerCancel={() => { start.current = null; setDrag(null); }}>
        {children ? (
          <div className="min-w-0 flex-1" onClickCapture={guardClick}>{children}</div>
        ) : <Link draggable={false} onClick={guardClick} to={`/yullo/spaces/${space.id}`} className="group flex min-w-0 flex-1 items-center gap-3 rounded-lg focus-visible:outline focus-visible:outline-offset-[-2px]">
          <div className="grid h-11 w-11 shrink-0 place-items-center overflow-hidden rounded-lg border border-[var(--border)] bg-[var(--surface-soft)] font-semibold">
            {space.avatarUrl ? <img draggable={false} src={space.avatarUrl} alt="" className="h-full w-full object-cover" loading="lazy" />
              : space.monogram || space.name.charAt(0)}
          </div>
          <div className="min-w-0 flex-1">
            <h4 className="break-words text-base font-semibold group-hover:underline">{space.name}</h4>
            <p className="break-words text-sm text-[var(--text-secondary)]">
              {space.handle && space.handle !== '@undefined' && (space.handle.startsWith('@draft-') ? 'Address pending · ' : `${space.handle} · `)}
              {isDraft ? 'Draft' : 'Live'}
              {needsAttention && ' · Needs review'}
            </p>
            {space.description && <p className="line-clamp-1 text-sm text-[var(--text-secondary)]">{space.description}</p>}
            {!isDraft && count != null && <p className="text-xs text-[var(--text-secondary)]">{count} {count === 1 ? 'chat' : 'chats'} in the last 7 days</p>}
          </div>
          <span className="flex shrink-0 items-center gap-1 text-sm font-medium text-[var(--text-primary)]">
            <span className="hidden sm:inline">{isDraft ? 'Continue setup' : 'Open Space'}</span>
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </span>
        </Link>}
        <button type="button" aria-label={`Removal options for ${space.name}`} aria-expanded={open}
          onClick={event => { if (!event.detail || !suppressClick.current) onReveal(!open); }}
          className="grid h-11 w-11 shrink-0 place-items-center rounded-lg text-[var(--text-secondary)] hover:bg-[var(--surface-soft)] focus-visible:outline-offset-[-3px]">
          <MoreHorizontal size={18} />
        </button>
        <button type="button" hidden={!open && drag === null} tabIndex={open ? 0 : -1}
          aria-label={`Delete ${space.name}`} style={{ width: revealWidth }}
          onClick={() => { if (open) onRemove(); }}
          className="absolute inset-y-1 left-full rounded-xl bg-red-700 text-sm font-medium text-white hover:bg-red-800 focus-visible:outline-offset-[-4px]">
          <Trash2 size={18} className="mx-auto mb-1" />Delete
        </button>
      </div>
    </article>
  );
}

export function SpaceList({ spaces, onRemoved, renderSpace }: {
  spaces: HomeSpace[];
  onRemoved?: () => void;
  renderSpace?: (space: HomeSpace) => ReactNode;
}) {
  const [revealed, setRevealed] = useState<string | null>(null);
  const [target, setTarget] = useState<HomeSpace | null>(null);
  const client = useQueryClient();
  const removal = useMutation({
    mutationFn: ({ id, action }: { id: string; action: 'delete' | 'archive' }) => formsApi.archiveOrDelete(id, action),
    onSuccess: () => {
      setTarget(null);
      setRevealed(null);
      onRemoved?.();
      void client.invalidateQueries({ queryKey: ['yullo-home'] });
      void client.invalidateQueries({ queryKey: ['yullo-space-hierarchy'] });
      void client.invalidateQueries({ queryKey: ['yullo-public-directory'] });
    },
  });
  const blocked = isAxiosError(removal.error) && removal.error.response?.status === 409;
  return (
    <div className="relative z-10 flex flex-col">
      {spaces.map(space => (
        <SpaceRow key={space.id} space={space} open={revealed === space.id}
          onReveal={show => setRevealed(show ? space.id : null)}
          onRemove={() => { removal.reset(); setTarget(space); }}>
          {renderSpace?.(space)}
        </SpaceRow>
      ))}
      <Dialog.Root open={!!target} onOpenChange={open => {
        if (!open && !removal.isPending) { setTarget(null); setRevealed(null); }
      }}>
        {target && <Dialog.Portal>
          <Dialog.Overlay className="fixed inset-0 z-[100] bg-black/60 backdrop-blur-sm" />
          <Dialog.Content className="yullo-app fixed left-1/2 top-1/2 z-[110] max-h-[90dvh] w-[calc(100%-32px)] max-w-sm -translate-x-1/2 -translate-y-1/2 overflow-y-auto rounded-2xl border border-[var(--border)] bg-[var(--surface)] p-6 text-[var(--text-primary)] shadow-2xl">
            <Dialog.Title className="break-words text-lg font-semibold">Delete “{target.name}”?</Dialog.Title>
            <Dialog.Description className="mb-5 mt-2 text-sm text-[var(--text-secondary)]">
              This permanently deletes the Space and its data. You can archive it to hide it from Home and keep its data.
            </Dialog.Description>
            {removal.isError && <p role="alert" className="mb-4 text-sm">
              {blocked ? <>Detach subspaces first. <Link className="underline" to={`/yullo/spaces/${target.id}#subspaces`}>Manage subspaces</Link></> : 'Couldn’t remove this Space. Please try again.'}
            </p>}
            <div className="grid gap-2 text-sm font-semibold">
              <Dialog.Close disabled={removal.isPending} className="min-h-11 rounded-xl bg-[var(--surface-soft)]">Cancel</Dialog.Close>
              <button disabled={removal.isPending} onClick={() => removal.mutate({ id: target.id, action: 'archive' })}
                className="flex min-h-11 items-center justify-center gap-2 rounded-xl border border-[var(--border)]">
                <Archive size={16} /> Archive Space
              </button>
              <button disabled={removal.isPending} onClick={() => removal.mutate({ id: target.id, action: 'delete' })}
                className="min-h-11 rounded-xl bg-red-700 text-white hover:bg-red-800 disabled:opacity-60">
                Delete permanently
              </button>
            </div>
          </Dialog.Content>
        </Dialog.Portal>}
      </Dialog.Root>
    </div>
  );
}
