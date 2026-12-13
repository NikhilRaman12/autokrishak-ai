import React from 'react';

type BadgeTone = 'neutral' | 'info' | 'success' | 'warning' | 'critical';

const TONE_MAP: Record<string, BadgeTone> = {
  CONFIRMED: 'info',
  APPROVED: 'info',
  FULFILLED: 'success',
  DELIVERED: 'success',
  ACTIVE: 'success',
  HEALTHY: 'success',
  IN_STOCK: 'success',
  PARTIALLY_FULFILLED: 'warning',
  PARTIALLY_DELIVERED: 'warning',
  PENDING_APPROVAL: 'warning',
  PENDING: 'warning',
  NEEDS_CLARIFICATION: 'warning',
  LOW_STOCK: 'warning',
  DISPATCH_PREPARED: 'info',
  IN_TRANSIT: 'info',
  VALIDATING: 'info',
  DRAFT: 'neutral',
  INACTIVE: 'neutral',
  CANCELLED: 'critical',
  REJECTED: 'critical',
  HOLD: 'critical',
  OUT_OF_STOCK: 'critical',
  CRITICAL: 'critical',
  WARNING: 'warning',
  INFO: 'info',
};

const CLASSES: Record<BadgeTone, string> = {
  neutral: 'bg-slate-100 text-slate-700 border-slate-200',
  info: 'bg-cyan-50 text-cyan-800 border-cyan-200',
  success: 'bg-emerald-50 text-emerald-800 border-emerald-200',
  warning: 'bg-amber-50 text-amber-800 border-amber-200',
  critical: 'bg-rose-50 text-rose-800 border-rose-200',
};

export const StatusBadge: React.FC<{ status: string; label?: string; tone?: BadgeTone }> = ({
  status,
  label,
  tone,
}) => {
  const resolved = tone || TONE_MAP[status.toUpperCase()] || 'neutral';
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-full text-[11px] font-medium border whitespace-nowrap ${CLASSES[resolved]}`}
    >
      {label || status}
    </span>
  );
};
