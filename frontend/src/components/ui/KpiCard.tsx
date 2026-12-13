import React from 'react';
import { ArrowDownRight, ArrowUpRight, Minus } from 'lucide-react';

interface KpiCardProps {
  label: string;
  value: string | number;
  sublabel?: string;
  deltaLabel?: string;
  trend?: 'up' | 'down' | 'flat';
  tone?: 'neutral' | 'info' | 'success' | 'warning' | 'critical';
  icon?: React.ReactNode;
  loading?: boolean;
  onClick?: () => void;
}

const TONE_RING: Record<NonNullable<KpiCardProps['tone']>, string> = {
  neutral: 'border-slate-200 hover:border-slate-300',
  info: 'border-cyan-200/90 hover:border-cyan-400',
  success: 'border-emerald-200 hover:border-emerald-400',
  warning: 'border-amber-200 hover:border-amber-400',
  critical: 'border-rose-200 hover:border-rose-400',
};

export const KpiCard: React.FC<KpiCardProps> = ({
  label,
  value,
  sublabel,
  deltaLabel,
  trend = 'flat',
  tone = 'neutral',
  icon,
  loading = false,
  onClick,
}) => {
  if (loading) {
    return (
      <div className="bg-white rounded-lg border border-slate-200 p-3.5 animate-pulse space-y-2">
        <div className="h-3 w-24 bg-slate-200 rounded" />
        <div className="h-7 w-20 bg-slate-200 rounded" />
        <div className="h-2.5 w-28 bg-slate-100 rounded" />
      </div>
    );
  }

  const Tag = onClick ? 'button' : 'div';
  return (
    <Tag
      type={onClick ? 'button' : undefined}
      onClick={onClick}
      className={`w-full text-left bg-white rounded-lg border p-3.5 shadow-xs transition-colors ${TONE_RING[tone]} ${
        onClick ? 'cursor-pointer focus:outline-none focus:ring-2 focus:ring-cyan-600' : ''
      }`}
    >
      <div className="flex items-center justify-between gap-2">
        <span className="text-[11px] font-medium text-slate-500 uppercase tracking-wide truncate">{label}</span>
        {icon && <span className="text-slate-400 shrink-0">{icon}</span>}
      </div>
      <div
        title={String(value)}
        className="mt-1.5 text-[20px] sm:text-[22px] font-bold text-slate-900 font-mono tabular-nums tracking-tight truncate"
      >
        {value}
      </div>
      <div className="mt-1 flex items-center justify-between gap-2 text-[11px]">
        <span className="text-slate-500 truncate">{sublabel || 'Measured from DB'}</span>
        {deltaLabel && (
          <span
            className={`inline-flex items-center gap-0.5 font-mono font-medium shrink-0 ${
              trend === 'up' ? 'text-emerald-700' : trend === 'down' ? 'text-rose-700' : 'text-slate-500'
            }`}
          >
            {trend === 'up' && <ArrowUpRight className="w-3 h-3" />}
            {trend === 'down' && <ArrowDownRight className="w-3 h-3" />}
            {trend === 'flat' && <Minus className="w-3 h-3" />}
            <span>{deltaLabel}</span>
          </span>
        )}
      </div>
    </Tag>
  );
};
