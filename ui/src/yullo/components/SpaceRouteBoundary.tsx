import { Component, type ReactNode } from 'react';
import { Link, useLocation } from 'react-router-dom';

class SpaceRouteErrorBoundary extends Component<{ children: ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  render() {
    if (!this.state.failed) return this.props.children;
    return <main role="alert" className="yullo-app min-h-screen bg-[var(--canvas)] px-6 py-16 text-[var(--text-primary)]">
      <div className="mx-auto max-w-lg">
        <h1 className="text-2xl font-semibold">This Space page couldn’t load</h1>
        <p className="mt-2 text-[var(--text-secondary)]">Reload the page or return to Home to find your Space.</p>
        <div className="mt-5 flex flex-wrap gap-4">
          <button type="button" onClick={() => window.location.reload()} className="rounded-lg border border-[var(--border)] px-4 py-2">Reload page</button>
          <Link to="/yullo/home" className="self-center underline underline-offset-4">Go to Home</Link>
        </div>
      </div>
    </main>;
  }
}

export function SpaceRouteBoundary({ children }: { children: ReactNode }) {
  const { pathname } = useLocation();
  return <SpaceRouteErrorBoundary key={pathname}>{children}</SpaceRouteErrorBoundary>;
}
