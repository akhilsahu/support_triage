import React, { useRef, useState } from 'react';
import { motion, useReducedMotion } from 'framer-motion';
import { UserRound } from 'lucide-react';

export type PulseSpace = {
  id: string;
  name: string;
  status: 'draft' | 'live';
  auraStatus: 'ready' | 'learning' | 'attention' | 'disconnected';
  demandScore: number;
  signals: { demand: string; readiness: string; outcome: string };
  accentColor?: string;
  avatarUrl?: string;
  childCount?: number;
  spaceType?: string;
};

type YulloPulseProps = {
  spaces: PulseSpace[];
  selectedId: string | null;
  onSelect: (id: string | null) => void;
  userName: string;
  centerCaption?: string;
  className?: string;
};

const W = 600;
const H = 440;
const CX = W / 2;
const CY = H / 2;

const NODE_COLORS = [
  { background: '#2563EB', foreground: '#FFFFFF' },
  { background: '#7C3AED', foreground: '#FFFFFF' },
  { background: '#06B6D4', foreground: '#000000' },
  { background: '#10B981', foreground: '#000000' },
  { background: '#F97316', foreground: '#000000' },
  { background: '#EC4899', foreground: '#000000' },
];

function nodeColor(id: string) {
  const hash = Array.from(id).reduce((value, character) => Math.imul(value, 31) + character.charCodeAt(0) | 0, 0);
  return NODE_COLORS[(hash >>> 0) % NODE_COLORS.length];
}

function initials(name: string) {
  const words = name.trim().split(/\s+/).filter(Boolean);
  return (words.length > 1 ? words.slice(0, 2).map(word => word[0]).join('') : words[0]?.slice(0, 2) || '?').toUpperCase();
}

function statusLabel(space: PulseSpace) {
  if (space.status === 'draft') return 'Draft';
  if (space.auraStatus === 'attention') return 'Needs attention';
  if (space.auraStatus === 'learning') return 'Learning';
  if (space.auraStatus === 'disconnected') return 'Disconnected';
  return 'Live';
}

function position(index: number, count: number) {
  // Sparse networks need a balanced composition, rather than a vertical stick.
  const sparseAngles: Record<number, number[]> = {
    1: [-35], 2: [-150, 30], 3: [-150, -30, 90], 4: [-135, -45, 45, 135],
  };
  const degrees = sparseAngles[count]?.[index] ?? index / count * 360 - 90;
  const angle = degrees * Math.PI / 180;
  const rx = count > 8 ? 244 : 185;
  const ry = count > 8 ? 158 : 125;
  return { x: CX + Math.cos(angle) * rx, y: CY + Math.sin(angle) * ry, angle };
}

