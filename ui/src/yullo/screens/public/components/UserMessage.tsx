import { AuraMessage as AuraMessageType, PublicSpace } from '../../../services/aura/types'

import { ReaderBook } from './CollectionReader'

export function UserMessage({ message, space }: { message: AuraMessageType; space: PublicSpace }) {
  const selection = message.selection
  const source = selection && space.readerResources?.find(file => file.id === selection.sourceId)
  const available = source && new URL(source.href, window.location.origin).searchParams.get('version') === String(selection?.version)
  return (
    <div className="flex justify-end w-full py-4">
      <div className="bg-[var(--presentation-accent-soft)] text-[var(--presentation-text)] px-5 py-3 rounded-2xl rounded-tr-sm max-w-[85%] shadow-sm">
        {selection && (available
          ? <ReaderBook files={[source]} owner={space.ownerPreview} attachmentPage={selection.page}
              label={`Open ${source.kind === 'pdf' ? 'PDF' : 'image'}, page ${selection.page}`} />
          : <p className="mb-2 text-xs">Attachment unavailable</p>)}
        <p className="text-[15px] leading-relaxed">{message.text}</p>
      </div>
    </div>
  )
}
