import React from 'react';
import { ChevronRight } from 'lucide-react';

interface PageHeaderProps {
  breadcrumbs: string[];
  title: string;
  subtitle?: string;
  freshness?: string;
  actions?: React.ReactNode;
}

export const PageHeader: React.FC<PageHeaderProps> = ({
  breadcrumbs,
  title,
  subtitle,
  freshness,
  actions,
}) => {
  return (
    <div className="flex flex-wrap items-start justify-between gap-3 pb-3 border-b border-slate-200">
      <div className="space-y-1 min-w-0">
        <nav aria-label="Breadcrumb" className="flex items-center gap-1 text-[11px] text-slate-500">
          {breadcrumbs.map((b, idx) => (
            <React.Fragment key={`${b}-${idx}`}>
              {idx > 0 && <ChevronRight className="w-3 h-3 text-slate-400 shrink-0" />}
              <span className={idx === breadcrumbs.length - 1 ? 'text-slate-700 font-medium' : ''}>{b}</span>
            </React.Fragment>
          ))}
        </nav>
        <div className="flex flex-wrap items-center gap-2.5">
          <h1 className="text-[22px] sm:text-[24px] font-semibold tracking-tight text-slate-900 leading-tight">
            {title}
          </h1>
          {freshness && (
            <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-[10px] font-mono text-slate-600">
              {freshness}
            </span>
          )}
        </div>
        {subtitle && <p className="text-xs text-slate-500 max-w-3xl">{subtitle}</p>}
      </div>
      {actions && <div className="flex flex-wrap items-center gap-2">{actions}</div>}
    </div>
  );
};