export const YulloPulse: React.FC<YulloPulseProps> = ({
  spaces, selectedId, onSelect, userName, centerCaption = 'Your account', className = '',
}) => {
  const reducedMotion = useReducedMotion();
  const [hoveredId, setHoveredId] = useState<string | null>(null);
  const [focusedId, setFocusedId] = useState<string | null>(null);
  const [failedImages, setFailedImages] = useState<Record<string, boolean>>({});
  const canvas = useRef<HTMLDivElement>(null);
  const drag = useRef<{ pointer: number; startX: number; startY: number; x: number; y: number } | null>(null);
  const moved = useRef(false);
  const [positions, setPositions] = useState<Record<string, { x: number; y: number }>>({});
  const sorted = [...spaces].sort((a, b) => {
    if (a.auraStatus === 'attention' && b.auraStatus !== 'attention') return -1;
    if (b.auraStatus === 'attention' && a.auraStatus !== 'attention') return 1;
    if (a.status === 'live' && b.status === 'live' && a.demandScore !== b.demandScore) return b.demandScore - a.demandScore;
    if (a.status === 'live' && b.status !== 'live') return -1;
    if (b.status === 'live' && a.status !== 'live') return 1;
    return a.id.localeCompare(b.id);
  });
  const visible = sorted.slice(0, 16);
  const dense = visible.length > 8;
  // A hierarchy parent can be selected while only its children are visible.
  const activeSelection = visible.some(space => space.id === selectedId) ? selectedId : null;
  const nodes = visible.map((space, index) => ({ ...space, ...position(index, visible.length), ...positions[space.id] }));
  const transition = { duration: reducedMotion ? 0 : 0.18, ease: [0.22, 1, 0.36, 1] as const };

  return <section aria-label="Your Spaces network" className={`relative isolate w-full bg-transparent font-[Instrument_Sans] ${className}`}>
    <div className="flex items-center justify-between gap-3 px-1 pt-4">
      <span className="text-xs font-semibold uppercase tracking-[0.08em] text-[var(--text-primary)]">Your network</span>
      <span className="text-xs text-[var(--text-secondary)]">{visible.length < spaces.length ? `${visible.length} of ${spaces.length}` : spaces.length} {spaces.length === 1 ? 'Space' : 'Spaces'}</span>
    </div>
    <div className="overflow-x-auto overscroll-x-contain">
      <div ref={canvas} className={`relative ${dense ? 'h-[550px] min-w-[720px]' : 'h-[440px] min-w-[400px] sm:h-[480px]'}`}
        onClick={event => { if (event.target === event.currentTarget && selectedId) onSelect(null); }}>
        <svg aria-hidden="true" viewBox={`0 0 ${W} ${H}`} preserveAspectRatio="none" className="pointer-events-none absolute inset-0 h-full w-full">
          {nodes.map(node => {
            const emphasized = node.id === activeSelection || node.id === hoveredId || node.id === focusedId;
            const path = `M ${CX} ${CY} L ${node.x} ${node.y}`;
            return <g key={node.id}>
              <motion.path d={path} fill="none" stroke={emphasized ? 'var(--text-primary)' : 'var(--text-muted)'}
                strokeWidth={emphasized || node.demandScore > 7 ? 1.7 : 1.1}
                initial={false} animate={{ opacity: activeSelection && !emphasized ? 0.25 : 0.7 }} transition={transition} />
            </g>;
          })}
        </svg>
        {nodes.map(node => {
          const selected = activeSelection === node.id;
          const emphasized = selected || hoveredId === node.id || focusedId === node.id;
          const label = statusLabel(node);
          const needsAttention = node.auraStatus === 'attention';
          const isDraft = node.status === 'draft';
          const { background: tone, foreground } = nodeColor(node.id);
          const type = node.spaceType ? node.spaceType.charAt(0).toUpperCase() + node.spaceType.slice(1) : 'Space';
          const children = node.childCount ? `${node.childCount} subspace${node.childCount === 1 ? '' : 's'}` : '';
          const image = node.avatarUrl && !failedImages[node.avatarUrl] ? node.avatarUrl : null;
          const size = 52 + Math.max(0, Math.min(8, node.demandScore));
          return <div key={node.id} className="absolute z-10 -translate-x-1/2 -translate-y-1/2"
            style={{ left: `${node.x / W * 100}%`, top: `${node.y / H * 100}%` }}>
            <motion.button type="button" aria-label={`${node.name}, ${label}, ${type}${children ? `, ${children}` : ''}, connected to ${userName}`}
              aria-pressed={selected} title={[node.name, label, children, node.signals.demand].filter(Boolean).join(' · ')}
              onFocus={() => setFocusedId(node.id)} onBlur={() => setFocusedId(null)}
              onPointerEnter={event => { if (event.pointerType === 'mouse') setHoveredId(node.id); }} onPointerLeave={() => setHoveredId(null)}
              onPointerDown={event => {
                if (!event.isPrimary || event.button !== 0) return;
                moved.current = false;
                drag.current = { pointer: event.pointerId, startX: event.clientX, startY: event.clientY, x: node.x, y: node.y };
                event.currentTarget.setPointerCapture(event.pointerId);
              }}
              onPointerMove={event => {
                const start = drag.current;
                const bounds = canvas.current?.getBoundingClientRect();
                if (!start || start.pointer !== event.pointerId || !bounds) return;
                const dx = event.clientX - start.startX;
                const dy = event.clientY - start.startY;
                if (!moved.current && Math.hypot(dx, dy) < 5) return;
                moved.current = true;
                const x = Math.max(55, Math.min(W - 55, start.x + dx * W / bounds.width));
                const y = Math.max(40, Math.min(H - 50, start.y + dy * H / bounds.height));
                setPositions(previous => ({ ...previous, [node.id]: { x, y } }));
              }}
              onLostPointerCapture={() => { drag.current = null; }}
              onClick={event => { if (!event.detail || !moved.current) onSelect(selected ? null : node.id); }}

              initial={false} animate={{ opacity: activeSelection && !emphasized ? 0.65 : 1 }} transition={transition}
              className="relative flex touch-none select-none cursor-grab active:cursor-grabbing items-center justify-center rounded-full border bg-[var(--surface)] text-[var(--text-primary)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[6px] focus-visible:outline-[var(--accent)]"
              style={{ width: size, height: size, borderColor: emphasized ? 'var(--text-primary)' : tone,
                borderWidth: selected ? 2 : 1, backgroundColor: tone, color: foreground,
                borderStyle: isDraft ? 'dashed' : 'solid' }}>
              {image ? <img draggable={false} src={image} alt="" width={36} height={36} loading="lazy" className="h-9 w-9 rounded-full bg-white p-1 object-contain"
                onError={() => setFailedImages(previous => ({ ...previous, [image]: true }))} />
                : <span className="font-[Satoshi] text-lg font-semibold tracking-tight">{initials(node.name)}</span>}
              <span aria-hidden="true" className="absolute -right-1 -top-1 h-3 w-3 rounded-full border-2 border-[var(--canvas)]"
                style={{ backgroundColor: isDraft ? 'var(--text-muted)' : needsAttention || node.auraStatus === 'learning' ? 'var(--attention)' : node.auraStatus === 'disconnected' ? 'var(--text-muted)' : 'var(--text-secondary)' }} />
              <span aria-hidden="true" className="pointer-events-none absolute left-1/2 top-full mt-1 w-[100px] -translate-x-1/2 text-center">
                <span className="block truncate font-[Satoshi] text-[13px] font-semibold leading-5 text-[var(--text-primary)]">{node.name}</span>
              </span>
            </motion.button>
          </div>;
        })}
        <div className="absolute z-20 -translate-x-1/2 -translate-y-1/2" style={{ left: '50%', top: '50%' }}>
          <motion.button type="button" onClick={() => onSelect(null)} aria-label={`${userName}, ${centerCaption}. Clear Space selection.`}
            initial={false} animate={{ opacity: activeSelection ? 0.9 : 1 }} transition={transition}
            className="relative flex h-[58px] w-[58px] items-center justify-center rounded-full border border-black bg-[var(--accent)] text-[var(--accent-on-solid)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--accent)]">
            <UserRound aria-hidden="true" size={23} strokeWidth={1.6} />
          </motion.button>
        </div>
        {!nodes.length && <p className="absolute bottom-6 left-6 right-6 text-center text-sm text-[var(--text-secondary)]">No connected subspaces yet.</p>}
      </div>
    </div>
  </section>;
};
