import { Component, type ErrorInfo, type ReactNode } from 'react';

/**
 * Shows a readable message instead of a blank page when a screen fails to render.
 * Most common cause after an update: the browser still runs the old version and asks for a file that
 * no longer exists ("Failed to fetch dynamically imported module") - a reload fixes it.
 */
export class ErrorBoundary extends Component<{ children: ReactNode; compact?: boolean }, { error: Error | null }> {
  state: { error: Error | null } = { error: null };

  static getDerivedStateFromError(error: Error) {
    return { error };
  }

  componentDidCatch(error: Error, info: ErrorInfo) {
    console.error('Screen failed to render', error, info.componentStack);
    const stale = /dynamically imported module|Importing a module script failed|ChunkLoadError|Loading chunk/i.test(String(error?.message));
    // a new version was installed while this tab was open: reload once automatically
    if (stale) {
      try {
        if (!sessionStorage.getItem('msme-hub-reloaded')) {
          sessionStorage.setItem('msme-hub-reloaded', '1');
          window.location.reload();
        }
      } catch {
        /* ignore */
      }
    }
  }

  render() {
    const { error } = this.state;
    if (!error) return this.props.children;
    return (
      <div className={this.props.compact ? 'p-3' : 'grid min-h-[50vh] place-items-center p-6'}>
        <div className="max-w-lg rounded-lg border border-red-200 bg-red-50 p-4 text-sm text-red-900 dark:border-red-500/40 dark:bg-red-950/40 dark:text-red-100">
          <div className="font-semibold">This screen could not be displayed.</div>
          <p className="mt-1">
            If the Hub was updated while this tab was open, reload the page. Otherwise send this message to the Hub administrator:
          </p>
          <pre className="mt-2 max-h-40 overflow-auto whitespace-pre-wrap break-all rounded bg-white/70 p-2 text-xs dark:bg-black/30">{String(error?.message ?? error)}</pre>
          <button
            className="mt-3 rounded-md bg-red-700 px-3 py-1.5 text-xs font-semibold text-white hover:bg-red-800"
            onClick={() => {
              try {
                sessionStorage.removeItem('msme-hub-reloaded');
              } catch {
                /* ignore */
              }
              window.location.reload();
            }}
          >
            Reload page
          </button>
        </div>
      </div>
    );
  }
}
