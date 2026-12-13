import React from 'react';
import { AlertCircle, Inbox, ShieldAlert } from 'lucide-react';

export const LoadingSkeleton: React.FC<{ rows?: number }> = ({ rows = 4 }) => (
  <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-2.5 animate-pulse" aria-busy="true">
    {Array.from({ length: rows }).map((_, i) => (
      <div key={i} className="h-4 bg-slate-100 rounded w-full" />
    ))}
  </div>
);

export const EmptyState: React.FC<{ title: string; subtitle?: string; action?: React.ReactNode }> = ({
  title,
  subtitle,
  action,
}) => (
  <div className="bg-white rounded-lg border border-slate-200 p-8 text-center space-y-2">
    <Inbox className="w-7 h-7 text-slate-300 mx-auto" />
    <div className="text-sm font-medium text-slate-700">{title}</div>
    {subtitle && <p className="text-xs text-slate-500 max-w-md mx-auto">{subtitle}</p>}
    {action && <div className="pt-2">{action}</div>}
  </div>
);

export const ErrorAlert: React.FC<{ message: string; onRetry?: () => void }> = ({ message, onRetry }) => (
  <div role="alert" className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-800 flex items-center justify-between gap-3">
    <div className="flex items-center gap-2">
      <AlertCircle className="w-4 h-4 shrink-0" />
      <span>{message}</span>
    </div>
    {onRetry && (
      <button
        type="button"
        onClick={onRetry}
        className="px-2.5 py-1 rounded bg-white border border-rose-300 text-rose-800 font-medium hover:bg-rose-100"
      >
        Retry
      </button>
    )}
  </div>
);

export const PermissionGuard: React.FC<{
  allowed: boolean;
  fallbackMessage?: string;
  children: React.ReactNode;
}> = ({ allowed, fallbackMessage, children }) => {
  if (!allowed) {
    return (
      <div className="bg-white rounded-lg border border-amber-200 p-6 flex items-center gap-3 text-xs text-amber-900">
        <ShieldAlert className="w-5 h-5 text-amber-600 shrink-0" />
        <span>{fallbackMessage || 'Your role does not have permission to view or execute this section.'}</span>
      </div>
    );
  }
  return <>{children}</>;
};
