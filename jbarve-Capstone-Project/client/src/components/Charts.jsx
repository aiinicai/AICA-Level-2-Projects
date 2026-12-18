import { useState } from 'react';
import { Link } from 'react-router-dom';
import { money, month } from '../lib/format.js';

const BAR_COLORS = [
  '#c2410c', // burnt copper
  '#059669', // forest emerald
  '#d97706', // warm amber
  '#0f766e', // deep pine-teal
  '#9f1239', // claret rose
  '#475569', // steel slate
  '#ca8a04', // ochre gold
  '#15803d', // leaf green
];

/** Interactive SVG Donut Chart for fleet status breakdown. */
export function StatusDonut({ items, total }) {
  const [hovered, setHovered] = useState(null);
  const radius = 44;
  const circumference = 2 * Math.PI * radius;

  if (!total) {
    return (
      <div className="grid size-28 shrink-0 place-items-center rounded-full border-8 border-zinc-100 text-xs text-zinc-400">
        No assets
      </div>
    );
  }

  let offset = 0;
  const slices = items.filter((item) => item.count > 0).map((item) => {
    const length = (item.count / total) * circumference;
    const slice = { ...item, length, offset };
    offset += length;
    return slice;
  });

  const active = slices.find((s) => s.status === hovered);
  const activePct = active ? Math.round((active.count / total) * 100) : 100;

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row sm:items-center sm:gap-6">
      <div className="relative grid size-28 shrink-0 place-items-center">
        <svg viewBox="0 0 112 112" className="size-28 -rotate-90 overflow-visible" role="img" aria-label="Fleet status chart">
          <circle cx="56" cy="56" r={radius} fill="none" stroke="#f4f4f5" strokeWidth="13" />
          {slices.map((slice) => {
            const isHover = hovered === slice.status;
            const dimmed = hovered && !isHover;
            return (
              <circle key={slice.status} cx="56" cy="56" r={radius} fill="none"
                stroke={slice.hex}
                strokeWidth={isHover ? 17 : 13}
                strokeDasharray={`${Math.max(2, slice.length - 2)} ${circumference}`}
                strokeDashoffset={-slice.offset}
                className="cursor-pointer transition-all duration-200 ease-out"
                style={{ opacity: dimmed ? 0.35 : 1 }}
                onMouseEnter={() => setHovered(slice.status)}
                onMouseLeave={() => setHovered(null)}>
                <title>{`${slice.label}: ${slice.count} (${Math.round((slice.count / total) * 100)}%)`}</title>
              </circle>
            );
          })}
        </svg>
        <div className="pointer-events-none absolute inset-0 grid place-content-center text-center">
          <span className="text-lg font-bold tracking-tight text-zinc-950 tabular-nums">
            {active ? active.count : total}
          </span>
          <span className="max-w-[4.5rem] truncate text-[10px] font-medium text-zinc-500">
            {active ? `${active.label} · ${activePct}%` : 'Total'}
          </span>
        </div>
      </div>

      <div className="grid min-w-0 flex-1 grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-3">
        {items.map((item) => {
          const pct = total ? Math.round((item.count / total) * 100) : 0;
          const isHover = hovered === item.status;
          return (
            <Link key={item.status} to={`/assets?status=${item.status}`}
              onMouseEnter={() => setHovered(item.status)}
              onMouseLeave={() => setHovered(null)}
              className={`group flex min-w-0 items-center justify-between gap-2 rounded-lg border px-2.5 py-1.5 text-[13px] transition-all duration-150 ${
                isHover
                  ? '-translate-y-0.5 border-zinc-400 bg-zinc-50 shadow-xs'
                  : 'border-zinc-300/80 bg-white hover:border-zinc-400 hover:bg-zinc-50'
              }`}>
              <span className="flex min-w-0 items-center gap-2">
                <span className="size-2 shrink-0 rounded-full transition-transform duration-150 group-hover:scale-125" style={{ backgroundColor: item.hex }} aria-hidden="true" />
                <span className="truncate font-medium text-zinc-700 group-hover:text-zinc-950">{item.label}</span>
              </span>
              <span className="shrink-0 text-xs text-zinc-500 tabular-nums">
                <strong className="font-semibold text-zinc-950">{item.count}</strong> ({pct}%)
              </span>
            </Link>
          );
        })}
      </div>
    </div>
  );
}

