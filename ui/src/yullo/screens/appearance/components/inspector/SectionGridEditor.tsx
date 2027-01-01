import { useLayoutEffect, useRef, useState } from 'react'
import { ChevronDown, Layers, LayoutGrid, Plus } from 'lucide-react'
import type { AppearanceAsset, AppearanceSpaceSummary } from '../../../../api/appearance'
import { maxSheetAxis, type CustomSection, type SectionGrid, type SectionItem } from '../../presentation/schema'

interface Props {
  grid: SectionGrid
  items: SectionItem[]
  assets: AppearanceAsset[]
  pages: AppearanceSpaceSummary['sectionPages']
  sections: CustomSection[]
  selected: number
  select: (index: number) => void
  change: (grid: SectionGrid) => void
  uploading?: boolean
}

function columnName(index: number): string {
  const prefix = Math.floor(index / 26)
  return (prefix ? columnName(prefix - 1) : '') + String.fromCharCode(65 + index % 26)
}

function resizeTable(grid: SectionGrid | undefined, columns: number, rows: number): SectionGrid {
  const cells: SectionGrid['cells'] = {}
  if (grid) for (const [key, id] of Object.entries(grid.cells)) {
    const i = Number(key)
    cells[Math.floor(i / grid.columns) * columns + i % grid.columns] = id
  }
  return { columns, rows, cells }
}

const pickerColumns = 10
const pickerRows = 7

export function TableSizePicker({ grid, apply, cancel }: {
  grid?: SectionGrid
  apply: (grid: SectionGrid) => void
  cancel: () => void
}) {
  const [width, setWidth] = useState(String(grid?.columns ?? 3))
  const [height, setHeight] = useState(String(grid?.rows ?? 3))
  const [hover, setHover] = useState<number>()
  const panel = useRef<HTMLDivElement>(null)
  const bounds = Object.keys(grid?.cells ?? {}).reduce(([w, h], key) => {
    const columns = grid!.columns
    return [Math.max(w, Number(key) % columns + 1), Math.max(h, Math.floor(Number(key) / columns) + 1)]
  }, [1, 1])
  const cols = hover === undefined ? Number(width) : hover % pickerColumns + 1
  const rows = hover === undefined ? Number(height) : Math.floor(hover / pickerColumns) + 1
  const invalid = (x: number, y: number) => ![x, y].every(n => Number.isInteger(n) && n >= 1 && n <= maxSheetAxis)
    ? 'Enter whole numbers from 1 to ' + maxSheetAxis + '.'
    : x < bounds[0] || y < bounds[1] ? 'Your content needs at least ' + bounds[0] + ' columns × ' + bounds[1] + ' rows.' : ''
  const commit = (x: number, y: number) => {
    if (invalid(x, y)) return
    apply(resizeTable(grid, x, y))
  }
  useLayoutEffect(() => {
    panel.current?.scrollIntoView({ block: 'nearest' })
  }, [])
  return <div className="ysb-size" ref={panel} onKeyDown={event => {
    if (event.key === 'Escape') { event.preventDefault(); cancel() }
    if (event.key === 'Enter' && event.target instanceof HTMLInputElement) {
      event.preventDefault()
      commit(Number(width), Number(height))
    }
  }}>
    <div className="ysb-bar"><strong>{grid ? 'Resize table' : 'Insert table'}</strong>
      <output>{cols || '–'} × {rows || '–'}</output></div>
    <div className="ysb-size-map" role="group" aria-label="Select table size"
      style={{ gridTemplateColumns: 'repeat(' + pickerColumns + ',1fr)' }}
      onPointerDown={e => {
        if (e.isPrimary && e.button === 0) e.currentTarget.setPointerCapture(e.pointerId)
      }}
      onPointerLeave={() => setHover(undefined)} onPointerCancel={() => setHover(undefined)}
      onPointerMove={e => {
        const hit = e.currentTarget.ownerDocument.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-size]')
        if (hit && e.currentTarget.contains(hit)) setHover(Number(hit.dataset.size))
      }}
      onPointerUp={e => {
        if (!e.currentTarget.hasPointerCapture(e.pointerId)) return
        const hit = e.currentTarget.ownerDocument.elementFromPoint(e.clientX, e.clientY)?.closest<HTMLElement>('[data-size]')
        if (!hit || !e.currentTarget.contains(hit)) return
        const index = Number(hit.dataset.size)
        commit(index % pickerColumns + 1, Math.floor(index / pickerColumns) + 1)
      }}>
      {Array.from({ length: pickerColumns * pickerRows }, (_, i) => {
        const x = i % pickerColumns + 1
        const y = Math.floor(i / pickerColumns) + 1
        return <button type="button" key={i} data-size={i} data-lit={x <= cols && y <= rows || undefined}
          aria-label={x + ' columns by ' + y + ' rows'} aria-disabled={!!invalid(x, y)}
          tabIndex={-1} onPointerEnter={() => setHover(i)}
          onClick={event => { if (event.detail === 0) commit(x, y) }} />
      })}
    </div>
    <div className="ysb-size-fields">
      <label>Columns<input type="number" min={1} max={maxSheetAxis} value={width}
        onChange={e => { setHover(undefined); setWidth(e.target.value) }} /></label>
      <span>×</span>
      <label>Rows<input type="number" min={1} max={maxSheetAxis} value={height}
        onChange={e => { setHover(undefined); setHeight(e.target.value) }} /></label>
    </div>
    {invalid(cols, rows) && <p role="status">{invalid(cols, rows)}</p>}
    <div className="ysb-bar"><button type="button" onClick={cancel}>Cancel</button>
      <button type="button" className="ysb-primary" disabled={!!invalid(Number(width), Number(height))}
        onClick={() => commit(Number(width), Number(height))}>{grid ? 'Apply size' : 'Insert table'}</button></div>
  </div>
}

