import React, { useState } from 'react';
import { formatINR } from '../../i18n/translations';
import { EmptyState, LoadingSkeleton } from './StateBoxes';

interface ChartFrameProps {
  title: string;
  subtitle?: string;
  sourceMeta: string;
  loading?: boolean;
  actions?: React.ReactNode;
  children: React.ReactNode;
}

export const ChartContainer: React.FC<ChartFrameProps> = ({
  title,
  subtitle,
  sourceMeta,
  loading = false,
  actions,
  children,
}) => (
  <section className="bg-white rounded-lg border border-slate-200 p-4 shadow-xs flex flex-col justify-between gap-3">
    <div className="flex items-start justify-between gap-2">
      <div>
        <h3 className="text-[15px] font-semibold text-slate-900">{title}</h3>
        {subtitle && <p className="text-[11px] text-slate-500 mt-0.5">{subtitle}</p>}
      </div>
      {actions}
    </div>
    <div className="flex-1 min-h-[180px] flex flex-col justify-center">
      {loading ? <LoadingSkeleton rows={4} /> : children}
    </div>
    <div className="pt-2 border-t border-slate-100 text-[10px] font-mono text-slate-400 flex justify-between gap-2">
      <span className="truncate">{sourceMeta}</span>
      <span className="shrink-0">Measured DB</span>
    </div>
  </section>
);