/** Colorful horizontal bars inside an internally scrollable container (overflow-safe). */
export function BarList({ rows, to }) {
  const [hovered, setHovered] = useState(null);
  if (!rows.length) return <p className="text-sm text-zinc-500">No assets yet.</p>;
  const max = Math.max(...rows.map((row) => row.count));
  const total = rows.reduce((sum, r) => sum + r.count, 0);

  return (
    <ul className="grid max-h-56 min-w-0 gap-1.5 overflow-y-auto pr-1">
      {rows.map((row, idx) => {
        const link = to(row);
        const pct = total ? Math.round((row.count / total) * 100) : 0;
        const color = BAR_COLORS[idx % BAR_COLORS.length];
        const isHover = hovered === row.label;

        return (
          <li key={row.label}
            onMouseEnter={() => setHovered(row.label)}
            onMouseLeave={() => setHovered(null)}
            className={`group min-w-0 rounded-lg border border-transparent px-2 py-1.5 text-[13px] transition-colors duration-150 ${isHover ? 'border-zinc-200 bg-zinc-50' : ''}`}>
            <div className="mb-1 grid min-w-0 grid-cols-[minmax(0,1fr)_auto] items-center gap-2.5">
              {link ? (
                <Link to={link} title={row.label}
                  className="min-w-0 truncate font-medium text-zinc-800 transition-colors group-hover:text-orange-800 hover:underline">
                  {row.label}
                </Link>
              ) : (
                <span title={row.label} className="min-w-0 truncate font-medium text-zinc-700">{row.label}</span>
              )}
              <span className="inline-flex shrink-0 items-center gap-1 rounded border border-zinc-200 bg-white px-1.5 py-0.5 text-[11px] whitespace-nowrap text-zinc-500 tabular-nums">
                <strong className="font-semibold text-zinc-950">{row.count}</strong>
                <span>· {pct}%</span>
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-zinc-100">
              <div className="animate-bar h-full rounded-full transition-all duration-300 ease-out group-hover:brightness-110"
                style={{ width: `${Math.max(4, (row.count / max) * 100)}%`, backgroundColor: color }} />
            </div>
          </li>
        );
      })}
    </ul>
  );
}

