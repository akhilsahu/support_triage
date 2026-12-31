import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowDown, ArrowRight, ArrowUpRight, ChevronDown, FileCheck2, FileWarning,
  List, MessageCircle, Orbit, Plus, Search,
} from 'lucide-react';
import { spaceBranch, spacePath, useSpaceHierarchy } from '../api/spaces';
import { CopyProfileLink } from '../components/CopyProfileLink';
import { SpaceList } from '../components/home/SpaceList';
import { SpaceNetwork } from '../components/home/SpaceNetwork';
import { ForYou } from '../components/home/ForYou';
import { QuickInsight } from '../components/home/QuickInsight';
import InYourOrbit from '../components/home/InYourOrbit';
import { initials, nodeColor, stampShape } from '../home/spaceAvatar';
import { getBaseDomain } from '../config';
import type { AttentionItem, HomeData, HomeSectionId, HomeSpace } from '../home/types';
import bell from '../assets/home/bell.svg';
import world from '../assets/home/world.svg';
import '../styles/home2.css';

const activityDate = new Intl.DateTimeFormat(undefined, { month: 'short', day: 'numeric' });
const conversations = (id: string) => `/yullo/spaces/${id}/conversations?view=visitors`;
const chatLabel = (count: number) => `${count} ${count === 1 ? 'chat' : 'chats'}`;
const auraLabel = {
  attention: 'Needs review', disconnected: 'Aura unavailable', learning: 'Aura is learning', ready: 'Aura is ready',
};

type Home2Props = {
  data: HomeData;
  accountName: string;
  sections: Set<HomeSectionId>;
};

function Welcome({ spaces, accountName, issues }: { spaces: HomeSpace[]; accountName: string; issues: number }) {
  const first = accountName.split(/\s+/)[0];
  const personal = first.length <= 16 && !accountName.includes('@') && !/^(you|user|owner)$/i.test(first);
  const live = spaces.filter(space => space.status === 'live').length;
  const drafts = spaces.length - live;
  const chats = spaces.every(space => space.conversationCount7d != null)
    ? spaces.reduce((sum, space) => sum + (space.conversationCount7d ?? 0), 0) : null;
  return (
    <section className="yh2-welcome">
      <div>
        <h1>{personal ? 'Hey, ' : 'Welcome '}<span>{personal ? first : 'back'}!
          <svg aria-hidden="true" viewBox="0 0 204 14" fill="currentColor">
            <path d="M2 11C45 1 151-5 200 7c6 2 3 7-2 6C146 6 62 6 4 14c-4 0-5-2-2-3Z" />
          </svg>
        </span></h1>
        {spaces.length ? <p className="yh2-summary">
          <span>{live} live {live === 1 ? 'Space' : 'Spaces'}</span>
          {drafts > 0 && <span>{drafts} {drafts === 1 ? 'draft' : 'drafts'}</span>}
          {chats != null && <span>{chatLabel(chats)} in the last 7 days</span>}
        </p> : <p>Create a Space for your work, ideas or community. Give people one link to explore it all.</p>}
        <div className="yh2-actions">
          <Link className="yh2-create" to="/yullo/spaces/new" state={{ startFresh: true }}>
            <Plus size={19} aria-hidden="true" />{spaces.length ? 'Create Space' : 'Create your first Space'}
          </Link>
          <Link className={issues ? 'yh2-explore' : undefined} to="/yullo/explore">Explore <ArrowUpRight size={17} aria-hidden="true" /></Link>
          {issues > 0 && <a href="#attention" className="yh2-jump">{issues} to review <ArrowDown size={15} aria-hidden="true" /></a>}
        </div>
      </div>
      <img src={world} alt="" width="432" height="240" draggable={false} />
    </section>
  );
}

