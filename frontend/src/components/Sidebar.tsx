import React from 'react';
import {
  LayoutDashboard,
  Mic,
  Users,
  Package,
  Warehouse,
  Truck,
  FileText,
  Calculator,
  Sprout,
  Settings,
} from 'lucide-react';
import type { NavTab } from '../types';

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  liveConnected: boolean;
  apiKeyConfigured: boolean;
  onOpenSettings: () => void;
}

const NAV_ITEMS: Array<{ id: NavTab; label: string; icon: React.ComponentType<{ className?: string }> }> = [
  { id: 'dashboard', label: 'Operations Dashboard', icon: LayoutDashboard },
  { id: 'voice', label: 'Live Voice Order Desk', icon: Mic },
  { id: 'dealers', label: 'Dealer Management', icon: Users },
  { id: 'catalogue', label: 'Product Catalogue', icon: Package },
  { id: 'inventory', label: 'Inventory & Stock', icon: Warehouse },
  { id: 'orders', label: 'Orders & Dispatch', icon: Truck },
  { id: 'audit', label: 'Transaction Audit', icon: FileText },
  { id: 'roi', label: 'Unit Economics & ROI', icon: Calculator },
];

export const Sidebar: React.FC<SidebarProps> = ({
  activeTab,
  onSelectTab,
  liveConnected,
  apiKeyConfigured,
  onOpenSettings,
}) => {
  return (
    <aside className="w-64 shrink-0 bg-[#113d22] text-white flex flex-col border-r border-[#0d2f1a]">
      <div className="px-5 py-5 border-b border-white/10">
        <div className="flex items-center gap-2.5">
          <div className="w-9 h-9 rounded-lg bg-[#1d6338] border border-emerald-400/30 flex items-center justify-center">
            <Sprout className="w-5 h-5 text-emerald-200" />
          </div>
          <div>
            <div className="font-semibold tracking-tight text-base text-white">AUTO-KRISHAK</div>
            <div className="text-[11px] text-emerald-200/80 leading-tight">Agri-Input Operations</div>
          </div>
        </div>
      </div>

      <nav className="flex-1 px-3 py-4 space-y-1 overflow-y-auto">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          const active = activeTab === item.id;
          return (
            <button
              key={item.id}
              onClick={() => onSelectTab(item.id)}
              className={`w-full flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm font-medium transition-colors text-left ${
                active
                  ? 'bg-white text-[#113d22] shadow-sm'
                  : 'text-emerald-100/90 hover:bg-white/10 hover:text-white'
              }`}
            >
              <Icon className={`w-4 h-4 shrink-0 ${active ? 'text-[#166534]' : 'text-emerald-300'}`} />
              <span className="truncate">{item.label}</span>
              {item.id === 'voice' && liveConnected && (
                <span className="ml-auto w-2 h-2 rounded-full bg-emerald-400" title="Gemini Live Connected" />
              )}
            </button>
          );
        })}
      </nav>

      <div className="p-4 border-t border-white/10 space-y-3 text-xs">
        <div className="rounded-lg bg-black/20 p-3 space-y-1.5">
          <div className="flex items-center justify-between">
            <span className="text-emerald-200/80">Gemini Live Audio</span>
            <span
              className={`px-2 py-0.5 rounded font-medium text-[10px] ${
                liveConnected
                  ? 'bg-emerald-500/20 text-emerald-200 border border-emerald-400/30'
                  : apiKeyConfigured
                  ? 'bg-amber-500/20 text-amber-200 border border-amber-400/30'
                  : 'bg-slate-500/30 text-slate-200 border border-white/10'
              }`}
            >
              {liveConnected ? 'LIVE' : apiKeyConfigured ? 'READY' : 'DEMO ONLY'}
            </span>
          </div>
          <div className="text-[11px] text-emerald-100/60">
            {liveConnected
              ? '16kHz/24kHz PCM stream active'
              : apiKeyConfigured
              ? 'API key detected; start on Voice Desk'
              : 'No API key; deterministic demo active'}
          </div>
        </div>

        <button
          onClick={onOpenSettings}
          className="w-full flex items-center justify-center gap-2 px-3 py-2 rounded-lg bg-white/10 hover:bg-white/15 text-emerald-100 font-medium transition-colors"
        >
          <Settings className="w-3.5 h-3.5" />
          <span>Voice & API Settings</span>
        </button>
      </div>
    </aside>
  );
};
