import { publishedPhoto } from './PhotoQuestion'
import { AuraMessage as AuraMessageType, PublicSpace } from '../../../services/aura/types'

import { GalleryViewer } from './GalleryViewer'
import { ReaderBook } from './CollectionReader'

export function UserMessage({ message, space }: { message: AuraMessageType; space: PublicSpace }) {
  const selection = message.selection
  const key = selection?.sourceId
  const photo = key && publishedPhoto(space, key)
  const source = selection && space.readerResources?.find(file => file.id === selection.sourceId)
  const available = source && new URL(source.href, window.location.origin).searchParams.get('version') === String(selection?.version)
  return (
    <div className="chat-question flex justify-end w-full py-4">
      <div className="chat-bubble bg-[var(--presentation-accent-soft)] text-[var(--presentation-text)] px-5 py-3 rounded-2xl rounded-tr-sm max-w-[85%] shadow-sm">
        {photo ? <div className="relative mb-2 h-20 w-20">
          <img src={photo} alt="Selected photo" className="h-full w-full rounded-lg object-cover" />
          <GalleryViewer src={photo} title={selection?.title || 'Selected photo'} />
        </div> : key?.startsWith('image:') ? <p className="mb-1 text-xs">Selected photo</p> : selection && (available
          ? <ReaderBook files={[source]} owner={space.ownerPreview} attachmentPage={selection.page}
              label={`Open ${source.kind === 'pdf' ? 'PDF' : 'image'}, page ${selection.page}`} />
          : <p className="mb-2 text-xs">Attachment unavailable</p>)}
        {(space.presentationConfig?.chatStyle === 'profile' || space.presentationConfig?.chatStyle === 'profile2' || space.presentationConfig?.chatStyle === 'products') && <span className="profile-asked">You asked</span>}
        <p className="chat-question-text text-[15px] leading-relaxed" data-long={message.text.length > 140 || undefined}>{message.text}</p>
      </div>
    </div>
  )
}
