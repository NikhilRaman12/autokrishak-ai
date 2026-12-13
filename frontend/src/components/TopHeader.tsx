import React, { useState } from 'react';
import { Bell, Calendar, LogOut, Menu, Search, User } from 'lucide-react';
import { useLocale } from '../context/LocaleContext';
import type { LanguageCode, NavTab, OperationalException, StateCode, UserProfile } from '../types';

interface TopHeaderProps {
  activeTab: NavTab;
  user: UserProfile;
  businessDate: string;
  onBusinessDateChange: (d: string) => void;
  globalSearch: string;
  onGlobalSearchChange: (q: string) => void;
  onGlobalSearchSubmit: () => void;
  exceptions: OperationalException[];
  onSelectException: (tab: NavTab) => void;
  onOpenMobileMenu: () => void;
  onLogout: () => void;
}

export const TopHeader: React.FC<TopHeaderProps> = ({
  activeTab,
  user,
  businessDate,
  onBusinessDateChange,
  globalSearch,
  onGlobalSearchChange,
  onGlobalSearchSubmit,
  exceptions,
  onSelectException,
  onOpenMobileMenu,
  onLogout,
}) => {
  const { language, setLanguage, activeState, setActiveState, strings } = useLocale();
  const [notifOpen, setNotifOpen] = useState(false);

  const criticalCount = exceptions.filter((e) => e.severity === 'CRITICAL' || e.severity === 'WARNING').length;

  return (
    <header className="bg-white border-b border-slate-200 px-4 lg:px-6 py-2 flex flex-wrap items-center justify-between gap-2.5 sticky top-0 z-20">
      <div className="flex items-center gap-2.5 min-w-0">
        <button
          type="button"
          onClick={onOpenMobileMenu}
          aria-label="Open navigation menu"
          className="lg:hidden p-1.5 rounded-md border border-slate-200 text-slate-700 hover:bg-slate-50"
        >
          <Menu className="w-4 h-4" />
        </button>

        <div className="flex items-center gap-2 text-xs">
          <span className="px-1.5 py-0.5 rounded bg-slate-900 text-cyan-300 font-mono text-[10px] font-semibold">
            {user.distributor_id || 'PLATFORM'}
          </span>
          <span className="font-semibold text-slate-800 truncate">{strings.nav[activeTab]}</span>
          <span className="hidden xl:inline px-1.5 py-0.5 rounded bg-amber-50 text-amber-800 border border-amber-200 font-mono text-[10px]">
            SYNTHETIC DEMO
          </span>
        </div>
      </div>

      <div className="flex flex-wrap items-center gap-2 text-xs">
        <form
          onSubmit={(e) => {
            e.preventDefault();
            onGlobalSearchSubmit();
          }}
          className="relative hidden md:block"
        >
          <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2" />
          <input
            type="search"
            value={globalSearch}
            onChange={(e) => onGlobalSearchChange(e.target.value)}
            placeholder={strings.searchPlaceholder}
            aria-label={strings.searchPlaceholder}
            className="pl-8 pr-3 py-1 w-48 lg:w-56 border border-slate-300 rounded-md bg-slate-50 focus:bg-white text-xs focus:ring-2 focus:ring-cyan-600 focus:outline-none"
          />
        </form>

        <div className="hidden sm:flex items-center gap-1 border border-slate-300 rounded-md px-2 py-1 bg-white">
          <Calendar className="w-3.5 h-3.5 text-slate-400" />
          <input
            type="date"
            value={businessDate}
            onChange={(e) => onBusinessDateChange(e.target.value)}
            aria-label={strings.dateLabel}
            className="text-xs font-mono text-slate-700 focus:outline-none bg-transparent"
          />
        </div>

        <select
          value={activeState}
          onChange={(e) => setActiveState(e.target.value as StateCode)}
          aria-label={strings.stateLabel}
          className="px-2 py-1 border border-slate-300 rounded-md bg-white font-medium text-xs"
        >
          <option value="MH">Maharashtra (MH)</option>
          <option value="AP">Andhra Pradesh (AP)</option>
          <option value="TN">Tamil Nadu (TN)</option>
          <option value="MP">Madhya Pradesh (MP)</option>
          <option value="UP">Uttar Pradesh (UP)</option>
        </select>

        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value as LanguageCode)}
          aria-label={strings.languageLabel}
          className="px-2 py-1 border border-slate-300 rounded-md bg-white font-medium text-xs"
        >
          <option value="en-IN">English (en-IN)</option>
          <option value="hi-IN">हिन्दी (hi-IN)</option>
          <option value="te-IN">తెలుగు (te-IN)</option>
          <option value="ta-IN">தமிழ் (ta-IN)</option>
          <option value="mr-IN">मराठी (mr-IN)</option>
        </select>

        <div className="relative">
          <button
            type="button"
            onClick={() => setNotifOpen((v) => !v)}
            aria-label="Operational notifications"
            className="relative p-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-50 text-slate-700"
          >
            <Bell className="w-4 h-4" />
            {criticalCount > 0 && (
              <span className="absolute -top-1 -right-1 w-4 h-4 rounded-full bg-rose-600 text-white text-[9px] font-mono flex items-center justify-center">
                {criticalCount}
              </span>
            )}
          </button>
          {notifOpen && (
            <div className="absolute right-0 mt-1.5 w-80 bg-white border border-slate-200 rounded-lg shadow-xl p-3 space-y-2 z-30">
              <div className="text-xs font-semibold text-slate-900 flex justify-between">
                <span>Operational Notifications</span>
                <span className="font-mono text-[10px] text-slate-500">{exceptions.length} total</span>
              </div>
              <div className="max-h-60 overflow-y-auto space-y-1.5">
                {exceptions.slice(0, 6).map((ex) => (
                  <button
                    key={ex.id}
                    type="button"
                    onClick={() => {
                      onSelectException(ex.target_tab);
                      setNotifOpen(false);
                    }}
                    className="w-full text-left p-2 rounded bg-slate-50 hover:bg-cyan-50/50 border border-slate-200 text-xs"
                  >
                    <div className="font-medium text-slate-900">{ex.title}</div>
                    <div className="text-[11px] text-slate-500">{ex.subtitle}</div>
                  </button>
                ))}
                {exceptions.length === 0 && (
                  <div className="text-xs text-slate-400 py-3 text-center">No active exceptions.</div>
                )}
              </div>
            </div>
          )}
        </div>

        <div className="hidden xl:flex items-center gap-1.5 pl-2 border-l border-slate-200">
          <User className="w-3.5 h-3.5 text-slate-500" />
          <div className="leading-tight">
            <div className="text-[11px] font-medium text-slate-800">{user.username}</div>
            <div className="text-[9px] font-mono text-slate-500">{user.role_code}</div>
          </div>
          <button
            type="button"
            onClick={onLogout}
            title={strings.logout}
            aria-label={strings.logout}
            className="p-1 rounded text-slate-500 hover:text-rose-700 hover:bg-rose-50"
          >
            <LogOut className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    </header>
  );
};
