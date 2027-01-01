export type Metric = { label: string; views: number }
type Page = Metric & { visitors: number; seconds: number; city?: string | null }
export type VisitSession = {
  started: string; last_seen: string; elapsed: number
  signed_in: boolean | null; account_id: string | null; full_name: string | null
  pages: {
    path: string; opened: string; seconds: number
    country?: string | null; region?: string | null; city?: string | null; network?: string | null
    device?: string; browser?: string; platform?: string
  }[]
}
type Channel = { label: string; tabs: number; guides: number; auth_pages: number; logins: number }
export type Report = { channels?: Channel[]; sessions?: VisitSession[]; has_more_sessions?: boolean; active: number; total?: Page[]; pages?: Page[]; countries?: (Metric & { visitors?: number; city?: string | null })[] } & Partial<Record<
  'days' | 'cities' | 'sources' | 'devices' | 'browsers' | 'systems' | 'journeys', Metric[]
>>
export type LoadReport = (start: string, end: string, signal: AbortSignal, sessionPage: number) => Promise<Report>
