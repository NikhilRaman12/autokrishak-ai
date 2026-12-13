import React from 'react';
import {
  Activity,
  BarChart3,
  Bot,
  Briefcase,
  CheckSquare,
  ChevronLeft,
  ChevronRight,
  ClipboardList,
  Cpu,
  FileSearch,
  Globe,
  HeartPulse,
  IndianRupee,
  LayoutDashboard,
  Link2,
  LogOut,
  Mic,
  Package,
  Radio,
  Settings,
  ShieldCheck,
  Truck,
  Users,
  Warehouse,
} from 'lucide-react';
import type { UiStrings } from '../i18n/translations';
import type { NavTab, UserProfile } from '../types';

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  user: UserProfile;
  strings: UiStrings;
  liveConnected: boolean;
  geminiConfigured: boolean;
  collapsed: boolean;
  onToggleCollapse: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
  onLogout: () => void;
}

interface NavGroup {
  title: string;
  items: Array<{
    id: NavTab;
    label: string;
    icon: React.ComponentType<{ className?: string }>;
    visible: boolean;
  }>;
}

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  user,
  strings,
  liveConnected,
  geminiConfigured,
  collapsed,
  onToggleCollapse,
  mobileOpen,
  onCloseMobile,
  onLogout,
}) => {
  const perms = new Set(user.permissions);

  const groups: NavGroup[] = [
    {
      title: strings.groups.overview,
      items: [
        { id: 'command-centre', label: strings.nav['command-centre'], icon: LayoutDashboard, visible: true },
        { id: 'business-overview', label: strings.nav['business-overview'], icon: Briefcase, visible: true },
      ],
    },
    {
      title: strings.groups.operations,
      items: [
        { id: 'orders', label: strings.nav.orders, icon: ClipboardList, visible: perms.has('orders:read') },
        { id: 'voice', label: strings.nav.voice, icon: Mic, visible: perms.has('conversations:use') },
        { id: 'inventory', label: strings.nav.inventory, icon: Warehouse, visible: perms.has('inventory:read') },
        { id: 'catalogue', label: strings.nav.catalogue, icon: Package, visible: perms.has('products:read') },
        { id: 'pricing-credit', label: strings.nav['pricing-credit'], icon: IndianRupee, visible: perms.has('pricing:read') },
        { id: 'fulfilment', label: strings.nav.fulfilment, icon: Truck, visible: perms.has('fulfilment:read') },
        { id: 'dealers', label: strings.nav.dealers, icon: Users, visible: perms.has('dealers:read') || user.role_code === 'RETAILER' },
      ],
    },
    {
      title: strings.groups.intelligence,
      items: [
        { id: 'analytics', label: strings.nav.analytics, icon: BarChart3, visible: perms.has('analytics:read') },
        { id: 'regional-insights', label: strings.nav['regional-insights'], icon: Globe, visible: true },
      ],
    },
    {
      title: strings.groups.aiPlatform,
      items: [
        { id: 'agent-control', label: strings.nav['agent-control'], icon: Bot, visible: perms.has('analytics:read') },
        { id: 'agent-traces', label: strings.nav['agent-traces'], icon: Cpu, visible: perms.has('analytics:read') },
        { id: 'voice-analytics', label: strings.nav['voice-analytics'], icon: Radio, visible: perms.has('analytics:read') },
      ],
    },
    {
      title: strings.groups.governance,
      items: [
        { id: 'approvals', label: strings.nav.approvals, icon: CheckSquare, visible: perms.has('orders:approve') },
        { id: 'audit', label: strings.nav.audit, icon: FileSearch, visible: perms.has('audit:read') },
        { id: 'users-roles', label: strings.nav['users-roles'], icon: ShieldCheck, visible: perms.has('users:manage') },
      ],
    },
    {
      title: strings.groups.system,
      items: [
        { id: 'integrations', label: strings.nav.integrations, icon: Link2, visible: true },
        { id: 'system-health', label: strings.nav['system-health'], icon: HeartPulse, visible: true },
        { id: 'settings', label: strings.nav.settings, icon: Settings, visible: true },
      ],
    },
  ];

  const handleSelect = (tab: NavTab) => {
    onSelectTab(tab);
    onCloseMobile();
  };

  return (
    <>
      {mobileOpen && (
        <div
          className="fixed inset-0 z-30 bg-slate-950/50 lg:hidden"
          onClick={onCloseMobile}
          aria-hidden="true"
        />
      )}
      <aside
        className={`fixed lg:static inset-y-0 left-0 z-40 bg-[#0b1426] text-slate-100 flex flex-col border-r border-slate-800 transition-all duration-200 ${
          collapsed ? 'w-16' : 'w-64'
        } ${mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'}`}
        aria-label="Primary Sidebar Navigation"
      >
        <div className="px-3.5 py-3.5 border-b border-slate-800/80 flex items-center justify-between gap-2">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 rounded-lg bg-cyan-500/15 border border-cyan-400/30 flex items-center justify-center shrink-0">
              <Activity className="w-4 h-4 text-cyan-400" />
            </div>
            {!collapsed && (
              <div className="min-w-0">
                <div className="font-semibold tracking-tight text-sm text-white truncate">{strings.appName}</div>
                <div className="text-[10px] text-slate-400 leading-tight truncate">{strings.appSubtitle}</div>
              </div>
            )}
          </div>
          <button
            type="button"
            onClick={onToggleCollapse}
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden lg:inline-flex p-1 rounded text-slate-400 hover:text-white hover:bg-slate-800"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 px-2.5 py-3 space-y-4 overflow-y-auto">
          {groups.map((grp) => {
            const visibleItems = grp.items.filter((i) => i.visible);
            if (visibleItems.length === 0) return null;
            return (
              <div key={grp.title} className="space-y-1">
                {!collapsed && (
                  <div className="px-2.5 text-[10px] font-semibold tracking-wider uppercase text-slate-500">
                    {grp.title}
                  </div>
                )}
                {visibleItems.map((item) => {
                  const Icon = item.icon;
                  const active = activeTab === item.id;
                  return (
                    <button
                      key={item.id}
                      type="button"
                      onClick={() => handleSelect(item.id)}
                      title={collapsed ? item.label : undefined}
                      aria-current={active ? 'page' : undefined}
                      className={`w-full flex items-center gap-2.5 px-2.5 py-1.5 rounded-md text-[13px] font-medium transition-colors text-left ${
                        active
                          ? 'bg-cyan-600 text-white shadow-xs'
                          : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
                      }`}
                    >
                      <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-white' : 'text-cyan-400/80'}`} />
                      {!collapsed && <span className="truncate flex-1">{item.label}</span>}
                      {item.id === 'voice' && liveConnected && (
                        <span className="w-2 h-2 rounded-full bg-emerald-400 shrink-0" title="Live Connected" />
                      )}
                    </button>
                  );
                })}
              </div>
            );
          })}
        </nav>

        <div className="p-2.5 border-t border-slate-800 space-y-2 text-xs">
          {!collapsed && (
            <div className="rounded-md bg-slate-900/90 border border-slate-800 p-2 space-y-1">
              <div className="flex items-center justify-between">
                <span className="text-[11px] text-slate-400">AI Engine</span>
                <span
                  className={`px-1.5 py-0.5 rounded font-mono text-[10px] ${
                    liveConnected
                      ? 'bg-emerald-500/20 text-emerald-300 border border-emerald-500/30'
                      : geminiConfigured
                      ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                      : 'bg-slate-700 text-slate-300'
                  }`}
                >
                  {liveConnected ? 'LIVE_AUDIO' : geminiConfigured ? 'READY' : 'ADAPTER'}
                </span>
              </div>
              <div className="text-[11px] text-slate-300 truncate">{user.full_name}</div>
              <div className="flex items-center justify-between text-[10px] font-mono text-cyan-300">
                <span>{user.role_code}</span>
                <span>{user.distributor_id || 'GLOBAL'}</span>
              </div>
            </div>
          )}

          <button
            type="button"
            onClick={onLogout}
            title={collapsed ? strings.logout : undefined}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-1.5 rounded-md bg-slate-800 hover:bg-slate-700 text-slate-200 font-medium text-xs"
          >
            <LogOut className="w-3.5 h-3.5 shrink-0" />
            {!collapsed && <span>{strings.logout}</span>}
          </button>
        </div>
      </aside>
    </>
  );
};
