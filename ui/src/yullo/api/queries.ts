import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import { useYulloAppStore } from '../store/useYulloAppStore';
import { yulloApiClient } from './client';
import type { HomeSectionConfig, SpaceClassification } from '../home/types';

// ── Types matching backend YulloHomeResponse schema ─────────────────────────

export interface YulloAccountInfo {
  id: string;
  displayName: string;
  initials: string;
}

export interface YulloPreference {
  appTheme: string;
}

export interface YulloHomeSpace extends SpaceClassification {
  id: string;
  name: string;
  slug: string;
  description: string | null;
  logoUrl: string | null;
  lifecycle: string;
  auraStatus: 'draft' | 'learning' | 'updating' | 'live' | 'needs_review' | 'unavailable';
  conversationCount7d?: number;
  conversationCountToday: number;
  newConversationCount: number;
  attentionCount: number;
  lastActivityAt: string | null;
}

export interface YulloAttentionAction {
  kind: string;
  label: string;
  targetId?: string | null;
}

export interface YulloAttentionItem {
  id: string;
  spaceId: string;
  spaceName: string;
  kind: string;
  title: string;
  detail?: string | null;
  action: YulloAttentionAction;
  occurredAt: string;
}

export interface YulloActivityItem extends SpaceClassification {
  id: string;
  spaceId: string;
  spaceName: string;
  kind: string;
  label: string;
  occurredAt: string;
  isNew: boolean;
}

export interface YulloSuggestion {
  id: string;
  spaceId: string;
  spaceName: string;
  kind: string;
  reason: string;
  actionLabel: string;
}

export interface YulloHomeData {
  account: YulloAccountInfo;
  preference: YulloPreference;
  spaces: YulloHomeSpace[];
  attention: YulloAttentionItem[];
  recent: YulloActivityItem[];
  suggestion: YulloSuggestion | null;
  generatedAt: string;
}

// ── Query Hook ──────────────────────────────────────────────────────────────

export const useYulloHome = () => {
  const ownerId = useYulloAppStore(state => state.user?.id);
  return useQuery({
    queryKey: ['yullo-home', ownerId],
    enabled: !!ownerId,
    gcTime: 0,
    queryFn: async ({ signal }) => {
      const { data } = await yulloApiClient.get<YulloHomeData>('/home', {
        signal, headers: { 'X-Yullo-Chat-Account': ownerId },
      });
      if (data.account.id !== ownerId || useYulloAppStore.getState().user?.id !== ownerId) {
        throw new Error('Account changed');
      }
      return data;
    },
    // The query client is configured to refetchOnWindowFocus globally for Yullo,
    // which aligns with the Cache-Control: no-store strategy.
  });
};

export const useUpdateHomePreferences = () => {
  const queryClient = useQueryClient();

  return useMutation({
    mutationFn: async (payload: { sections?: Partial<HomeSectionConfig>[], resetToDefaults?: boolean }) => {
      const { data } = await yulloApiClient.patch<HomeSectionConfig[]>('/home/preferences', payload);
      return data;
    },
    onSettled: () => {
      queryClient.invalidateQueries({ queryKey: ['yullo-home'] });
    },
  });
};
