import { useState, type ReactNode } from 'react'
import cove from '../../../assets/landing/cove.webp'
import traveller from '../../../assets/landing/traveller.webp'
import { PresentationBackdrop } from '../../public/components/PublicNetworkBackground'
import { RecentPosts } from '../../public/components/RecentPosts'
import { UpcomingEvents } from '../../public/components/UpcomingEvents'
import { SubspaceCards } from '../../public/components/SubspaceCards'
import type { SpacePresentationConfig } from '../presentation/schema'
import { presentationThemeStyle } from '../presentation/themeTokens'

export type PreviewTarget = 'Chat' | 'Upcoming events' | 'Recent posts' | 'More to explore'

export function SampleCanvas({ config, children }: { config: SpacePresentationConfig; children: ReactNode }) {
  return (
    <div className="yullo-public relative h-full bg-[var(--presentation-canvas)] text-[var(--presentation-text)]"
      data-profile-chat={(config.chatStyle === 'profile' || config.chatStyle === 'profile2' || config.chatStyle === 'products') || undefined}
      data-showcase={config.chatStyle === 'showcase' || undefined} style={presentationThemeStyle(config)}>
      <PresentationBackdrop presentation={config} preview />
      <div className="relative z-10 h-full overflow-auto">{children}</div>
    </div>
  )
}

// Render isolated, non-interactive examples. No sample enters the editor draft or Aura.
export function SubspaceSample({ target, config }: { target: PreviewTarget; config: SpacePresentationConfig }) {
  const [date] = useState(() => {
    const day = new Date()
    day.setDate(day.getDate() + 7)
    day.setHours(16, 30, 0, 0)
    return day.toISOString()
  })
  return (
    <SampleCanvas config={config}>
      <div className="p-4">
        <p role="status" className="text-center text-sm font-medium">Example only · This won’t appear on your page.</p>
        <div className="flex flex-col" ref={node => { if (node) node.inert = true }}>
          {target === 'Upcoming events' && <UpcomingEvents onAsk={() => undefined} events={[
            { title: 'Golden hour photo walk', starts_at: date, location: { name: 'Cove Beach' }, url: '#sample-event', cover_url: cove },
          ]} />}
          {target === 'Recent posts' && <RecentPosts posts={[
            { id: 'sample', title: 'A weekend on the coast', url: '#sample-post', imageUrl: traveller, publishedAt: null,
              excerpt: 'Three quiet beaches and the little places we found along the way.' },
          ]} />}
          {target === 'More to explore' && <SubspaceCards cards={[
            { title: 'Coastal photo journal', label: 'Project', url: '#sample-project', imageUrl: cove },
            { title: 'Plan a photo trip', label: 'Service', url: '#sample-service', imageUrl: traveller },
          ]} />}
        </div>
      </div>
    </SampleCanvas>
  )
}
