import { readerSelection } from '../../../public/components/CollectionReader'
import type { AppearanceAsset } from '../../../../api/appearance'
import type { PublicSpace } from '../../../../services/aura/types'
import type { SpacePresentationConfig } from '../../presentation/schema'

type Selection = SpacePresentationConfig['reader']

export function ReaderSettings({ value, resources, assets, onChange }: {
  value: Selection
  resources: NonNullable<PublicSpace['readerResources']>
  assets: AppearanceAsset[]
  onChange: (value: Selection) => void
}) {
  const choices = [...resources, ...assets.filter(asset => asset.sourceType !== 'extracted').map(asset => ({
    id: asset.id, kind: 'image', title: asset.altText || asset.filename,
  }))]
  const ids = value?.ids || []
  const setIds = (ids: string[]) => onChange({ ...value, openingPage: 1, label: value?.label || 'View collection', ids })
  return <div className="grid min-w-0 grid-cols-1 gap-3 text-sm">
    <label>Files to show
      <select className="block w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2 text-[var(--text-primary)] focus:border-[var(--accent)]" value={value == null ? 'auto' : 'custom'}
        onChange={e => onChange(e.target.value === 'auto' ? null : { label: 'View collection', ids: [] })}>
        <option value="auto">Automatic</option><option value="custom">Choose files</option>
      </select>
    </label>
    {value == null ? <p>Previews PDFs and photos from Knowledge. Visitors can only open files you share.</p> : <>
      <label>Button label<input className="block w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2 text-[var(--text-primary)] focus:border-[var(--accent)]" maxLength={80} value={value.label}
        onChange={e => onChange({ ...value, label: e.target.value })}
        onBlur={() => { if (!value.label.trim()) onChange({ ...value, label: 'View collection' }) }} /></label>
      {ids.length === 1 && choices.some(c => c.id === ids[0]) && <label className="flex items-center gap-2">
        <input type="checkbox" checked={value.featured ?? Boolean(readerSelection(resources, value).featured)} onChange={e => onChange({ ...value, featured: e.target.checked })} />
        Show at the top of the page
      </label>}
      {value.featured && ids.length === 1 && resources.some(r => r.id === ids[0] && r.kind === 'pdf') && <label>Opening page
        <input type="number" min={1} max={resources.find(r => r.id === ids[0])?.pageCount || 10000}
          value={value.openingPage || 1} onChange={e => {
            const page = Number(e.target.value)
            if (Number.isInteger(page) && page >= 1 && page <= Number(e.target.max)) onChange({ ...value, openingPage: page })
          }} />
      </label>}
      <label>Add a PDF or photos
        <select className="block w-full min-w-0 rounded-lg border border-[var(--border)] bg-[var(--surface)] p-2 text-[var(--text-primary)] focus:border-[var(--accent)]" value="" onChange={e => {
          const file = choices.find(item => item.id === e.target.value)
          if (file) setIds(file.kind === 'pdf' ? [file.id] : [...ids.filter(id => choices.some(c => c.id === id && c.kind === 'image')), file.id])
        }}>
          <option value="">Select a file…</option>
          {choices.filter(file => !ids.includes(file.id)).map(file => <option key={file.id} value={file.id}>{file.title}</option>)}
        </select>
      </label>
      <p>Use one PDF or an ordered set of photos. Choose files from Knowledge or photos from Appearance assets. An empty selection hides the reader.</p>
      {ids.map((id, i) => {
        const name = choices.find(c => c.id === id)?.title || 'Unavailable file'
        return <div key={id} className="flex items-center gap-2"><span className="min-w-0 flex-1 break-words">{i + 1}. {name}</span>
          {i > 0 && <button type="button" aria-label={`Move ${name} earlier`} onClick={() => {
            const next = [...ids]; [next[i - 1], next[i]] = [next[i], next[i - 1]]; setIds(next)
          }}>↑</button>}
          <button type="button" aria-label={`Remove ${name}`} onClick={() => setIds(ids.filter(key => key !== id))}>Remove</button>
        </div>
      })}
    </>}
  </div>
}
