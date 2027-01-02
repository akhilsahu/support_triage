import { useState, type FormEvent } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, ChevronUp, ImagePlus, Pencil, Plus, X } from 'lucide-react'
import type { AppearanceAsset } from '../../api/appearance'
import type { SpaceEntity } from '../../api/entities'
import { useCreateEntity, useSpaceEntities, useUpdateEntity } from '../../api/entityQueries'
import { safeUrl } from '../../components/generative-ui/shared/safeUrl'
import './product-manager.css'

type Props = {
  spaceId: string
  live: boolean
  assets: AppearanceAsset[]
  onUpload: (files: File[]) => Promise<AppearanceAsset[]>
  uploading?: boolean
  enabled: boolean
  show: () => void
}

function imageSource(value: string, assets: AppearanceAsset[]) {
  return assets.find(asset => asset.id === value)?.url || (value.startsWith('https://') ? safeUrl(value) : undefined)
}

export function ProductManager(props: Props) {
  const query = useSpaceEntities(props.spaceId)
  const [selected, select] = useState<SpaceEntity | 'new'>()
  const products = (query.data || []).filter(row => row.space_id === props.spaceId && row.entity_type === 'offering'
    && row.payload_json.kind === 'product' && row.is_active && row.review_status === 'owner_confirmed')
  return <section className="appearance-inspector-section ypm" aria-label="Manage products">
    {!props.enabled && <button className="ypm-action" type="button" onClick={props.show}>Show products on page</button>}
    {selected ? <ProductEditor {...props} item={selected === 'new' ? undefined : selected} close={() => select(undefined)} />
      : <>
        <div className="ypm-row"><h2>Products</h2><button className="ypm-action" type="button" onClick={() => select('new')}><Plus size={16}/> Add product</button></div>
        {query.isPending ? <p>Loading products…</p> : query.isError ? <button type="button" onClick={() => query.refetch()}>Retry loading products</button>
          : !products.length && <p>Add a photo and a link to the store where visitors can buy each item.</p>}
        {products.map(row => {
          const product = row.payload_json
          const src = imageSource(product.photos?.[0] || '', props.assets)
          return <button key={row.id} type="button" className="ypm-line" onClick={() => select(row)}>
            {src ? <img src={src} alt="" referrerPolicy="no-referrer" loading="lazy"/> : <ImagePlus size={22}/>}
            <span>{product.name}<small>{!src || !product.buy_url ? 'Needs a photo and link' : row.is_public ? product.category : 'Private'}</small></span>
            <Pencil size={15} />
          </button>
        })}
      </>}
  </section>
}

