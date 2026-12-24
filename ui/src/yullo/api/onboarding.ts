import { yulloApiClient } from './client';

export interface SourceUseOptions {
  ingest: boolean; public_resource: boolean;
  image_mode?: 'text' | 'visual'; image_context?: string; image_caption?: string;
  collection_id?: string; collection_title?: string; image_order?: number; upload_id?: string;
}
export const DEFAULT_SOURCE_USE: SourceUseOptions = { ingest: true, public_resource: false };

export interface OnboardingProfileInputs {
  custom_handle?: boolean | null;
  handle: string;
  website: string;
  presence: '' | 'online' | 'physical' | 'both' | 'mobile';
}

export interface IdentityClaim {
  text: string;
  source_id: string;
  evidence_excerpt: string;
}

export interface CandidateMatch {
  title?: string;
  url?: string;
  snippet?: string;
  candidate_description?: string;
  candidate_category?: string;
}

export interface AboutSuggestionResponse {
  status: 'ready' | 'insufficient_context' | 'needs_clarification' | 'unavailable';
  description?: string;
  category?: string;
  claims?: IdentityClaim[];
  clarification?: string;
  candidate_match?: CandidateMatch;
  prompt_version?: string;
  input_fingerprint?: string;
  context_version?: number;
}

export interface SourceFact {
  id: string;
  source_item_id: string;
  source_version?: number | null;
  subject: string;
  label: string;
  value: string;
  note?: string | null;
  automatically_used?: boolean;
  review_status: 'extracted' | 'owner_confirmed' | 'source_authoritative' | 'rejected' | 'superseded';
  verified: boolean;
  source_page?: number | null;
  source_chunk_id?: string | null;
  source_locator: string;
  last_verified_at?: string | null;
}

export type SourceDeletionMode = 'purge' | 'retain_for_review';

export interface SourceDeletionImpact {
  source_id: string;
  source_title: string;
  source_version: number;
  facts: number;
  entities_source_only: number;
  entities_with_other_evidence: number;
  vector_chunks: number;
  stored_artifacts: number;
}

export interface KnowledgeCleanupFact {
  id: string;
  subject: string;
  label: string;
  value: string;
  note?: string | null;
  review_status: string;
}

export interface KnowledgeCleanupAlert {
  id: string;
  space_id: string;
  deleted_source_id: string;
  source_title: string;
  source_locator?: string | null;
  facts: KnowledgeCleanupFact[];
  entities: Array<{
    id: string;
    entity_type: string;
    title: string;
    review_status: string;
  }>;
  entity_count: number;
  status: 'pending' | 'resolved';
  revision: number;
  created_at: string;
}

