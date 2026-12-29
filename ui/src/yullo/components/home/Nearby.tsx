import React, { useEffect, useState } from 'react';
import { useYulloAppStore } from '../../store/useYulloAppStore';
import { Beacons } from './Beacons';
import { AreaField } from '../../forms/core/AreaField';
import { YulloButton } from '../core/YulloButton';
import { Link } from 'react-router-dom';
import { ArrowRight, Globe2, LocateFixed, MapPin } from 'lucide-react';
import { useNearby, type NearbyRequest, type NearbyArea } from '../../api/nearby';
import { useNearbyLocation } from '../../home/useNearbyLocation';

import { geocodeArea, loadLocationMaps, mapsConfig } from '../../forms/googleLocationMaps';
import { NearbyMap } from './NearbyMap';
import './nearby.css';

const focus = 'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-[var(--accent)]';

function NearbyAvatar({ logo, title }: { logo?: string | null; title: string }) {
  const [failed, setFailed] = useState(false);
  return <span className="nearby-avatar" aria-hidden="true">
    {logo && !failed
      ? <img alt="" src={logo} loading="lazy" onError={() => setFailed(true)} />
      : title.slice(0, 1).toUpperCase()}
  </span>;
}

export function Nearby() {
  const ownerId = useYulloAppStore(state => state.user?.id);
  return <NearbyContent key={ownerId || 'guest'} />;
}

