import { useSyncExternalStore } from 'react';
import { useYulloAppStore } from '../store/useYulloAppStore';

export type HomeLayout = 'home' | 'home_playful';
const layoutChange = 'yullo:home-layout';

function subscribe(notify: () => void) {
  window.addEventListener('storage', notify);
  window.addEventListener(layoutChange, notify);
  return () => {
    window.removeEventListener('storage', notify);
    window.removeEventListener(layoutChange, notify);
  };
}

export function useHomeLayout() {
  const ownerId = useYulloAppStore(state => state.user?.id);
  const key = ownerId && `yullo:home-layout:${ownerId}`;
  const layout = useSyncExternalStore<HomeLayout>(subscribe, () => {
    try {
      if (key && localStorage.getItem(key) === 'home_playful') return 'home_playful';
    } catch { /* Storage can be blocked in private browsing. */ }
    return 'home';
  }, () => 'home');

  function saveLayout(next: HomeLayout) {
    if (!key || ownerId !== useYulloAppStore.getState().user?.id) return false;
    try {
      if (next === 'home') localStorage.removeItem(key);
      else localStorage.setItem(key, next);
    } catch { return false; }
    // Native storage events only reach other tabs.
    window.dispatchEvent(new Event(layoutChange));
    return true;
  }

  return { layout, saveLayout };
}
