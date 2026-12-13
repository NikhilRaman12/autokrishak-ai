import React, { useEffect, useState } from 'react';
import { CheckCircle2, HeartPulse, Link2, ShieldCheck, UserPlus, XCircle } from 'lucide-react';
import { api } from '../api';
import { useLocale } from '../context/LocaleContext';
import { useToast } from '../context/ToastContext';
import { formatINR, formatLocaleDate } from '../i18n/translations';
import type {
  AuditEvent,
  HealthInfo,
  LanguageCode,
  ManagedUser,
  OrderRecord,
  StateCode,
  UserProfile,
} from '../types';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';
import { EmptyState, PermissionGuard } from './ui/StateBoxes';
import { StatusBadge } from './ui/StatusBadge';

interface GovernanceAdminViewProps {
  mode: 'approvals' | 'audit' | 'users-roles' | 'integrations' | 'system-health' | 'settings';
  user: UserProfile;
  orders: OrderRecord[];
  auditEvents: AuditEvent[];
  health: HealthInfo | null;
  onRefresh: () => void;
  onSelectOrder: (o: OrderRecord) => void;
}

export const GovernanceAdminView: React.FC<GovernanceAdminViewProps> = ({
  mode,
  user,
  orders,
  auditEvents,
  health,
  onRefresh,
  onSelectOrder,
}) => {
  const { language, setLanguage, activeState, setActiveState, strings } = useLocale();
  const { notify } = useToast();

  const [managedUsers, setManagedUsers] = useState<ManagedUser[]>([]);
  const [rolesCatalog, setRolesCatalog] = useState<Record<string, { name: string; description: string; permissions: string[] }>>({});
  const [newUser, setNewUser] = useState({
    username: '',
    full_name: '',
    email: '',
    phone: '+91-9800000099',
    password: 'ChangePass@2026',
    role_code: 'ORDER_STAFF',
    distributor_id: user.distributor_id || 'DIST-WEST-01',
  });

  const canApprove = user.permissions.includes('orders:approve');
  const canAudit = user.permissions.includes('audit:read');
  const canManageUsers = user.permissions.includes('users:manage');

  useEffect(() => {
    if (mode === 'users-roles' && canManageUsers) {
      void api
        .users()
        .then((res) => {
          setManagedUsers(res.users);
          setRolesCatalog(res.roles);
        })
        .catch(() => {});
    }
  }, [mode, canManageUsers]);

  const pendingOrders = orders.filter((o) => o.status === 'PENDING_APPROVAL');

  const handleDecision = async (orderId: string, decision: 'APPROVED' | 'REJECTED') => {
    try {
      const res = await api.approveOrder(orderId, decision, `${decision} in Governance Approval Queue`);
      notify('success', `Order ${res.order.order_ref} -> ${res.order.status}`);
      onRefresh();
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Approval failed');
    }
  };

  const handleCreateUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.createUser({ ...newUser, preferred_language: language, preferred_state: activeState });
      notify('success', `Created user ${newUser.username}`);
      const refreshed = await api.users();
      setManagedUsers(refreshed.users);
      setNewUser({ ...newUser, username: '', full_name: '', email: '' });
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Failed to create user');
    }
  };

  const savePreferences = async () => {
    try {
      await api.updatePreferences({ preferred_language: language, preferred_state: activeState });
      notify('success', 'Saved user language and state preferences.');
    } catch (err) {
      notify('error', err instanceof Error ? err.message : 'Failed to save preferences');
    }
  };

  const auditCols: DataTableColumn<AuditEvent>[] = [
    {
      key: 'created_at',
      header: 'Timestamp',
      sortable: true,
      sortValue: (r) => r.created_at,
      render: (r) => <span className="font-mono text-[11px] text-slate-600">{formatLocaleDate(r.created_at, language)}</span>,
    },
    {
      key: 'action',
      header: 'Action',
      sortable: true,
      sortValue: (r) => r.action,
      render: (r) => <span className="font-mono font-semibold text-slate-900">{r.action}</span>,
    },
    {
      key: 'entity',
      header: 'Entity',
      render: (r) => <span className="font-mono text-xs">{r.entity_type}:{r.entity_id}</span>,
    },
    {
      key: 'actor',
      header: 'Actor Role',
      render: (r) => <span className="font-mono text-xs text-slate-700">{r.actor_role || 'SYSTEM'}</span>,
    },
    {
      key: 'status',
      header: 'Status',
      render: (r) => <StatusBadge status={r.status} />,
    },
    {
      key: 'corr',
      header: 'Correlation ID',
      render: (r) => <span className="font-mono text-[10px] text-slate-500">{r.correlation_id || '—'}</span>,
    },
  ];

  const groupLabel = ['approvals', 'audit', 'users-roles'].includes(mode) ? strings.groups.governance : strings.groups.system;

  return (
    <div className="space-y-5">
      <PageHeader
        breadcrumbs={[groupLabel, strings.nav[mode]]}
        title={strings.nav[mode]}
        subtitle="Backend-enforced RBAC governance, immutable transaction audit logs, and live platform health."
      />

      {mode === 'approvals' && (
        <PermissionGuard allowed={canApprove}>
          {pendingOrders.length === 0 ? (
            <EmptyState title="Approval Queue Clear" subtitle="No orders are currently awaiting manager approval." />
          ) : (
            <div className="space-y-3">
              {pendingOrders.map((o) => (
                <div key={o.order_id} className="bg-white rounded-lg border border-slate-200 p-4 flex flex-wrap items-center justify-between gap-4">
                  <div className="space-y-1 text-xs">
                    <div className="flex items-center gap-2">
                      <span className="font-mono font-bold text-sm text-slate-900">{o.order_ref}</span>
                      <StatusBadge status={o.status} label={strings.statuses[o.status]} />
                      <span className="font-mono text-[10px] text-slate-500">{o.source_language} • {o.state_code}</span>
                    </div>
                    <div className="text-slate-700 font-medium">{o.dealer_name} ({o.dealer_code}) • {o.delivery_location}</div>
                    <div className="font-mono text-slate-900 font-semibold">Total: {formatINR(o.grand_total_inr)}</div>
                  </div>
                  <div className="flex items-center gap-2 text-xs">
                    <button
                      type="button"
                      onClick={() => onSelectOrder(o)}
                      className="px-3 py-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-50 font-medium"
                    >
                      Inspect
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDecision(o.order_id, 'APPROVED')}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white font-medium"
                    >
                      <CheckCircle2 className="w-3.5 h-3.5" />
                      <span>Approve</span>
                    </button>
                    <button
                      type="button"
                      onClick={() => void handleDecision(o.order_id, 'REJECTED')}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-rose-600 hover:bg-rose-700 text-white font-medium"
                    >
                      <XCircle className="w-3.5 h-3.5" />
                      <span>Reject</span>
                    </button>
                  </div>
                </div>
              ))}
            </div>
          )}
        </PermissionGuard>
      )}

      {mode === 'audit' && (
        <PermissionGuard allowed={canAudit}>
          <DataTable
            rows={auditEvents}
            columns={auditCols}
            rowKey={(r) => r.event_id}
            searchPlaceholder="Search audit events by action, entity, correlation ID..."
            searchPredicate={(r, q) =>
              r.action.toLowerCase().includes(q) ||
              r.entity_id.toLowerCase().includes(q) ||
              (r.correlation_id || '').toLowerCase().includes(q)
            }
          />
        </PermissionGuard>
      )}

      {mode === 'users-roles' && (
        <PermissionGuard allowed={canManageUsers}>
          <div className="space-y-4">
            <form onSubmit={(e) => void handleCreateUser(e)} className="bg-white rounded-lg border border-slate-200 p-4 space-y-2.5 text-xs">
              <div className="flex items-center gap-2 font-semibold text-slate-900">
                <UserPlus className="w-4 h-4 text-cyan-600" />
                <span>Provision User Account</span>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2">
                <input required placeholder="Username" value={newUser.username} onChange={(e) => setNewUser({ ...newUser, username: e.target.value })} className="px-2.5 py-1.5 border border-slate-300 rounded-md" />
                <input required placeholder="Full Name" value={newUser.full_name} onChange={(e) => setNewUser({ ...newUser, full_name: e.target.value })} className="px-2.5 py-1.5 border border-slate-300 rounded-md" />
                <input required type="email" placeholder="Email" value={newUser.email} onChange={(e) => setNewUser({ ...newUser, email: e.target.value })} className="px-2.5 py-1.5 border border-slate-300 rounded-md" />
                <select value={newUser.role_code} onChange={(e) => setNewUser({ ...newUser, role_code: e.target.value })} className="px-2.5 py-1.5 border border-slate-300 rounded-md bg-white font-mono">
                  {Object.keys(rolesCatalog).map((rc) => (
                    <option key={rc} value={rc}>{rc}</option>
                  ))}
                </select>
                <button type="submit" className="px-3 py-1.5 rounded-md bg-[#0b1426] text-white font-medium">Create User</button>
              </div>
            </form>

            <div className="bg-white rounded-lg border border-slate-200 overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3">Username</th>
                    <th className="py-2 px-3">Full Name</th>
                    <th className="py-2 px-3">Role</th>
                    <th className="py-2 px-3">Tenant</th>
                    <th className="py-2 px-3">Pref Lang / State</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {managedUsers.map((u) => (
                    <tr key={u.id}>
                      <td className="py-2 px-3 font-mono font-semibold">{u.username}</td>
                      <td className="py-2 px-3">{u.full_name}</td>
                      <td className="py-2 px-3 font-mono text-cyan-800">{u.role_code}</td>
                      <td className="py-2 px-3 font-mono">{u.distributor_id || 'ALL'}</td>
                      <td className="py-2 px-3 font-mono">{u.preferred_language} / {u.preferred_state}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        </PermissionGuard>
      )}

      {(mode === 'integrations' || mode === 'system-health') && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            <KpiCard
              label="API Service"
              value={health?.status?.toUpperCase() || 'UNKNOWN'}
              tone={health?.status === 'ok' ? 'success' : 'warning'}
              icon={<HeartPulse className="w-4 h-4" />}
            />
            <KpiCard
              label="Database Readiness"
              value={health?.database_ready ? 'CONNECTED' : 'DEGRADED'}
              tone={health?.database_ready ? 'success' : 'critical'}
            />
            <KpiCard
              label="Gemini AI Engine"
              value={health?.gemini.mode || 'ADAPTER'}
              sublabel={`Circuit: ${health?.gemini.circuit_breaker_state || 'CLOSED'}`}
              tone="info"
              icon={<Link2 className="w-4 h-4" />}
            />
            <KpiCard
              label="External Logistics API"
              value="NOT INTEGRATED"
              sublabel="Internal depot tracking only"
            />
          </div>

          <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-2 text-xs">
            <div className="font-semibold text-slate-900">Configured Platform Endpoints & Security Boundaries</div>
            <div className="font-mono text-slate-600 space-y-1">
              <div>Text Extraction Model: {health?.gemini.text_model}</div>
              <div>Live Native Audio Model: {health?.gemini.live_model} ({health?.gemini.voice_name})</div>
              <div>Credentials Storage: Server-side `.env` only (never exposed to browser bundles)</div>
              <div>API Docs: /api/v1/docs (OpenAPI 3)</div>
            </div>
          </div>
        </div>
      )}

      {mode === 'settings' && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3 text-xs">
            <div className="flex items-center gap-2 text-sm font-semibold text-slate-900">
              <ShieldCheck className="w-4 h-4 text-cyan-600" />
              <span>User Language & Regional Preferences</span>
            </div>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
              <div>
                <label className="block text-slate-600 mb-1 font-medium">UI Language (Independent of State)</label>
                <select
                  value={language}
                  onChange={(e) => setLanguage(e.target.value as LanguageCode)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white"
                >
                  <option value="en-IN">English (en-IN)</option>
                  <option value="hi-IN">हिन्दी (hi-IN)</option>
                  <option value="te-IN">తెలుగు (te-IN)</option>
                  <option value="ta-IN">தமிழ் (ta-IN)</option>
                  <option value="mr-IN">मराठी (mr-IN)</option>
                </select>
              </div>
              <div>
                <label className="block text-slate-600 mb-1 font-medium">Default State Context</label>
                <select
                  value={activeState}
                  onChange={(e) => setActiveState(e.target.value as StateCode)}
                  className="w-full px-3 py-2 border border-slate-300 rounded-md bg-white"
                >
                  <option value="MH">Maharashtra (MH)</option>
                  <option value="AP">Andhra Pradesh (AP)</option>
                  <option value="TN">Tamil Nadu (TN)</option>
                  <option value="MP">Madhya Pradesh (MP)</option>
                  <option value="UP">Uttar Pradesh (UP)</option>
                </select>
              </div>
            </div>
            <button
              type="button"
              onClick={() => void savePreferences()}
              className="px-4 py-2 rounded-md bg-[#0b1426] text-white font-medium"
            >
              Save Preferences
            </button>
          </div>

          <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3 text-xs">
            <div className="text-sm font-semibold text-slate-900">Active Role Permissions ({user.role_code})</div>
            <div className="flex flex-wrap gap-1.5">
              {user.permissions.map((p) => (
                <span key={p} className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 font-mono text-[11px] text-slate-700">
                  {p}
                </span>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
