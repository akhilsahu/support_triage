import { useRef, useState } from 'react';
import type { KeyboardEvent, PointerEvent } from 'react';

const PREVIEW = 224;
const OUTPUT = 512;

export function LogoCrop({ image, onApply, onCancel, disabled }: {
  image: HTMLImageElement;
  onApply: (value: string) => void;
  onCancel: () => void;
  disabled: boolean;
}) {
  const [zoom, setZoom] = useState(1);
  const [position, setPosition] = useState({ x: 0, y: 0 });
  const [error, setError] = useState('');
  const drag = useRef<{ id: number; x: number; y: number; start: typeof position } | null>(null);

  function frame(scale: number, point: typeof position) {
    const ratio = PREVIEW / Math.min(image.naturalWidth, image.naturalHeight) * scale;
    const width = image.naturalWidth * ratio;
    const height = image.naturalHeight * ratio;
    const limit = (offset: number, size: number) => {
      const edge = Math.max(0, (size - PREVIEW) / 2);
      return Math.max(-edge, Math.min(edge, offset));
    };
    return { width, height, x: limit(point.x, width), y: limit(point.y, height) };
  }

  const crop = frame(zoom, position);
  function move(event: PointerEvent<HTMLDivElement>) {
    const active = drag.current;
    if (!active || active.id !== event.pointerId) return;
    setPosition(frame(zoom, {
      x: active.start.x + event.clientX - active.x,
      y: active.start.y + event.clientY - active.y,
    }));
  }

  function nudge(event: KeyboardEvent<HTMLDivElement>) {
    const step = event.shiftKey ? 16 : 4;
    const deltas: Record<string, [number, number]> = {
      ArrowLeft: [-step, 0], ArrowRight: [step, 0], ArrowUp: [0, -step], ArrowDown: [0, step],
    };
    const delta = deltas[event.key];
    if (!delta || disabled) return;
    event.preventDefault();
    setPosition(current => frame(zoom, { x: current.x + delta[0], y: current.y + delta[1] }));
  }

  function apply() {
    try {
      const canvas = document.createElement('canvas');
      canvas.width = canvas.height = OUTPUT;
      const context = canvas.getContext('2d');
      if (!context) throw new Error();
      const scale = OUTPUT / PREVIEW;
      context.drawImage(image,
        ((PREVIEW - crop.width) / 2 + crop.x) * scale,
        ((PREVIEW - crop.height) / 2 + crop.y) * scale,
        crop.width * scale, crop.height * scale);
      onApply(canvas.toDataURL('image/png'));
    } catch {
      setError('Could not crop this image. Use the original or choose another file.');
    }
  }

  return <div className="space-y-3 rounded-xl border border-[var(--border)] p-3">
    <p className="text-sm font-semibold">Position your logo</p>
    <p className="text-xs text-[var(--text-secondary)]">Drag to center the image. Use the arrow keys for small adjustments.</p>
    <div role="group" aria-label="Logo crop preview" tabIndex={0}
      className="relative mx-auto touch-none select-none overflow-hidden rounded-full border border-[var(--border)] bg-[var(--surface-soft)] outline-offset-4 focus-visible:outline cursor-grab active:cursor-grabbing"
      style={{ width: PREVIEW, height: PREVIEW, borderWidth: 0, boxShadow: '0 0 0 1px var(--border)' }}
      onKeyDown={nudge}
      onPointerDown={event => {
        if (disabled || drag.current || event.button !== 0) return;
        drag.current = { id: event.pointerId, x: event.clientX, y: event.clientY, start: crop };
        event.currentTarget.setPointerCapture(event.pointerId);
      }}
      onPointerMove={move}
      onLostPointerCapture={() => { drag.current = null; }}>
      <img src={image.src} alt="" draggable={false} className="pointer-events-none absolute max-w-none"
        style={{ width: crop.width, height: crop.height, left: (PREVIEW - crop.width) / 2 + crop.x, top: (PREVIEW - crop.height) / 2 + crop.y }} />
    </div>
    <label className="block text-sm">Zoom
      <input type="range" min={1} max={3} step={0.05} value={zoom} disabled={disabled} className="block w-full accent-[var(--accent)]"
        onChange={event => {
          const scale = Number(event.target.value);
          setZoom(scale);
          setPosition(frame(scale, { x: crop.x * scale / zoom, y: crop.y * scale / zoom }));
        }} />
    </label>
    <div className="flex flex-wrap items-center justify-end gap-3 text-sm">
      <button type="button" disabled={disabled} onClick={onCancel}>Cancel crop</button>
      <button type="button" disabled={disabled} onClick={() => onApply(image.src)}>Use original</button>
      <button type="button" disabled={disabled} onClick={apply}
        className="rounded-lg bg-[var(--accent-solid)] px-3 py-2 font-semibold text-[var(--accent-on-solid)]">Apply crop</button>
    </div>
    {error && <p role="alert" className="text-xs text-[var(--critical)]">{error}</p>}
  </div>;
}
