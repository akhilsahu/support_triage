export type Metric = { label: string; views: number }
type Page = Metric & { visitors: number; seconds: number; city?: string | null }
export type Report = { active: number; total?: Page[]; pages?: Page[] } & Partial<Record<
  'days' | 'countries' | 'cities' | 'sources' | 'devices' | 'browsers' | 'systems' | 'journeys', Metric[]
>>
export type LoadReport = (start: string, end: string, signal: AbortSignal) => Promise<Report>