const rowHeight = 38
const headerHeight = 26
const headerWidth = 36
const range = (start: number, count: number, end: number) =>
  Array.from({ length: Math.min(count, Math.max(0, end - start)) }, (_, i) => start + i)

export function SectionGridEditor({ grid, items, assets, pages, sections, selected, select, change, uploading }: Props) {
  const { columns, rows, cells } = grid
  const [sizing, setSizing] = useState(false)
  const sheet = useRef<HTMLDivElement>(null)
  const [view, setView] = useState({ x: 0, y: 0, width: 300 })
  const drop = useRef<HTMLButtonElement | null>(null)
  const swapped = useRef(false)
  const colWidth = Math.max(78, (view.width - headerWidth) / columns)
  const col = selected % columns
  const row = Math.floor(selected / columns)
  const name = columnName(col) + (row + 1)
  const clearDrop = () => {
    drop.current?.removeAttribute('data-target')
    drop.current = null
  }
  const resize = (next: SectionGrid) => {
    const x = Math.min(col, next.columns - 1)
    const y = Math.min(row, next.rows - 1)
    select(y * next.columns + x)
    change(next)
    setSizing(false)
  }
  const add = (axis: 'columns' | 'rows') => {
    const width = columns + Number(axis === 'columns')
    const next = resizeTable(grid, width, rows + Number(axis === 'rows'))
    select(axis === 'columns' ? row * width + columns : rows * width + col)
    change(next)
  }
  const swap = (from: number, to: number) => {
    if (from === to || uploading || !cells[from]) return
    const next: SectionGrid['cells'] = { ...cells, [to]: cells[from] }
    if (cells[to]) next[from] = cells[to]
    else delete next[from]
    select(to)
    change({ ...grid, cells: next })
  }
  // Keep only the visible slice mounted, including on very wide tables.
  useLayoutEffect(() => {
    const node = sheet.current
    if (!node) return
    const measure = () => setView({ x: node.scrollLeft, y: node.scrollTop, width: node.clientWidth })
    const observer = new ResizeObserver(measure)
    observer.observe(node)
    measure()
    return () => observer.disconnect()
  }, [sizing])
  useLayoutEffect(() => {
    const node = sheet.current
    if (!node) return
    node.scrollLeft = Math.min(col * colWidth, Math.max(node.scrollLeft, (col + 1) * colWidth + headerWidth - node.clientWidth))
    node.scrollTop = Math.min(row * rowHeight, Math.max(node.scrollTop, (row + 1) * rowHeight + headerHeight - node.clientHeight))
  }, [col, row, colWidth, sizing, rows])
  const visibleCols = range(Math.max(0, Math.floor(view.x / colWidth) - 1), Math.ceil(view.width / colWidth) + 3, columns)
  const visibleRows = range(Math.max(0, Math.floor(view.y / rowHeight) - 1), 10, rows)
  const itemMap = new Map(items.map(entry => [entry.id, entry]))
  if (sizing) return <TableSizePicker grid={grid} cancel={() => setSizing(false)} apply={resize} />
  return <>
    <div className="ysb-sheet-tools">
      <button type="button" onClick={() => setSizing(true)} disabled={uploading} aria-label="Resize table">
        {columns} × {rows}<ChevronDown size={14} /></button>
      <button type="button" onClick={() => add('columns')} disabled={uploading || columns >= maxSheetAxis}><Plus size={14} />Column</button>
      <button type="button" onClick={() => add('rows')} disabled={uploading || rows >= maxSheetAxis}><Plus size={14} />Row</button>
    </div>
    <div ref={sheet} className="ysb-sheet" role="group" tabIndex={0} aria-label={'Table, cell ' + name}
      onScroll={event => {
        const node = event.currentTarget
        setView({ x: node.scrollLeft, y: node.scrollTop, width: node.clientWidth })
      }}
      onKeyDown={event => {
        const dx = Number(event.key === 'ArrowRight') - Number(event.key === 'ArrowLeft')
        const dy = Number(event.key === 'ArrowDown') - Number(event.key === 'ArrowUp')
        if ((!dx && !dy) || uploading) return
        event.preventDefault()
        if (col + dx < 0 || col + dx >= columns || row + dy < 0 || row + dy >= rows) return
        const to = selected + dy * columns + dx
        if (event.altKey) swap(selected, to)
        else select(to)
        sheet.current?.focus({ preventScroll: true })
      }}>
      <div style={{ width: headerWidth + columns * colWidth, height: headerHeight + rows * rowHeight }}>
        {visibleCols.map(x => <span key={x} data-active={x === col || undefined} style={{
          width: colWidth, left: headerWidth + x * colWidth, top: view.y, height: headerHeight,
        }}>{columnName(x)}</span>)}
        {visibleRows.map(y => <span key={y} data-active={y === row || undefined} style={{
          width: headerWidth, top: headerHeight + y * rowHeight, left: view.x, height: rowHeight,
        }}>{y + 1}</span>)}
        <span style={{ left: view.x, top: view.y, width: headerWidth, height: headerHeight, zIndex: 3 }} />
        {visibleRows.flatMap(y => visibleCols.map(x => {
          const i = y * columns + x
          const item = itemMap.get(cells[i])
          const image = item?.type === 'image' && assets.find(asset => asset.id === item.assetId)
          const label = item?.type === 'text' ? item.text || 'Text'
            : item?.type === 'subspace' ? pages?.find(p => p.id === item.spaceId)?.title || 'Subspace'
            : item?.type === 'collection' ? sections.find(section => section.id === item.sectionId)?.title || 'Collection'
            : item?.type === 'image' ? item.caption || 'Image' : ''
          return <button type="button" key={i} data-cell={i} data-filled={!!item || undefined} tabIndex={-1}
            style={{ top: headerHeight + y * rowHeight, left: headerWidth + x * colWidth, width: colWidth, height: rowHeight }}
            aria-label={columnName(x) + (y + 1) + ' · ' + (label.slice(0, 60) || 'Empty')} aria-pressed={i === selected}
            disabled={uploading} title={label || 'Add content'}
            onClick={event => {
              if (!swapped.current || event.detail === 0) select(i)
              swapped.current = false
            }}
            onPointerDown={event => {
              swapped.current = false
              if (item && event.isPrimary && event.button === 0) event.currentTarget.setPointerCapture(event.pointerId)
            }}
            onPointerMove={event => {
              const button = event.currentTarget
              if (!button.hasPointerCapture(event.pointerId)) return
              clearDrop()
              const over = button.ownerDocument.elementFromPoint(event.clientX, event.clientY)?.closest<HTMLButtonElement>('[data-cell]')
              if (over && over !== button && over.parentElement === button.parentElement) {
                drop.current = over
                over.dataset.target = 'true'
              }
            }}
            onPointerCancel={clearDrop} onLostPointerCapture={clearDrop}
            onPointerUp={() => {
              if (!drop.current) return
              const to = Number(drop.current.dataset.cell)
              clearDrop()
              swapped.current = true
              swap(i, to)
            }}>
            {image ? <img src={image.url} alt="" draggable={false} /> : item && <>
              {item.type === 'subspace' ? <Layers size={14} /> : item.type === 'collection' && <LayoutGrid size={14} />}
              <span>{label}</span>
            </>}
          </button>
        }))}
      </div>
    </div>
    <div className="ysb-bar"><strong>Cell {name}</strong><small>{items.length} filled · Drag to swap</small></div>
  </>
}