// Keep a Space recognizable in both the directory and the activity timeline.
function SpaceStamp({ id, name, avatarUrl, category, purpose }: Pick<HomeSpace, 'id' | 'name' | 'avatarUrl' | 'category' | 'purpose'>) {
  const [failedLogo, setFailedLogo] = useState<string>();
  const savedCategory = category?.trim();
  const fallback = purpose?.trim();
  const label = savedCategory || (fallback && `${fallback[0].toUpperCase()}${fallback.slice(1)} · No category set`);
  const shape = stampShape(savedCategory || fallback || '');
  return <span className="yh2-stamp" title={label || undefined}>
    <svg viewBox="0 0 64 64" strokeLinejoin="round" style={{ color: nodeColor(id).background }} aria-hidden="true">
      <path d={shape} stroke="white" strokeWidth="5" />
      <path d={shape} stroke="#101014" strokeWidth="2.2" />
    </svg>
    {avatarUrl && avatarUrl !== failedLogo
      ? <img src={avatarUrl} onError={() => setFailedLogo(avatarUrl)} loading="lazy" draggable={false} alt="" />
      : <b aria-hidden="true">{initials(name)}</b>}
    {label && <span className="sr-only">{label}</span>}
  </span>;
}

function SpaceSummary({ space, publicPath }: { space: HomeSpace; publicPath?: string }) {
  const edit = `/yullo/spaces/${space.id}`;
  const draft = space.status === 'draft';
  const count = space.conversationCount7d;
  const url = publicPath ? new URL('/' + publicPath, window.location.origin).href : null;
  const label = draft ? 'Draft' : space.auraStatus === 'ready' ? 'Live' : auraLabel[space.auraStatus];
  return (
    <div className="yh2-row">
      <Link to={edit} className="yh2-space" draggable={false}>
        <SpaceStamp {...space} />
        <h3>{space.name}</h3>
        {space.description && <span className="yh2-description">{space.description}</span>}
      </Link>
      <div className="yh2-address">
        {url ? <>
          <a href={url} target="_blank" rel="noopener noreferrer" draggable={false}>
            <span>{getBaseDomain()}/{publicPath}</span><ArrowUpRight aria-hidden="true" size={14} />
          </a>
          <CopyProfileLink key={url} compact spaceId={space.id} url={url} />
        </> : <Link to={edit} draggable={false}>{draft ? 'Continue setup' : 'Open Space'} <ArrowRight size={14} aria-hidden="true" /></Link>}
      </div>
      <div className="yh2-status">
        <span data-status={draft ? 'draft' : space.auraStatus}>{label}</span>
        {!draft && count != null && <Link to={conversations(space.id)} draggable={false}
          aria-label={`${space.name}, ${chatLabel(count)} in the last 7 days`} title="Visitor chats in the last 7 days">
          <MessageCircle size={14} aria-hidden="true" />{chatLabel(count)}
        </Link>}
      </div>
    </div>
  );
}

function SpaceDirectory({ spaces }: { spaces: HomeSpace[] }) {
  const [query, setQuery] = useState('');
  const [filter, setFilter] = useState('all');
  const hierarchy = useSpaceHierarchy();
  const term = query.trim().toLowerCase();
  const matches = spaces.filter(space =>
    (filter === 'all' || space.status === filter || (filter === 'review' && space.auraStatus === 'attention')) &&
    [space.name, space.handle].some(text => text.toLowerCase().includes(term)));
  return (
    <>
      <div className="yh2-controls">
        <label className="yh2-search">
          <Search size={18} aria-hidden="true" />
          <input type="search" aria-label="Search Spaces by name or handle" value={query}
            onChange={event => setQuery(event.target.value)} placeholder="Search Spaces" />
        </label>
        <label className="yh2-filter">
          <select aria-label="Filter Spaces by status" value={filter} onChange={event => setFilter(event.target.value)}>
            <option value="all">All Spaces</option>
            <option value="live">Live</option>
            <option value="draft">Drafts</option>
            <option value="review">Needs review</option>
          </select>
          <ChevronDown size={16} aria-hidden="true" />
        </label>
      </div>
      <div className="yh2-rows">
        <span role="status" className="sr-only">{matches.length} {matches.length === 1 ? 'Space' : 'Spaces'}</span>
        <SpaceList spaces={matches} renderSpace={space => {
          const branch = spaceBranch(hierarchy.data ?? [], space.id);
          const canShare = space.status === 'live' && !hierarchy.isError && branch.length > 0 && !branch[0].parent_space_id &&
            branch.every(node => node.active && node.status === 'live');
          return <SpaceSummary space={space} publicPath={canShare ? spacePath(branch) : undefined} />;
        }} />
        {!matches.length && <div className="yh2-missing">
          <p>No Spaces match these filters.</p>
          <button type="button" onClick={() => { setFilter('all'); setQuery(''); }}>Clear filters</button>
        </div>}
      </div>
      {matches.some(space => space.status === 'live' && space.conversationCount7d != null) &&
        <p className="yh2-note">Chats in the last 7 days include anonymous sessions. Your own signed-in chats are excluded.</p>}
    </>
  );
}