function ProductEditor({ spaceId, item, live, assets, uploading, onUpload, close }: Props & { item?: SpaceEntity; close: () => void }) {
  const cache = useQueryClient()
  const create = useCreateEntity(spaceId)
  const update = useUpdateEntity(spaceId)
  const [identity] = useState(() => crypto.randomUUID())
  const product = item?.payload_json
  const [photos, setPhotos] = useState<string[]>(product?.photos || [])
  const [url, setUrl] = useState('')
  const [error, setError] = useState('')
  const [listed, setListed] = useState(item?.is_public ?? !live)
  const busy = uploading || create.isPending || update.isPending
  async function upload(files: File[]) {
    if (!files.length) return
    if (files.length + photos.length > 8) return setError('Choose up to eight photos in total.')
    setError('')
    try {
      const added = await onUpload(files)
      setPhotos(current => [...current, ...added.map(asset => asset.id)])
      if (added.length !== files.length) setError('Some photos could not be uploaded. Check the file sizes and available storage.')
    } catch { setError('Could not upload photos. Try again.') }
  }
  function appendPhoto() {
    const src = safeUrl(url.trim())
    if (!src?.startsWith('https://')) return setError('Use a public HTTPS image link.')
    if (photos.includes(src)) return setError('That photo is already in the gallery.')
    setPhotos([...photos, src])
    setUrl('')
    setError('')
  }
  async function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (busy) return
    const form = new FormData(event.currentTarget)
    const field = (key: string) => String(form.get(key) ?? '').trim()
    if (!field('name') || !field('category')) return setError('Enter a product name and category.')
    if (url.trim()) return setError('Add the image link with + or clear it before saving.')
    if (!photos.length || photos.some(photo => !imageSource(photo, assets))) return setError('Select at least one available photo.')
    const buy = safeUrl(field('buy'))
    if (!buy?.startsWith('https://')) return setError('Enter a public HTTPS shopping link.')
    const price = field('price')
    if (price && !/^\d{1,10}(\.\d{1,2})?$/.test(price)) return setError('Enter a price with up to two decimal places.')
    if (price && !/^[a-z]{3}$/i.test(field('currency'))) return setError('Use a three-letter currency code.')
    const payload = {
      kind: 'product', name: field('name'), category: field('category'), description: field('description') || null,
      price_amount: price || null, currency: price ? field('currency').toUpperCase() : null,
      photos, buy_url: buy, link_kind: field('linkKind'),
    }
    const body = { schema_version: 3, payload_json: payload, is_public: listed }
    setError('')
    try {
      if (item) await update.mutateAsync({ entityId: item.id, patch: { ...body, expected_revision: item.revision } })
      else await create.mutateAsync({ ...body, identity_key: identity, entity_type: 'offering' })
    } catch (reason) {
      const status = (reason as { response?: {status?: number} }).response?.status
      if (status === 409) void cache.invalidateQueries({queryKey: ['yullo-entities', spaceId]})
      setError(status === 409 ? 'This product changed. Go back and reopen it.' : 'Could not save. Check your photos, link and price.')
      return
    }
    void cache.invalidateQueries({queryKey: ['yullo','appearance',spaceId]})
    void cache.invalidateQueries({queryKey: ['yullo','appearance-live-preview',spaceId]})
    close()
  }
  return <form onSubmit={save}>
    <fieldset disabled={busy}>
      <button type="button" onClick={close} className="ypm-back"><ArrowLeft size={16}/>{item ? 'Edit product' : 'New product'}</button>
      <label>Name<input name="name" defaultValue={product?.name} required maxLength={200} placeholder="Red racer jacket" /></label>
      <label>Category<input name="category" defaultValue={product?.category} required maxLength={100} placeholder="Outerwear" /></label>
      <div className="ypm-row"><b>Photos · {photos.length}/8</b><small>First photo is the cover</small></div>
      {photos.map((photo,i) => <div key={photo} className="ypm-line">
        <img src={imageSource(photo, assets)} alt={'Photo ' + (i+1)} referrerPolicy="no-referrer" />
        <span>{i ? 'Photo ' + (i+1) : 'Cover'}</span>
        {!!i && <button type="button" aria-label={'Move photo ' + (i+1) + ' earlier'} onClick={() => {
          const next = [...photos]
          next.splice(i,1)
          next.splice(i-1,0,photo)
          setPhotos(next)
        }}><ChevronUp size={16}/></button>}
        <button type="button" aria-label={'Remove photo ' + (i+1)} onClick={() => setPhotos(photos.filter(p => p !== photo))}><X size={16}/></button>
      </div>)}
      {photos.length < 8 && <>
        <label className="ypm-upload"><ImagePlus size={17}/>{uploading ? 'Uploading…' : 'Upload photos'}
          <input className="sr-only" type="file" multiple accept="image/png,image/jpeg,image/webp,image/gif" onChange={event => {
            void upload(Array.from(event.target.files || []))
            event.target.value = ''
          }}/></label>
        <details><summary>Use saved photos or an image link</summary>
          <div className="ypm-library">{assets.filter(a => a.sourceType !== 'extracted' && !photos.includes(a.id)).map(a =>
            <button key={a.id} type="button" onClick={() => setPhotos([...photos,a.id])}><img src={a.thumbnailUrl} alt={a.altText || a.filename}/></button>)}</div>
          <div className="ypm-row"><input type="url" placeholder="https://…/photo.jpg" aria-label="Image link" value={url} onChange={event => setUrl(event.target.value)} />
            <button type="button" className="ypm-action" aria-label="Add image link" onClick={appendPhoto}><Plus size={18}/></button></div>
        </details>
      </>}
      <label>Buy link<input name="buy" type="url" required maxLength={2083} defaultValue={product?.buy_url} placeholder="https://store.com/product" /></label>
      <label>Button<select name="linkKind" defaultValue={product?.link_kind || 'buy'}><option value="buy">Buy</option><option value="similar">Shop similar</option></select></label>
      <div className="ypm-row"><label>Price (optional)<input name="price" inputMode="decimal" defaultValue={product?.price_amount} placeholder="0.00"/></label>
        <label>Currency<input name="currency" defaultValue={product?.currency || 'INR'} maxLength={3} /></label></div>
      <label>Details (optional)<textarea name="description" defaultValue={product?.description} maxLength={4000} rows={3} /></label>
      <label className="ypm-toggle"><input type="checkbox" checked={listed} onChange={event => setListed(event.target.checked)} />Show on public page and in Aura</label>
      <p>{live ? 'Product changes apply immediately to the live Space.' : 'Products save separately. This Space stays private until you publish it.'}</p>
      {error && <p role="alert">{error}</p>}
      <div className="ypm-row"><button type="button" onClick={close}>Cancel</button><button type="submit" className="ypm-action">{busy ? 'Saving…' : 'Save product'}</button></div>
    </fieldset>
  </form>
}
