import { yulloApiClient } from '../../api/client'

export type Kind = 'question' | 'answer' | 'reply'
export type Action = 'edit' | 'publish' | 'hide' | 'delete'
export type Post = {
  id: string
  kind: Kind
  body: string
  owner: boolean
  mine: boolean
  status: 'pending' | 'public' | 'hidden'
  revision: number
  up: number
  down: number
  vote: number
  children: Post[]
}
export type Settings = { enabled: boolean; ranking: 'owner' | 'likes'; revision: number }
export type Feed = Settings & { owner: boolean; items: Post[]; more: boolean }
export interface QAProvider {
  key: string
  load: (manage: boolean, offset: number, search: string, signal: AbortSignal) => Promise<Feed>
  configure: (settings: Settings) => Promise<void>
  create: (post: { id: string; kind: Kind; parent?: string; body: string }) => Promise<void>
  vote: (id: string, value: number) => Promise<void>
  change: (post: Post, action: Action, body?: string) => Promise<void>
}

export function spaceBoard(spaceId: string, account: string | undefined, view: 'owner' | 'settings' | 'public' | 'preview'): QAProvider {
  const url = '/spaces/' + spaceId + '/qa'
  const headers = { 'X-Yullo-Chat-Account': account || 'guest' }
  return {
    key: 'space',
    async load(manage, offset, search, signal) {
      return (await yulloApiClient.get<Feed>(url, { headers, signal, params: { preview: view === 'preview', settings_only: view === 'settings', manage, offset, search } })).data
    },
    async configure(settings) { await yulloApiClient.put(url + '/settings', settings, { headers }) },
    async create(post) { await yulloApiClient.post(url, post, { headers }) },
    async vote(id, value) { await yulloApiClient.put(url + '/' + id + '/vote', { value }, { headers }) },
    async change(post, action, body) {
      await yulloApiClient.patch(url + '/' + post.id, { revision: post.revision, action, body }, { headers })
    },
  }
}