export const TrendAreaChart: React.FC<{
  data: Array<{ date: string; order_count: number; order_value_inr: number }>;
  metricMode?: 'count' | 'value';
}> = ({ data, metricMode = 'value' }) => {
  const [hoverIdx, setHoverIdx] = useState<number | null>(null);

  if (!data || data.length === 0) {
    return <EmptyState title="No trend history" subtitle="No recorded orders match the active filter range." />;
  }

  const width = 460;
  const height = 160;
  const padL = 42;
  const padR = 14;
  const padT = 14;
  const padB = 26;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const vals = data.map((d) => (metricMode === 'count' ? d.order_count : d.order_value_inr));
  const maxVal = Math.max(1, ...vals);

  const points = data.map((d, idx) => {
    const x = data.length === 1 ? padL + plotW / 2 : padL + (idx / (data.length - 1)) * plotW;
    const v = vals[idx];
    const y = padT + plotH - (v / maxVal) * plotH;
    return { x, y, d, v };
  });

  const linePath = points.map((p, i) => `${i === 0 ? 'M' : 'L'} ${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join(' ');
  const areaPath = `${linePath} L ${points[points.length - 1].x.toFixed(1)} ${(padT + plotH).toFixed(1)} L ${points[0].x.toFixed(1)} ${(padT + plotH).toFixed(1)} Z`;

  return (
    <div className="relative">
      <svg
        viewBox={`0 0 ${width} ${height}`}
        className="w-full h-44 overflow-visible"
        role="img"
        aria-label="Order volume and value trend chart"
      >
        {[0, 0.5, 1].map((frac) => {
          const y = padT + plotH - frac * plotH;
          const labelVal = Math.round(maxVal * frac);
          return (
            <g key={frac}>
              <line x1={padL} y1={y} x2={width - padR} y2={y} stroke="#e2e8f0" strokeDasharray="3 3" />
              <text x={padL - 6} y={y + 3} textAnchor="end" className="fill-slate-400 text-[9px] font-mono">
                {metricMode === 'value' && labelVal >= 1000 ? `${Math.round(labelVal / 1000)}k` : labelVal}
              </text>
            </g>
          );
        })}

        <path d={areaPath} fill="#0891b2" fillOpacity="0.12" />
        <path d={linePath} fill="none" stroke="#0891b2" strokeWidth="2.2" />

        {points.map((p, i) => (
          <g key={p.d.date}>
            <circle
              cx={p.x}
              cy={p.y}
              r={hoverIdx === i ? 5 : 3.5}
              fill={hoverIdx === i ? '#1d4ed8' : '#0891b2'}
              stroke="#ffffff"
              strokeWidth="1.5"
              className="cursor-pointer"
              onMouseEnter={() => setHoverIdx(i)}
              onMouseLeave={() => setHoverIdx(null)}
            />
            {(data.length <= 7 || i === 0 || i === data.length - 1 || i % 2 === 0) && (
              <text x={p.x} y={height - 6} textAnchor="middle" className="fill-slate-500 text-[9px] font-mono">
                {p.d.date.slice(5)}
              </text>
            )}
          </g>
        ))}
      </svg>

      {hoverIdx !== null && points[hoverIdx] && (
        <div className="mt-1 px-2.5 py-1.5 rounded bg-slate-900 text-white text-[11px] font-mono flex justify-between">
          <span>{points[hoverIdx].d.date}</span>
          <span>
            {points[hoverIdx].d.order_count} orders • {formatINR(points[hoverIdx].d.order_value_inr)}
          </span>
        </div>
      )}
    </div>
  );
};

const DONUT_COLORS: Record<string, string> = {
  CONFIRMED: '#0891b2',
  APPROVED: '#2563eb',
  FULFILLED: '#059669',
  PARTIALLY_FULFILLED: '#d97706',
  PENDING_APPROVAL: '#f59e0b',
  NEEDS_CLARIFICATION: '#0284c7',
  DRAFT: '#64748b',
  CANCELLED: '#dc2626',
  REJECTED: '#991b1b',
};

export const StatusDonutChart: React.FC<{
  counts: Record<string, number>;
  labels?: Record<string, string>;
  onSelectStatus?: (status: string) => void;
}> = ({ counts, labels, onSelectStatus }) => {
  const entries = Object.entries(counts).filter(([, v]) => v > 0);
  const total = entries.reduce((acc, [, v]) => acc + v, 0);

  if (total === 0) {
    return <EmptyState title="No status data" subtitle="No orders recorded in this filter scope." />;
  }

  const r = 52;
  const c = 2 * Math.PI * r;
  let offset = 0;

  return (
    <div className="flex flex-col sm:flex-row items-center gap-4">
      <svg viewBox="0 0 140 140" className="w-28 h-28 shrink-0" role="img" aria-label="Order status donut chart">
        <circle cx="70" cy="70" r={r} fill="none" stroke="#f1f5f9" strokeWidth="18" />
        {entries.map(([st, count]) => {
          const dash = (count / total) * c;
          const segOffset = offset;
          offset += dash;
          return (
            <circle
              key={st}
              cx="70"
              cy="70"
              r={r}
              fill="none"
              stroke={DONUT_COLORS[st] || '#475569'}
              strokeWidth="18"
              strokeDasharray={`${dash} ${c - dash}`}
              strokeDashoffset={-segOffset}
              transform="rotate(-90 70 70)"
              className={onSelectStatus ? 'cursor-pointer hover:opacity-80' : ''}
              onClick={() => onSelectStatus?.(st)}
            />
          );
        })}
        <text x="70" y="67" textAnchor="middle" className="fill-slate-900 text-lg font-bold font-mono">
          {total}
        </text>
        <text x="70" y="82" textAnchor="middle" className="fill-slate-500 text-[9px] uppercase">
          Orders
        </text>
      </svg>

      <div className="flex-1 min-w-0 w-full space-y-1 text-xs">
        {entries.map(([st, count]) => (
          <button
            key={st}
            type="button"
            onClick={() => onSelectStatus?.(st)}
            className="w-full flex items-center justify-between gap-2 px-2 py-1 rounded hover:bg-slate-50 text-left"
          >
            <span className="flex items-center gap-2 min-w-0">
              <span
                className="w-2.5 h-2.5 rounded-full shrink-0"
                style={{ backgroundColor: DONUT_COLORS[st] || '#475569' }}
              />
              <span className="text-slate-700 leading-tight">{labels?.[st] || st}</span>
            </span>
            <span className="font-mono font-semibold text-slate-900 shrink-0">
              {count} ({Math.round((count / total) * 100)}%)
            </span>
          </button>
        ))}
      </div>
    </div>
  );
};

export const HorizontalBarChart: React.FC<{
  items: Array<{ key: string; label: string; count: number; valueInr?: number }>;
  unitLabel?: string;
  onSelect?: (key: string) => void;
}> = ({ items, unitLabel = 'orders', onSelect }) => {
  if (!items || items.length === 0) {
    return <EmptyState title="No distribution data" subtitle="No matching transactions recorded." />;
  }

  const maxCount = Math.max(1, ...items.map((i) => i.count));

  return (
    <div className="space-y-2.5 text-xs">
      {items.map((it) => (
        <button
          key={it.key}
          type="button"
          onClick={() => onSelect?.(it.key)}
          className={`w-full text-left space-y-1 rounded p-1 transition-colors ${
            onSelect ? 'hover:bg-slate-50 cursor-pointer' : 'cursor-default'
          }`}
        >
          <div className="flex items-center justify-between gap-2">
            <span className="font-medium text-slate-800 truncate">{it.label}</span>
            <span className="font-mono text-slate-700 shrink-0">
              {it.count} {unitLabel}
              {it.valueInr !== undefined ? ` • ${formatINR(it.valueInr)}` : ''}
            </span>
          </div>
          <div className="h-2 bg-slate-100 rounded-full overflow-hidden">
            <div
              className="h-full bg-cyan-600 rounded-full transition-all"
              style={{ width: `${Math.max(4, Math.round((it.count / maxCount) * 100))}%` }}
            />
          </div>
        </button>
      ))}
    </div>
  );
};