function NearbyContent() {
  const location = useNearbyLocation();
  const [manualArea, setManualArea] = useState<NearbyArea | null>(null);
  const [draftArea, setDraftArea] = useState<NearbyArea>({});
  const [areaOpen, setAreaOpen] = useState(false);
  const [areaError, setAreaError] = useState('');
  const [resolvingArea, setResolvingArea] = useState(false);
  const [beaconScope, setBeaconScope] = useState<NonNullable<NearbyRequest['beacon_scope']>>('all');
  const area = manualArea ?? location.area ?? {};
  const request: NearbyRequest = { ...area, scope: 'all', beacon_scope: beaconScope };
  const results = useNearby(request, true);
  const [now, setNow] = useState(Date.now);
  useEffect(() => {
    const future = (results.data?.beacons || []).map(item => new Date(item.expires_at).getTime()).filter(time => time > now);
    if (!future.length) return;
    const timer = window.setTimeout(() => setNow(Date.now()), Math.min(86400000, Math.min(...future) - now + 50));
    return () => window.clearTimeout(timer);
  }, [results.data, now]);
  const activeBeacons = results.isError ? [] : (results.data?.beacons || []).filter(item => new Date(item.expires_at).getTime() > now);
  const beaconPages = new Map(activeBeacons.map(item => [item.space_id, item.title]));
  const organicItems = (results.data?.items || []).filter(item => !beaconPages.has(item.space_id)
    || (item.kind === 'event' && item.title !== beaconPages.get(item.space_id)));

  const [lookingUp, setLookingUp] = useState(false);
  const areaName = [area.city, area.region, area.country_code].filter(Boolean).join(', ');
  const findCity = async () => {
    if (area.latitude == null || area.longitude == null) return;
    setLookingUp(true);
    setAreaError('');
    try {
      const maps = await loadLocationMaps();
      const response = await new maps.Geocoder().geocode({ location: { lat: area.latitude, lng: area.longitude } });
      const place = response.results.map(geocodeArea).find(item => item.city && item.countryCode);
      if (!place) throw new Error();
      setDraftArea({ ...area, city: place.city, region: place.region, country_code: place.countryCode });
    } catch {
      setAreaError('Couldn’t find a city here. Enter one below.');
    } finally {
      setLookingUp(false);
    }
  };

  return <section aria-labelledby="nearby-title" className="yullo-nearby">
    <div className="mx-auto w-full max-w-[1200px] px-4 py-5 sm:px-8 sm:py-8">
      <div className="nearby-heading">
        <NearbyMap />
        <div className="relative min-w-0">
          <p className="flex items-center gap-2 text-sm font-medium"><MapPin size={16} />
            {areaName || (area.latitude != null ? 'Current location' : 'Choose a location for local results')}
          </p>
          <h1 id="nearby-title" className="mt-2 text-balance font-[Satoshi] text-3xl font-bold tracking-tight sm:text-4xl">Discover what’s around you</h1>
          <div className="nearby-location-bar">
            {!location.automaticAvailable && <YulloButton size="sm" onClick={() => { setManualArea(null); setAreaOpen(false); location.requestLocation(); }}
              disabled={location.locating || lookingUp} isLoading={location.locating}>
              {!location.locating && <LocateFixed aria-hidden="true" size={16} />}{location.locating ? 'Finding location…' : 'Use my location'}
            </YulloButton>}
            <YulloButton variant="outline" size="sm" aria-expanded={areaOpen} disabled={lookingUp} onClick={() => {
              setDraftArea(area); setAreaError(''); setAreaOpen(!areaOpen);
            }}>{areaOpen ? 'Close' : 'Choose an area'}</YulloButton>
            {manualArea && <YulloButton variant="ghost" size="sm" onClick={() => { setManualArea(null); setAreaOpen(false); }}>Reset area</YulloButton>}
          </div>
          {location.message && <p role="status" className="mt-2 text-sm">{location.message}</p>}
        </div>
      </div>
      <div id="nearby-browser" className="nearby-browser mt-5">
          {areaOpen && <form className="mb-6 space-y-4 rounded-xl border border-[var(--border)] bg-[var(--surface)] p-4" onSubmit={event => {
            event.preventDefault();
            if (!draftArea.country_code || !/^[A-Z]{2}$/.test(draftArea.country_code)) { setAreaError('Choose a city with its country, or enter a two-letter country code.'); return; }
            setAreaError(''); setManualArea(draftArea); setAreaOpen(false);
          }}>
            {mapsConfig.key && area.latitude != null && !area.city && <button type="button" className="text-sm font-medium underline underline-offset-4" disabled={lookingUp} onClick={findCity}>
              {lookingUp ? 'Finding your city…' : 'Find city using my coordinates with Google Maps'}
            </button>}
            <AreaField value={draftArea} disabled={lookingUp} onChange={setDraftArea} onResolvingChange={setResolvingArea} />{areaError && <p role="alert" className="text-sm text-[var(--attention)]">{areaError}</p>}<YulloButton type="submit" size="sm" disabled={resolvingArea || lookingUp}>Use this area</YulloButton></form>}
          {((beaconScope === 'city' && !area.city) || (beaconScope === 'country' && !area.country_code)) && <p role="status" className="mb-4 text-sm text-[var(--text-secondary)]">Choose a city or country above to find these Beacons.</p>}
          <Beacons items={activeBeacons} scope={beaconScope} onScopeChange={setBeaconScope} loading={results.isLoading} failed={results.isError || results.data?.beacons_available === false} />
          <div className="nearby-organic-heading"><h2 className="text-xl font-semibold">Spaces &amp; events</h2>
            {!!organicItems.length && <span className="text-sm text-[var(--text-secondary)]">{organicItems.length} {organicItems.length === 1 ? 'result' : 'results'}</span>}</div>
          <div aria-live="polite" aria-busy={results.isLoading}>
            {results.isLoading ? <p role="status" className="py-4">Finding Spaces and events…</p> : results.isError ?
              <p role="alert">Could not load nearby results. <button type="button" onClick={() => void results.refetch()} className={`min-h-11 px-2 text-[var(--accent-ink)] ${focus}`}>Try again</button></p> : results.data && <>
              {!organicItems.length ? <div className="nearby-organic-empty"><MapPin size={22} strokeWidth={1.5} aria-hidden="true" /><div><p className="text-sm font-medium text-[var(--text-primary)]">{activeBeacons.length ? 'Your matches are in Beacons above' : 'There’s more to discover'}</p><p className="mt-1 text-sm text-[var(--text-secondary)]">{activeBeacons.length ? 'Explore the pages shared with this area.' : 'Try another area, or check back as new Spaces and events are added.'}</p></div></div> : <>
                <ol className="nearby-results">
                  {organicItems.map(item => <li key={item.id}>
                    <Link to={`/yullo/${encodeURIComponent(item.slug)}`} className={`nearby-result group ${focus}`}>
                      <NearbyAvatar key={item.logo_url} logo={item.logo_url} title={item.title} />
                      <div className="min-w-0">
                        <p className="flex items-center gap-1.5 text-xs font-medium text-[var(--text-secondary)]">
                          {item.tier === 'remote' ? <Globe2 size={14} /> : <MapPin size={14} />}
                          {item.kind === 'event' ? 'Event' : 'Space'} · {item.tier === 'remote' ? 'Online' : item.area_label}
                        </p>
                        <h3 className="my-1 break-words font-[Satoshi] text-lg font-semibold">{item.title}</h3>
                        {item.kind === 'event' && <p className="break-words text-sm">{item.space_name}</p>}
                        {item.distance_km != null && <p className="text-sm text-[var(--text-secondary)]">{item.distance_km.toLocaleString()} km away</p>}
                        {item.starts_at && <time dateTime={item.starts_at} className="mt-1 block text-sm text-[var(--text-secondary)]">{new Intl.DateTimeFormat(undefined, { dateStyle: 'medium', timeStyle: 'short' }).format(new Date(item.starts_at))}</time>}
                      </div>
                      <span className="flex items-center gap-2 text-sm font-semibold text-[var(--accent-ink)]">
                        {organicItems.length === 1 && <span className="hidden sm:inline">Open Space</span>}
                        <ArrowRight aria-hidden="true" size={16} />
                      </span>
                    </Link>
                  </li>)}
                </ol>
              </>}
            </>}
          </div>
      </div>
    </div>
  </section>;
}
