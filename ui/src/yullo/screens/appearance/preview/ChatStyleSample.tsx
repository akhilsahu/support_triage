import jacket from '../../../assets/landing/jacket.webp'
import nia from '../../../assets/landing/nia.webp'
import type { AuraMessage, PublicSpace } from '../../../services/aura/types'
import { AuraComposer } from '../../public/components/AuraComposer'
import { MessageList } from '../../public/components/MessageList'
import type { SpacePresentationConfig } from '../presentation/schema'
import { SampleCanvas } from './SubspaceSample'

// Self-contained snapshots keep this example out of real chat history and entity lookups.
const messages: AuraMessage[] = [
  { id: 'question', role: 'user', text: 'Where’s the red jacket from?', status: 'complete', ui: [] },
  {
    id: 'answer', role: 'aura', text: 'It’s the Cherry Racer Jacket from Rue Nine. Here’s Nia’s link.', status: 'complete',
    ui: [{ type: 'portfolio', entity: {
      id: 'jacket', space_id: 'chat-example', entity_type: 'portfolio', title: 'Cherry Racer Jacket',
      payload_json: { media_urls: [jacket], project_url: '/#chat-example' },
    } }],
  },
]

export function ChatStyleSample({ config }: { config: SpacePresentationConfig }) {
  const showcase = config.chatStyle === 'showcase'
  const profile = (config.chatStyle === 'profile' || config.chatStyle === 'profile2' || config.chatStyle === 'products')
  const space: PublicSpace = {
    id: 'chat-example', handle: profile ? 'niakapoor' : 'chat-example',
    displayName: profile ? 'Nia Kapoor' : 'Nia’s outfits', description: profile ? 'Outfits & accessories' : '',
    avatarUrl: nia, presentationConfig: config, auraEnabled: false,
  }
  return (
    <SampleCanvas config={config}>
      <p role="status" className="sample-caption pt-3 text-center text-sm font-medium">Sample chat · Only you see this example.</p>
      <div ref={node => { if (node) node.inert = true }}>
        <MessageList space={space} cover={profile ? nia : jacket} messages={messages} isTyping={false} onRetry={() => undefined} />
        {(showcase || profile) && <div className="chat-dock px-4"><AuraComposer disabled onSend={() => undefined} /></div>}
      </div>
    </SampleCanvas>
  )
}