export const yulloOnboardingApi = {
  getSourceCapabilities: async (): Promise<{ visual_images: boolean }> => {
    const { data } = await yulloApiClient.get('/onboarding/source-capabilities');
    return data;
  },
  getDraft: async () => {
    const res = await yulloApiClient.get('/onboarding/draft');
    return res.data;
  },

  resetDraft: async () => {
    const res = await yulloApiClient.delete('/onboarding/draft');
    return res.data;
  },
  
  createDraft: async (purpose: string, keepDraftId?: string) => {
    const res = await yulloApiClient.post('/onboarding/draft', { purpose, keep_draft_id: keepDraftId });
    return res.data;
  },

  updateDraft: async (data: { space_id?: string; name?: string; purpose?: string; handle?: string; description?: string; description_source?: string; category?: string; category_source?: string; profile_inputs?: OnboardingProfileInputs }) => {
    const res = await yulloApiClient.patch('/onboarding/draft', data);
    return res.data;
  },
  
  validateHandle: async (handle: string) => {
    const res = await yulloApiClient.post('/onboarding/validate-handle', { handle });
    return res.data;
  },
  
  reserveHandle: async (handle: string, spaceId?: string) => {
    const res = await yulloApiClient.post('/onboarding/reserve-handle', { handle, space_id: spaceId });
    return res.data;
  },
  
  addSourceUrl: async (url: string, sourceType: string = 'url', spaceId?: string, title?: string, background?: boolean, options?: SourceUseOptions) => {
    const res = await yulloApiClient.post('/onboarding/sources/url', { space_id: spaceId, url, source_type: sourceType, title, background, ...options });
    return res.data;
  },
  
  addSourceText: async (text: string, spaceId?: string, title?: string, options?: SourceUseOptions) => {
    const res = await yulloApiClient.post('/onboarding/sources/text', { space_id: spaceId, text, title, ...options });
    return res.data;
  },

  addSourceFile: async (file: File, spaceId?: string, options?: SourceUseOptions, replacing?: {id: string; version: number}) => {
    const formData = new FormData();
    if (replacing) {
      formData.append('replaces', replacing.id);
      formData.append('expected_version', String(replacing.version));
    }
    formData.append('file', file);
    if (options) { formData.append('ingest', String(options.ingest)); formData.append('public_resource', String(options.public_resource)); }
    for (const key of ['image_mode', 'image_context', 'image_caption', 'collection_id', 'collection_title', 'image_order', 'upload_id'] as const) {
      const value = options?.[key];
      if (value !== undefined) formData.append(key, String(value));
    }
    if (spaceId) {
      formData.append('space_id', spaceId);
    }
    const res = await yulloApiClient.post('/onboarding/sources/file', formData, {
      headers: {
        'Content-Type': 'multipart/form-data',
      },
    });
    return res.data;
  },
  
  getSourceDeletionImpact: async (sourceId: string): Promise<SourceDeletionImpact> => {
    const res = await yulloApiClient.get(`/onboarding/sources/${sourceId}/deletion-impact`);
    return res.data;
  },

  deleteSource: async (
    sourceId: string,
    derivedData: SourceDeletionMode = 'purge',
    expectedSourceVersion?: number,
  ) => {
    const res = await yulloApiClient.delete(`/onboarding/sources/${sourceId}`, {
      data: {
        derived_data: derivedData,
        expected_source_version: expectedSourceVersion,
      },
    });
    return res.data;
  },

  getKnowledgeCleanupAlerts: async (spaceId: string): Promise<KnowledgeCleanupAlert[]> => {
    const res = await yulloApiClient.get(`/spaces/${spaceId}/knowledge-cleanup-alerts`, {
      params: { status: 'pending' },
    });
    return res.data;
  },

  resolveKnowledgeCleanupAlert: async (
    spaceId: string,
    alertId: string,
    payload: {
      action: 'delete' | 'keep';
      fact_ids: string[];
      entity_ids: string[];
      expected_revision: number;
      acknowledge_unverified?: boolean;
    },
  ) => {
    const res = await yulloApiClient.post(
      `/spaces/${spaceId}/knowledge-cleanup-alerts/${alertId}/resolve`,
      payload,
    );
    return res.data;
  },

  updateSource: async (sourceId: string, payload: { is_confirmed: boolean }) => {
    const res = await yulloApiClient.patch(`/onboarding/sources/${sourceId}`, payload);
    return res.data;
  },

  getSpaceSources: async (spaceId: string) => {
    const res = await yulloApiClient.get(`/onboarding/spaces/${spaceId}/sources`);
    return res.data;
  },

  getSource: async (sourceId: string) => {
    const res = await yulloApiClient.get(`/onboarding/sources/${sourceId}`);
    return res.data;
  },

  getSourceContent: async (sourceId: string) => {
    const res = await yulloApiClient.get(`/onboarding/sources/${sourceId}/content`, { responseType: 'text' });
    return res.data;
  },
  
  generatePreview: async (regenerate: boolean) => {
    const res = await yulloApiClient.post('/onboarding/preview', { regenerate });
    return res.data;
  },
  
  launch: async (spaceId?: string): Promise<{ ok: boolean; space_id: string; handle: string; status: string; public_path: string }> => {
    const res = await yulloApiClient.post('/onboarding/launch', spaceId ? { space_id: spaceId } : undefined);
    return res.data;
  },

  generateSummary: async (params: { 
    spaceId?: string; 
    name?: string; 
    website?: string;
    purpose?: 'person' | 'creator' | 'business' | 'organization';
    category?: string;
    category_source?: 'owner' | 'aura' | null;
    presence?: 'online' | 'physical' | 'both' | 'mobile';
    description?: string;
    description_source?: 'owner' | 'aura' | null;
    sources?: any[]; 
    history?: Array<{ role: 'user' | 'assistant'; content: string }>; 
    user_message?: string;
  }): Promise<AboutSuggestionResponse> => {
    const res = await yulloApiClient.post('/onboarding/generate-summary', { 
      space_id: params.spaceId, 
      name: params.name, 
      website: params.website,
      purpose: params.purpose,
      category: params.category,
      category_source: params.category_source,
      presence: params.presence,
      description: params.description,
      description_source: params.description_source,
      sources: params.sources,
      history: params.history,
      user_message: params.user_message
    });
    return res.data;
  },

  retrySource: async (spaceId: string, sourceId: string) => {
    const res = await yulloApiClient.post(`/onboarding/spaces/${spaceId}/sources/${sourceId}/retry`);
    return res.data;
  },

  getSourceFacts: async (spaceId: string, sourceId: string): Promise<SourceFact[]> => {
    const res = await yulloApiClient.get(`/spaces/${spaceId}/sources/${sourceId}/facts`);
    return res.data;
  },

  reviewSourceFact: async (
    spaceId: string,
    sourceId: string,
    factId: string,
    reviewStatus: 'owner_confirmed' | 'rejected' | 'extracted',
    expectedStatus: string,
  ): Promise<SourceFact> => {
    const res = await yulloApiClient.patch(
      `/spaces/${spaceId}/sources/${sourceId}/facts/${factId}`,
      { review_status: reviewStatus, expected_status: expectedStatus },
    );
    return res.data;
  },

  streamSpaceSourcesUrl: (spaceId: string) => {
    return `${yulloApiClient.defaults.baseURL}/onboarding/spaces/${spaceId}/sources/stream`;
  }
};