/** Interactive 12-month repair spend chart with Columns / Trend view toggle. */
export function MonthColumns({ rows }) {
  const [active, setActive] = useState(null);
  const [mode, setMode] = useState('columns');
  const max = Math.max(...rows.map((row) => row.cost));
  if (!max) return <p className="text-sm text-zinc-500">No repair costs recorded in the last 12 months.</p>;

  const total = rows.reduce((sum, row) => sum + row.cost, 0);
  const avg = total / rows.length;
  const peak = rows.reduce((best, r) => (r.cost > best.cost ? r : best), rows[0]);
  const selected = rows.find((row) => row.month === active);

  const w = 600;
  const h = 114;
  const padX = 18;
  const padY = 12;
  const points = rows.map((row, i) => {
    const x = padX + (i / Math.max(1, rows.length - 1)) * (w - padX * 2);
    const y = h - padY - (row.cost / max) * (h - padY * 2);
    return { ...row, x, y };
  });
  const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  const areaPath = `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${h - padY} L ${points[0].x.toFixed(1)} ${h - padY} Z`;

  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center justify-between gap-2 text-[13px] text-zinc-600" aria-live="polite">
        <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
          <span>
            {selected
              ? <>{month(selected.month)}: <strong className="text-zinc-950">{money(selected.cost)}</strong></>
              : <>12-month total: <strong className="text-zinc-950">{money(total)}</strong></>}
          </span>
          <span className="text-xs text-zinc-500">Avg: <strong className="font-medium text-zinc-800">{money(avg)}</strong></span>
          <span className="text-xs text-zinc-500">Peak ({month(peak.month)}): <strong className="font-medium text-orange-800">{money(peak.cost)}</strong></span>
        </div>

        <div className="inline-flex rounded-lg border border-zinc-300 bg-zinc-100 p-0.5 text-xs" role="group" aria-label="Chart type">
          {[['columns', 'Columns'], ['trend', 'Trend']].map(([id, label]) => (
            <button key={id} type="button" onClick={() => setMode(id)}
              className={`rounded-md px-2.5 py-0.5 font-medium transition-all ${mode === id ? 'bg-white text-zinc-950 shadow-2xs' : 'text-zinc-600 hover:text-zinc-900'}`}>
              {label}
            </button>
          ))}
        </div>
      </div>

      {mode === 'columns' ? (
        <div className="relative pt-2" onMouseLeave={() => setActive(null)}>
          <div className="pointer-events-none absolute inset-x-0 top-2 bottom-5 flex flex-col justify-between">
            <div className="border-t border-dashed border-zinc-200" />
            <div className="border-t border-dashed border-zinc-200" />
            <div />
          </div>
          <div className="relative flex gap-1.5">
            {rows.map((row, index) => {
              const isActive = active === row.month;
              return (
                <div key={row.month} role="img" tabIndex={0} aria-label={`${month(row.month)}: ${money(row.cost)}`}
                  className="group relative min-w-0 flex-1 outline-none"
                  onMouseEnter={() => setActive(row.month)} onFocus={() => setActive(row.month)} onBlur={() => setActive(null)}>
                  {isActive && (
                    <div className="pointer-events-none absolute -top-6 left-1/2 z-10 -translate-x-1/2 rounded bg-zinc-950 px-2 py-0.5 text-[10px] font-medium whitespace-nowrap text-white shadow-md">
                      {money(row.cost)}
                    </div>
                  )}
                  <div className="flex h-24 items-end justify-center border-b border-zinc-300 px-0.5">
                    <div
                      className={`w-full max-w-7 rounded-t transition-all duration-200 ${
                        isActive
                          ? 'scale-x-105 bg-gradient-to-t from-orange-800 to-orange-500 shadow-sm'
                          : 'bg-gradient-to-t from-zinc-800 to-zinc-600 hover:from-orange-700 hover:to-amber-500'
                      }`}
                      style={{ height: row.cost ? `max(4px, ${(row.cost / max) * 100}%)` : 0 }} />
                  </div>
                  <p className={`mt-1 text-center text-[10px] whitespace-nowrap text-zinc-500 ${index % 3 ? 'invisible sm:visible' : ''}`}>
                    {month(row.month)}
                  </p>
                </div>
              );
            })}
          </div>
        </div>
      ) : (
        <div className="relative" onMouseLeave={() => setActive(null)}>
          <svg viewBox={`0 0 ${w} ${h}`} className="h-28 w-full overflow-visible" role="img" aria-label="12-month repair spend trend">
            <defs>
              <linearGradient id="spendArea" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor="#c2410c" stopOpacity="0.28" />
                <stop offset="100%" stopColor="#c2410c" stopOpacity="0.02" />
              </linearGradient>
            </defs>
            <line x1={padX} y1={padY} x2={w - padX} y2={padY} stroke="#e4e4e7" strokeDasharray="4 4" />
            <line x1={padX} y1={h / 2} x2={w - padX} y2={h / 2} stroke="#e4e4e7" strokeDasharray="4 4" />
            <line x1={padX} y1={h - padY} x2={w - padX} y2={h - padY} stroke="#d4d4d8" />
            <path d={areaPath} fill="url(#spendArea)" />
            <path d={linePath} fill="none" stroke="#c2410c" strokeWidth="2.5" strokeLinecap="round" strokeLinejoin="round" />
            {points.map((p) => {
              const isActive = active === p.month;
              return (
                <g key={p.month} className="cursor-pointer"
                  onMouseEnter={() => setActive(p.month)}
                  onFocus={() => setActive(p.month)}
                  tabIndex={0}>
                  <circle cx={p.x} cy={p.y} r="14" fill="transparent" />
                  <circle cx={p.x} cy={p.y} r={isActive ? 5 : 3}
                    fill={isActive ? '#c2410c' : '#ffffff'} stroke="#c2410c" strokeWidth="2"
                    className="transition-all duration-150" />
                </g>
              );
            })}
          </svg>
          <div className="mt-1 flex justify-between px-2 text-[10px] text-zinc-500">
            {rows.map((row, idx) => (
              <span key={row.month} className={idx % 3 ? 'hidden sm:inline' : ''}>{month(row.month)}</span>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
