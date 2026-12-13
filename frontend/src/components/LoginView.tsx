import React, { useState } from 'react';
import { Activity, Lock, ShieldCheck, UserCheck } from 'lucide-react';
import { api, setStoredTokens } from '../api';
import { TRANSLATIONS } from '../i18n/translations';
import type { LanguageCode, UserProfile } from '../types';

interface LoginViewProps {
  language: LanguageCode;
  onLanguageChange: (lang: LanguageCode) => void;
  onAuthenticated: (user: UserProfile) => void;
  sessionNotice?: string | null;
}

const DEMO_ACCOUNTS: Array<{
  username: string;
  label: string;
  role: string;
  scope: string;
}> = [
  { username: 'west.manager', label: 'West Distributor Manager (MH/MP)', role: 'DISTRIBUTOR_MANAGER', scope: 'DIST-WEST-01' },
  { username: 'south.manager', label: 'South Distributor Manager (AP/TN)', role: 'DISTRIBUTOR_MANAGER', scope: 'DIST-SOUTH-01' },
  { username: 'north.manager', label: 'North Distributor Manager (UP)', role: 'DISTRIBUTOR_MANAGER', scope: 'DIST-NORTH-01' },
  { username: 'west.staff', label: 'Order Processing Staff', role: 'ORDER_STAFF', scope: 'DIST-WEST-01' },
  { username: 'retailer.ap', label: 'Retailer (Guntur, AP — Telugu)', role: 'RETAILER', scope: 'DLR-104' },
  { username: 'retailer.mh', label: 'Retailer (Nashik, MH — Marathi)', role: 'RETAILER', scope: 'DLR-101' },
  { username: 'platform.admin', label: 'Platform Administrator', role: 'PLATFORM_ADMIN', scope: 'Global Config' },
];

export const LoginView: React.FC<LoginViewProps> = ({
  language,
  onLanguageChange,
  onAuthenticated,
  sessionNotice,
}) => {
  const strings = TRANSLATIONS[language];
  const [username, setUsername] = useState('west.manager');
  const [password, setPassword] = useState('DemoPass@2026');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const performLogin = async (u: string, p: string) => {
    setError(null);
    setBusy(true);
    try {
      const res = await api.login(u, p);
      setStoredTokens(res.access_token, res.refresh_token);
      onAuthenticated(res.user);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="min-h-screen bg-[#0b1426] flex flex-col justify-center items-center p-4">
      <div className="w-full max-w-4xl grid md:grid-cols-2 bg-white rounded-xl shadow-2xl overflow-hidden border border-slate-800/40">
        <div className="bg-[#111c33] text-slate-100 p-8 flex flex-col justify-between">
          <div className="space-y-4">
            <div className="flex items-center gap-3">
              <div className="w-10 h-10 rounded-lg bg-cyan-500/20 border border-cyan-400/30 flex items-center justify-center">
                <Activity className="w-6 h-6 text-cyan-400" />
              </div>
              <div>
                <h1 className="text-lg font-bold tracking-tight text-white">{strings.appName}</h1>
                <p className="text-xs text-cyan-300">{strings.appSubtitle}</p>
              </div>
            </div>
            <p className="text-sm text-slate-300 leading-relaxed">{strings.loginSubtitle}</p>
            <div className="space-y-2 pt-2 text-xs text-slate-300">
              <div className="flex items-center gap-2">
                <ShieldCheck className="w-4 h-4 text-cyan-400 shrink-0" />
                <span>Deterministic Decimal pricing, inventory reservation & idempotency</span>
              </div>
              <div className="flex items-center gap-2">
                <UserCheck className="w-4 h-4 text-cyan-400 shrink-0" />
                <span>Authorized human approval required before stock commitment</span>
              </div>
            </div>
          </div>

          <div className="pt-6 border-t border-slate-800 space-y-2">
            <label className="block text-[11px] uppercase tracking-wider text-slate-400 font-semibold">
              {strings.languageLabel}
            </label>
            <div className="flex flex-wrap gap-1.5">
              {(
                [
                  ['en-IN', 'English'],
                  ['hi-IN', 'हिन्दी'],
                  ['te-IN', 'తెలుగు'],
                  ['ta-IN', 'தமிழ்'],
                  ['mr-IN', 'मराठी'],
                ] as Array<[LanguageCode, string]>
              ).map(([code, label]) => (
                <button
                  key={code}
                  type="button"
                  onClick={() => onLanguageChange(code)}
                  className={`px-2.5 py-1 rounded text-xs font-medium transition-colors ${
                    language === code ? 'bg-cyan-600 text-white' : 'bg-slate-800 text-slate-300 hover:bg-slate-700'
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>

        <div className="p-8 space-y-5">
          <div>
            <h2 className="text-xl font-semibold text-slate-900">{strings.loginTitle}</h2>
            <p className="text-xs text-slate-500 mt-1">Sign in with your distributor or retailer credentials.</p>
          </div>

          {sessionNotice && (
            <div className="p-3 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-800">
              {sessionNotice}
            </div>
          )}

          {error && (
            <div role="alert" className="p-3 rounded-lg bg-rose-50 border border-rose-200 text-xs text-rose-700">
              {error}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void performLogin(username, password);
            }}
            className="space-y-4"
          >
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Username or Email</label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                required
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-cyan-600 focus:outline-none"
              />
            </div>
            <div>
              <label className="block text-xs font-medium text-slate-700 mb-1">Password</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                required
                className="w-full px-3 py-2 border border-slate-300 rounded-lg text-sm focus:ring-2 focus:ring-cyan-600 focus:outline-none"
              />
            </div>
            <button
              type="submit"
              disabled={busy}
              className="w-full flex items-center justify-center gap-2 py-2.5 px-4 rounded-lg bg-[#0b1426] hover:bg-slate-800 text-white text-sm font-medium disabled:opacity-60"
            >
              <Lock className="w-4 h-4" />
              <span>{busy ? 'Authenticating...' : strings.signIn}</span>
            </button>
          </form>

          <div className="border-t border-slate-200 pt-4 space-y-2">
            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500">
                Synthetic Demo Accounts
              </span>
              <span className="text-[10px] font-mono bg-amber-50 text-amber-800 border border-amber-200 px-1.5 py-0.5 rounded">
                DEMO ONLY
              </span>
            </div>
            <div className="grid grid-cols-1 gap-1.5 max-h-44 overflow-y-auto pr-1">
              {DEMO_ACCOUNTS.map((acc) => (
                <button
                  key={acc.username}
                  type="button"
                  onClick={() => {
                    setUsername(acc.username);
                    setPassword('DemoPass@2026');
                    void performLogin(acc.username, 'DemoPass@2026');
                  }}
                  className="flex items-center justify-between px-3 py-1.5 rounded-lg border border-slate-200 hover:border-cyan-500 hover:bg-cyan-50/40 text-left text-xs transition-colors"
                >
                  <div>
                    <div className="font-medium text-slate-800">{acc.label}</div>
                    <div className="text-[10px] font-mono text-slate-500">{acc.username}</div>
                  </div>
                  <span className="text-[10px] font-mono px-1.5 py-0.5 rounded bg-slate-100 text-slate-700">
                    {acc.scope}
                  </span>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
