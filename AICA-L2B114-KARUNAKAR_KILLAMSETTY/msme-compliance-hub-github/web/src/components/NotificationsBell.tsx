import { useEffect, useRef, useState } from 'react';
import { Bell } from 'lucide-react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { useNavigate } from 'react-router-dom';
import { listNotifications, markRead } from '@/api/notifications';
import { formatDateTime } from '@/lib/format';
import { Spinner, useToast } from './ui';

export function NotificationsBell() {
  const [open, setOpen] = useState(false);
  const ref = useRef<HTMLDivElement>(null);
  const nav = useNavigate();
  const qc = useQueryClient();
  const { error } = useToast();
  const q = useQuery({ queryKey: ['notifications'], queryFn: () => listNotifications(30), refetchInterval: 120_000 });
  const unread = (q.data ?? []).filter((n) => !n.read_at);
  const mark = useMutation({
    mutationFn: markRead,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['notifications'] }),
    onError: error,
  });

  useEffect(() => {
    if (!open) return;
    const h = (e: MouseEvent) => ref.current && !ref.current.contains(e.target as Node) && setOpen(false);
    document.addEventListener('mousedown', h);
    return () => document.removeEventListener('mousedown', h);
  }, [open]);

  return (
    <div className="relative" ref={ref}>
      <button className="relative rounded-md p-1.5 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800" onClick={() => setOpen((o) => !o)} aria-label={`Notifications, ${unread.length} unread`}>
        <Bell className="h-4 w-4" />
        {unread.length > 0 && <span className="num absolute -right-0.5 -top-0.5 grid h-4 min-w-4 place-items-center rounded-full bg-red-600 px-1 text-[10px] font-bold text-white">{unread.length > 99 ? '99+' : unread.length}</span>}
      </button>
      {open && (
        <div className="absolute right-0 z-40 mt-1 w-80 max-w-[90vw] rounded-lg border border-slate-200 bg-white shadow-xl dark:border-slate-700 dark:bg-slate-900">
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-2 dark:border-slate-800">
            <span className="text-sm font-semibold">Notifications</span>
            {unread.length > 0 && (
              <button className="text-xs text-brand-600 hover:underline" onClick={() => mark.mutate(unread.map((n) => n.id))}>
                Mark all read
              </button>
            )}
          </div>
          <div className="max-h-96 overflow-y-auto">
            {q.isLoading && <Spinner />}
            {q.error && <div className="p-3 text-xs text-red-600">Could not load notifications.</div>}
            {q.data?.length === 0 && <div className="p-4 text-center text-xs text-slate-500">No notifications.</div>}
            {q.data?.map((n) => (
              <button
                key={n.id}
                className={`block w-full border-b border-slate-50 px-3 py-2 text-left hover:bg-slate-50 dark:border-slate-800 dark:hover:bg-slate-800 ${n.read_at ? 'opacity-70' : ''}`}
                onClick={() => {
                  if (!n.read_at) mark.mutate([n.id]);
                  if (n.link) {
                    setOpen(false);
                    if (/^https?:/.test(n.link)) window.open(n.link, '_blank', 'noopener');
                    else nav(n.link);
                  }
                }}
              >
                <div className="flex items-start gap-2">
                  {!n.read_at && <span className="mt-1.5 h-2 w-2 shrink-0 rounded-full bg-brand-600" />}
                  <div className="min-w-0">
                    <div className="text-sm font-medium">{n.subject}</div>
                    {n.body && <div className="line-clamp-2 text-xs text-slate-500">{n.body}</div>}
                    <div className="mt-0.5 text-2xs text-slate-400">
                      {formatDateTime(n.created_at)}
                      {n.channel !== 'INAPP' && ` · ${n.channel}`}
                    </div>
                  </div>
                </div>
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