function Attention({ items }: { items: AttentionItem[] }) {
  const [expanded, setExpanded] = useState(false);
  return (
    <section className="yh2-review" id="attention" tabIndex={-1}>
      <div className="yh2-review-title">
        <h2>Needs attention <span>{items.length}</span></h2>
        <img src={bell} alt="" width="104" height="88" draggable={false} />
      </div>
      <div className="yh2-panel">
        <ul>{(expanded ? items : items.slice(0, 3)).map(item => {
          const failed = item.actionKind === 'retry_source';
          const Icon = failed ? FileWarning : FileCheck2;
          const facts = item.title.match(/^(\d+) extracted facts need review$/)?.[1];
          const count = facts && facts.length <= 3 ? facts : null;
          const title = facts ? `${facts === '1' ? 'fact' : 'facts'} to review` :
            item.title.replace(/^(\d+) sources failed ingestion$/, (_, n) => `${n} ${n === '1' ? 'source' : 'sources'} failed to load`);
          const href = item.actionHref?.startsWith('/yullo/spaces/') ? item.actionHref :
            `/yullo/spaces/${item.spaceId}${failed ? '/aura-knowledge' : ''}`;
          return <li key={item.id}>
            <Link to={href} className="yh2-task">
              <span className="yh2-file" aria-hidden="true">{count ?? <Icon size={19} />}</span>
              <span className="yh2-task-copy"><strong>{item.spaceName}</strong>
                <span>{facts && <span className={count ? 'sr-only' : undefined}>{facts} </span>}{title}</span>
              </span>
              <span className="sr-only">{item.actionLabel}</span><ArrowRight size={17} aria-hidden="true" />
            </Link>
          </li>;
        })}</ul>
        {items.length > 3 && <button type="button" className="yh2-all" aria-expanded={expanded}
          onClick={() => setExpanded(value => !value)}>
          {expanded ? 'Show fewer' : `Show all ${items.length}`}<ChevronDown size={16} aria-hidden="true" />
        </button>}
      </div>
    </section>
  );
}

