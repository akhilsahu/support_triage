import { useEffect, useState } from 'react'
import { RefreshCw } from 'lucide-react'
import type { LoadReport, Metric, Report, VisitSession } from './report'
import './dashboard.css'
import LocationMap from './LocationMap'

const dateLabel = (time: number) => new Date(time).toISOString().slice(0,10)
const day = 86400000
const number = (value: number) => value.toLocaleString()
const duration = (seconds: number) => seconds < 60 ? seconds+'s' : Math.floor(seconds/60)+'m '+seconds%60+'s'
const groups = [
  ['cities','Cities'], ['sources','Referring domains'],
  ['devices','Devices'], ['browsers','Browsers'], ['systems','Operating systems'], ['journeys','Page transitions'],
] as const

const timestamp = (value: string) => new Date(value).toISOString().slice(0,19).replace('T',' ')

const countryNames = new Intl.DisplayNames(['en'], { type: 'region' })
function visitLocation(page: VisitSession['pages'][number]) {
  const country = page.country && /^[A-Z]{2}$/.test(page.country) ? countryNames.of(page.country) : null
  return [page.city, page.region, country].filter(Boolean).join(', ') || 'Unknown'
}

function SessionRow({session}: {session: VisitSession}) {
  const {signed_in, full_name, account_id, pages} = session
  const who = signed_in === null ? 'Not recorded' : !signed_in ? 'Anonymous'
    : full_name?.trim() || 'Signed in'
  return <details className="traffic-session">
    <summary>
      <span><b>{who}</b>{account_id && <small> · {account_id.slice(0,8)}</small>}</span>
      <time dateTime={session.started}>{timestamp(session.started)}</time>
      <span>{duration(session.elapsed)}</span>
      <span>{pages.length} {pages.length === 1 ? 'view' : 'views'}</span>
    </summary>
    {signed_in && <p>Signed in · Account {account_id || 'no longer available'}</p>}
    <p>Last seen {timestamp(session.last_seen)} UTC · {duration(pages.reduce((n,p)=>n+p.seconds,0))} visible</p>
    <p>{[pages[0].device, pages[0].browser, pages[0].platform].filter(Boolean).join(' · ')}</p>
    <div className="traffic-scroll"><table aria-label="Pages in this session">
      <thead><tr><th>Page</th><th>Opened (UTC)</th><th>Visible time</th><th>Approx. location</th><th>Masked IP</th></tr></thead>
      <tbody>{pages.map((page,i)=><tr key={i}>
        <td>{page.path === '/' ? 'Landing page (/)' : page.path}</td><td>{timestamp(page.opened)}</td><td>{duration(page.seconds)}</td>
        <td>{visitLocation(page)}</td><td>{page.network || 'Unavailable'}</td>
      </tr>)}</tbody>
    </table></div>
  </details>
}

function Breakdown({title, rows = []}: {title: string; rows?: Metric[]}) {
  return <section>
    <h2>{title}<small>{title==='Page transitions' ? 'Transitions' : 'Views'}</small></h2>
    {!rows.length && <p>No data for this period.</p>}
    {rows.map(row => <div className="traffic-bar" key={row.label}>
      <i style={{width: (100*row.views/rows[0].views)+'%'}} />
      <span>{row.label}</span>
      <b>{number(row.views)}</b>
    </div>)}
  </section>
}

