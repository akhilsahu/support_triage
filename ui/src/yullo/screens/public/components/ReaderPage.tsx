import { createContext, useContext, useRef, useState } from 'react'
import type { PointerEvent } from 'react'
import type { ReaderSelection } from '../../../services/aura/types'

export const ReaderChat = createContext<{
  profile?: { handle: string; displayName: string; avatar?: string | null }
  busy: boolean
  preview?: boolean
  send: (question: string, selection: ReaderSelection) => void
} | null>(null)

type Box = [number, number, number, number]
type Drag = {id:number; x:number; y:number; left:number; top:number}
export function ReaderPage({ image, href, page, pdf, zoom, rotation, title, onError }: {
  image:string; href:string; page:number; pdf:boolean; zoom:number; rotation:number; title:string; onError:()=>void
}) {
  const view = useRef<HTMLDivElement>(null)
  const frame = useRef<HTMLDivElement>(null)
  const drag = useRef<Drag | null>(null)
  const chat = useContext(ReaderChat)
  const [select, setSelect] = useState(false)
  const [box, setBox] = useState<Box | null>(null)
  const [ratio, setRatio] = useState(1)
  const sideways = rotation === 90 || rotation === 270
  const aspectRatio = sideways ? 1 / ratio : ratio
  const [question, setQuestion] = useState('')
  const busy = chat?.busy ?? true
  const url = new URL(href, window.location.origin)
  const path = url.pathname.replace('/api/v1/yullo', '')
  const source = path.match(/^(\/spaces\/[\w-]+\/sources\/[\w-]+)\/pages\/\d+\/image$/)
    || path.match(/^(\/public\/spaces\/[\w-]+\/resources\/[\w-]+)$/)
  function point(x:number, y:number) {
    const rect = frame.current!.getBoundingClientRect()
    return [Math.max(0, Math.min(1,(x-rect.left)/rect.width)), Math.max(0,Math.min(1,(y-rect.top)/rect.height))]
  }
  function move(e:PointerEvent) {
    const d = drag.current
    if (!d || d.id !== e.pointerId || !view.current) return
    if (select) {
      const [x,y] = point(e.clientX,e.clientY)
      setBox([Math.min(d.x,x), Math.min(d.y,y), Math.max(d.x,x), Math.max(d.y,y)])
    } else view.current.scrollTo(d.left+d.x-e.clientX,d.top+d.y-e.clientY)
  }
  const validBox = box && box[2] - box[0] >= .002 && box[3] - box[1] >= .002
  function ask() {
    if (!chat || !source || !box || !validBox || busy || !question.trim()) return
    const sourceId = source[1].split('/').pop()!
    view.current?.closest('dialog')?.close()
    const [x, y, right, bottom] = box
    const original: Box = rotation === 90 ? [y, 1-right, bottom, 1-x]
      : rotation === 180 ? [1-right, 1-bottom, 1-x, 1-y]
      : rotation === 270 ? [1-bottom, x, 1-y, right] : box
    chat.send(question.trim(), { sourceId, title, box: original, rotation, page: pdf ? page : 1,
      version: Number(url.searchParams.get('version') || 1) })
  }
  return <>
    <div ref={view} tabIndex={0} aria-label="Document page" className="reader-viewport min-h-0 flex-1 overflow-auto overscroll-contain bg-black/10">
      <div ref={frame} className="relative select-none" style={{
        width: pdf ? `${zoom}%` : `min(${zoom}%, ${zoom * aspectRatio}cqh)`,
        aspectRatio, cursor: select ? 'crosshair' : zoom > 100 ? 'grab' : undefined,
        touchAction: select || zoom > 100 ? 'none' : 'auto',
      }}
        onPointerDown={e=>{
          if ((!select && zoom<=100)||busy||!e.isPrimary||e.button!==0) return
          const [x,y]=select?point(e.clientX,e.clientY):[e.clientX,e.clientY]
          drag.current={id:e.pointerId,x,y,left:view.current!.scrollLeft,top:view.current!.scrollTop}
          e.currentTarget.setPointerCapture(e.pointerId)
          if(select){setBox(null)}
        }} onPointerMove={move} onPointerUp={e=>{move(e);drag.current=null}} onLostPointerCapture={()=>{drag.current=null}}>
        <img src={image} draggable={false} alt={title} className="absolute block h-auto max-w-none origin-top-left" style={{
          width: sideways ? ratio*100+'%' : '100%', transform: `rotate(${rotation}deg)`,
          left: rotation === 90 || rotation === 180 ? '100%' : 0,
          top: rotation === 180 || rotation === 270 ? '100%' : 0,
        }} onLoad={e=>setRatio(e.currentTarget.naturalWidth/e.currentTarget.naturalHeight)} onError={onError}/>
        {select && box && <div className="pointer-events-none absolute border-2 border-blue-600 bg-blue-400/20" style={{left:box[0]*100+'%',top:box[1]*100+'%',width:(box[2]-box[0])*100+'%',height:(box[3]-box[1])*100+'%'}}/>}
      </div>
    </div>
    {source && chat && <div className="max-h-[32vh] overflow-auto px-3 text-sm">
      <button type="button" aria-pressed={select} disabled={busy} className="min-h-11 underline" onClick={()=>{setSelect(!select);setBox(null)}}>{select?'Cancel selection':'Select area'}</button>
      {select && <><p>Drag across the area you want to ask about.</p><div className="flex gap-2">
        <input aria-label="Question about selected area" className="min-w-0 flex-1 rounded border bg-transparent px-2" onKeyDown={e=>{if(e.key==='Enter'&&!e.nativeEvent.isComposing){e.preventDefault();ask()}}} maxLength={500} value={question} onChange={e=>setQuestion(e.target.value)} placeholder="Ask about this area" />
        <button type="button" onClick={ask} disabled={busy||!question.trim()||!validBox} className="min-h-11 px-2 disabled:opacity-40">Ask in chat</button>
      </div></>}
    </div>}
  </>
}