function Updates({ data, sections }: Pick<Home2Props, 'data' | 'sections'>) {
  const { attention, suggestion, happening, forYou, quickInsight, pattern } = data;
  // A pending review takes precedence over setup advice for the same knowledge page.
  const pendingReview = suggestion && sections.has('attention') && attention.some(item =>
    item.spaceId === suggestion.spaceId && item.actionHref === suggestion.actionHref);
  return (
    <aside className="yh2-updates" aria-label="Space updates">
      {sections.has('attention') && attention.length > 0 && <Attention items={attention} />}
      {sections.has('recent') && <section className="yh2-activity">
        <div className="yh2-title">
          <h2>Recent activity</h2>
          <Link to="?view=activity">View all <ArrowRight size={15} aria-hidden="true" /></Link>
        </div>
        {happening.length > 0 ? <ol className="yh2-recent">
          {happening.slice(0, 4).map(item => <li key={item.id}>
            {item.spaceId && item.spaceName
              ? <SpaceStamp id={item.spaceId} name={item.spaceName} category={item.category} purpose={item.purpose}
                  avatarUrl={data.spaces.find(space => space.id === item.spaceId)?.avatarUrl} />
              : <span className="yh2-stamp" aria-hidden="true"><Orbit size={20} /></span>}
            <div>
              {item.spaceId && item.spaceName && <Link to={`/yullo/spaces/${item.spaceId}`}>{item.spaceName}</Link>}
              <p>{item.title}</p>
            </div>
            <time dateTime={item.timestamp} title={new Date(item.timestamp).toLocaleString()}>{activityDate.format(new Date(item.timestamp))}</time>
          </li>)}
        </ol> : <p className="yh2-muted">New conversations and Space updates will show up here.</p>}
      </section>}
      {sections.has('suggestion') && suggestion && !pendingReview && <section className="yh2-tip">
        <h2>{suggestion.context}</h2>
        <p>{suggestion.text}</p>
        <Link to={suggestion.actionHref.startsWith('/yullo/spaces/') ? suggestion.actionHref : `/yullo/spaces/${suggestion.spaceId}`}>
          {suggestion.actionLabel}<ArrowRight size={16} aria-hidden="true" />
        </Link>
      </section>}
      {sections.has('forYou') && forYou.length > 0 && <ForYou items={forYou} />}
      {sections.has('quickInsight') && quickInsight && <QuickInsight data={quickInsight} />}
      {sections.has('pattern') && pattern && <section className="yh2-tip">
        <h2>{pattern.spaceName}</h2>
        <p>{pattern.title}</p>
        <Link to={conversations(pattern.spaceId)}>View conversations <ArrowRight size={16} aria-hidden="true" /></Link>
      </section>}
    </aside>
  );
}

export function YulloHome2({ data, accountName, sections }: Home2Props) {
  const [params, setParams] = useSearchParams();
  const { spaces, orbit } = data;
  const canList = sections.has('spaces');
  const canMap = sections.has('pulse');
  const showNetwork = canMap && (!canList || params.get('view') === 'network' || params.has('networkSpace'));
  const [selectedId, select] = useState(params.get('networkSpace'));
  const selected = spaces.find(space => space.id === selectedId);
  useEffect(() => { select(params.get('networkSpace')); }, [params]);

  function switchView(network: boolean) {
    const next = new URLSearchParams(params);
    next.delete('networkSpace');
    if (network) next.set('view', 'network');
    else next.delete('view');
    select(null);
    setParams(next, { preventScrollReset: true });
  }

  return (
    <div className="yh2">
      <Welcome accountName={accountName} spaces={spaces} issues={sections.has('attention') ? data.attention.length : 0} />
      {spaces.length > 0 && <>
        <div className="yh2-columns" data-network={showNetwork}>
          {(canList || canMap) && <section className="yh2-library">
            <div className="yh2-title">
              <h2>Your Spaces <span>{spaces.length}</span></h2>
              {canList && canMap && <div className="yh2-mode" role="group" aria-label="Space view">
                <button type="button" aria-pressed={!showNetwork} onClick={() => switchView(false)}>
                  <List size={17} aria-hidden="true" />List
                </button>
                <button type="button" aria-pressed={showNetwork} onClick={() => switchView(true)}>
                  <Orbit size={17} aria-hidden="true" />Network
                </button>
              </div>}
            </div>
            {showNetwork ? <div className="yh2-network">
              <SpaceNetwork spaces={spaces} userName={accountName} selectedId={selectedId} onSelect={select} />
              {selected && <div className="yh2-selection">
                <h3>{selected.name}</h3>
                <p>{selected.status === 'draft' ? 'Draft' : auraLabel[selected.auraStatus]} · {selected.signals.demand}
                  {selected.conversationCount7d != null && ` · ${chatLabel(selected.conversationCount7d)} in the last 7 days`}
                </p>
                <Link to={`/yullo/spaces/${selected.id}`}>Open Space <ArrowRight size={16} aria-hidden="true" /></Link>
              </div>}
            </div> : <SpaceDirectory spaces={spaces} />}
          </section>}
          <Updates data={data} sections={sections} />
        </div>
        {sections.has('orbit') && orbit && <InYourOrbit data={orbit} />}
      </>}
    </div>
  );
}