export default function Dashboard({load}: {load: LoadReport}) {
  const now = Date.now()
  const today = dateLabel(now)
  const earliest = dateLabel(now-89*day)
  const [period, setPeriod] = useState(7)
  const [from, setFrom] = useState(dateLabel(now-6*day))
  const [to, setTo] = useState(today)
  const [refresh, setRefresh] = useState(0)
  const [report,setReport] = useState<Report>()
  const [error,setError] = useState(false)
  const [filter,setFilter] = useState('')
  const [limit,setLimit] = useState(12)
  const start = period ? dateLabel(now-(period-1)*day) : from
  const end = period ? today : to
  const [cursor, setCursor] = useState({range:'', page:1})
  const range = start + end
  const sessionPage = cursor.range === range ? cursor.page : 1
  const valid = start >= earliest && start <= end && end <= today
  useEffect(() => {
    setReport(undefined)
    setLimit(12)
    setError(false)
    if (!valid) return
    const controller = new AbortController()
    const {signal} = controller
    let timer: number
    async function read() {
      try {
        const data = await load(start,end,signal,sessionPage)
        if (!signal.aborted) { setReport(data); setError(false) }
      } catch { if (!signal.aborted) setError(true) }
      if (!signal.aborted && end === dateLabel(Date.now())) timer = window.setTimeout(read,60000)
    }
    void read()
    return () => { controller.abort(); window.clearTimeout(timer) }
  },[load,start,end,valid,refresh,sessionPage])

  const total = report?.total?.[0]
  const pages = (report?.pages || []).filter(r => r.label.includes(filter.trim().toLowerCase()))
  const days = new Map(report?.days?.map(r => [r.label,r.views]))
  const max = Math.max(1,...days.values())
  return <main className="traffic">
    <div className="traffic-head">
      <div><h1>Site analytics</h1><p>yullo.co · Excludes admin pages · UTC</p></div>
      <div className="traffic-range">
        <select aria-label="Date range" value={period} onChange={e=>setPeriod(Number(e.target.value))}>
          <option value={1}>Today</option><option value={7}>Last 7 days</option>
          <option value={30}>Last 30 days</option><option value={0}>Custom dates</option>
        </select>
        {!period && <>
          <input type="date" aria-label="From" min={earliest} max={today} value={from} onChange={e=>setFrom(e.target.value)} />
          <input type="date" aria-label="To" min={from} max={today} value={to} onChange={e=>setTo(e.target.value)} />
        </>}
        <button aria-label="Refresh analytics" onClick={()=>setRefresh(n=>n+1)}><RefreshCw size={15}/></button>
      </div>
    </div>
    {!valid ? <p role="alert">Choose a valid range within the last 90 days.</p>
      : error ? <p role="alert">Analytics unavailable. Try refreshing.</p>
      : !report ? <p role="status">Loading traffic…</p> : <>
      <section className="traffic-stats">
        <div>Page views<strong>{number(total?.views || 0)}</strong></div>
        <div>Unique tabs<strong>{number(total?.visitors || 0)}</strong></div>
        <div>Avg. visible time<strong>{total ? duration(total.seconds) : '—'}</strong></div>
        <div>Active · last 5 min<strong>{number(report.active)}</strong></div>
      </section>
      {report.channels?.length ? <section>
        <h2>Where visitors came from<small>First 30 minutes per tab</small></h2>
        <p>Each tab uses its first referrer in this date range. Apps can hide the referrer.</p>
        <div className="traffic-scroll"><table aria-label="Activity by first referring site">
          <thead><tr><th>Source</th><th>Tabs</th><th>Opened profile guides</th><th>Opened sign-in page</th><th>Signed in</th></tr></thead>
          <tbody>{report.channels.map(row => <tr key={row.label}>
            <td>{row.label}</td><td>{number(row.tabs)}</td><td>{number(row.guides)}</td>
            <td>{number(row.auth_pages)}</td><td>{number(row.logins)}</td>
          </tr>)}</tbody>
        </table></div>
        <p>Each column counts tabs independently. Signed in counts tabs that started signed out and later showed a signed-in visit. This includes returning users.</p>
      </section> : null}
      {report.sessions && <section aria-label="Visitor sessions">
        <h2>Visitor sessions<small>Start time (UTC) · Elapsed time · Page views</small></h2>
        <p>Grouped by tab within this date range. A new session starts after 30 minutes away or an account change.</p>
        {!report.sessions.length && <p>No sessions on this page.</p>}
        {report.sessions.map(session=><SessionRow key={session.started + session.account_id} session={session} />)}
        {(sessionPage > 1 || report.has_more_sessions) && <div className="traffic-head">
          <button disabled={sessionPage===1} onClick={()=>setCursor({range,page:sessionPage-1})}>Newer</button>
          <small>Page {sessionPage}</small>
          <button disabled={!report.has_more_sessions} onClick={()=>setCursor({range,page:sessionPage+1})}>Older</button>
        </div>}
      </section>}
      <LocationMap rows={report.countries} total={total?.views ?? 0} />
      {!total ? <section><h2>No page views yet</h2><p>Open a public Yullo page and refresh this report. Admin pages, local previews and visits with privacy signals enabled are excluded.</p></section> : <>
        {start !== end && <section>
          <h2>Daily page views<small>Peak {number(max)}</small></h2>
          <div className="traffic-chart">
            {Array.from({length:1+(Date.parse(end)-Date.parse(start))/day},(_,i)=>{
              const date = dateLabel(Date.parse(start)+i*day)
              const count = days.get(date) || 0
              return <span key={date} role="img" aria-label={date+' · '+count+' views'} title={date+' · '+count+' views'}
                style={{height: (100*count/max)+'%'}}/>
            })}
          </div>
          <div className="traffic-head"><small>{start}</small><small>{end}</small></div>
        </section>}
        <section>
          <div className="traffic-head"><h2>Pages</h2><input type="search" aria-label="Filter pages" placeholder="Filter pages…" value={filter} onChange={e=>{setFilter(e.target.value);setLimit(12)}}/></div>
          <div className="traffic-scroll"><table>
            <thead><tr><th>Path</th><th>Views</th><th>Unique tabs</th><th>Avg. time</th><th>Top city</th></tr></thead>
            <tbody>{pages.slice(0,limit).map(row=><tr key={row.label}><td>{row.label}</td><td>{number(row.views)}</td><td>{number(row.visitors)}</td><td>{duration(row.seconds)}</td><td>{row.city || '—'}</td></tr>)}</tbody>
          </table></div>
          {!pages.length && <p>No matching pages.</p>}
          {limit<pages.length && <button onClick={()=>setLimit(n=>n+25)}>Show more pages</button>}
        </section>
        <div className="traffic-grid">{groups.map(([key,title])=><Breakdown key={key} rows={report[key]} title={title}/>)}</div>
        <p>Unique tabs estimate visitors. Locations are approximate. Private Space pages are grouped. Transitions show consecutive pages within 30 minutes.</p>
      </>}
    </>}
  </main>
}
