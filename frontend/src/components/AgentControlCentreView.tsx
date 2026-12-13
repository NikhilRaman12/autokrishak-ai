import React, { useState } from 'react';
import { Bot, CheckCircle2, Cpu, Globe, XCircle } from 'lucide-react';
import { useLocale } from '../context/LocaleContext';
import { formatLocaleDate } from '../i18n/translations';
import type { AgentTelemetry, AgentTraceItem, HealthInfo } from '../types';
import { ChartContainer, HorizontalBarChart } from './ui/Charts';
import { DataTable, type DataTableColumn } from './ui/DataTable';
import { DetailDrawer } from './ui/DetailDrawer';
import { KpiCard } from './ui/KpiCard';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface AgentControlCentreViewProps {
  telemetry: AgentTelemetry | null;
  health: HealthInfo | null;
  focusMode: 'agent-control' | 'agent-traces' | 'voice-analytics';
  loading?: boolean;
}

const WORKFLOW_STAGES = [
  'ConversationInputNode',
  'LanguageDetectionNode',
  'IntentRecognitionNode',
  'OrderExtractionNode',
  'ProductResolutionNode',
  'MissingFieldDetectionNode',
  'DealerPolicyValidationNode',
  'InventoryValidationNode',
  'PricingValidationNode',
  'ClarificationNode',
  'ApprovalNode',
  'OrderExecutionNode',
  'AuditNode',
];

export const AgentControlCentreView: React.FC<AgentControlCentreViewProps> = ({
  telemetry,
  health,
  focusMode,
  loading = false,
}) => {
  const { language, strings } = useLocale();
  const [selectedTrace, setSelectedTrace] = useState<AgentTraceItem | null>(null);

  const s = telemetry?.summary;
  const nodeMap = new Map((telemetry?.node_statistics || []).map((n) => [n.node, n.count]));

  const traceCols: DataTableColumn<AgentTraceItem>[] = [
    {
      key: 'trace_id',
      header: 'Trace ID',
      sortable: true,
      sortValue: (r) => r.trace_id,
      render: (r) => <span className="font-mono font-semibold text-cyan-800">{r.trace_id}</span>,
    },
    {
      key: 'conversation_id',
      header: 'Conversation',
      render: (r) => <span className="font-mono text-xs text-slate-700">{r.conversation_id}</span>,
    },
    {
      key: 'lang',
      header: 'Language / Channel',
      render: (r) => (
        <span className="font-mono text-xs">{r.detected_language} • {r.channel}</span>
      ),
    },
    {
      key: 'dealer',
      header: 'Dealer / State',
      render: (r) => <span className="font-mono text-xs">{r.dealer_code || '—'} / {r.state_code || '—'}</span>,
    },
    {
      key: 'node',
      header: 'Terminal Node',
      render: (r) => <StatusBadge status={r.current_node} />,
    },
    {
      key: 'steps',
      header: 'Steps',
      align: 'right',
      render: (r) => <span className="font-mono">{r.node_count}</span>,
    },
    {
      key: 'created_at',
      header: 'Timestamp',
      sortable: true,
      sortValue: (r) => r.created_at,
      render: (r) => <span className="text-xs text-slate-600">{formatLocaleDate(r.created_at, language)}</span>,
    },
  ];

  return (
    <div className="space-y-5">
      <PageHeader
        breadcrumbs={[strings.groups.aiPlatform, strings.nav[focusMode]]}
        title={strings.nav[focusMode]}
        subtitle="AI agent execution telemetry, workflow node states, language distribution, and sanitized trace inspection. Deterministic services own all commercial commits."
        freshness={telemetry?.generated_at ? `Snapshot ${telemetry.generated_at.slice(11, 19)} UTC` : 'Live DB'}
      />

      <div className="grid grid-cols-2 sm:grid-cols-3 2xl:grid-cols-6 gap-3">
        <KpiCard loading={loading} label="Conversations" value={s?.total_conversations ?? 0} icon={<Bot className="w-4 h-4" />} />
        <KpiCard loading={loading} label="Total Executions" value={s?.total_executions ?? 0} icon={<Cpu className="w-4 h-4" />} />
        <KpiCard loading={loading} label="Successful" value={s?.successful_executions ?? 0} tone="success" icon={<CheckCircle2 className="w-4 h-4" />} />
        <KpiCard loading={loading} label="Failed" value={s?.failed_executions ?? 0} tone={s && s.failed_executions > 0 ? 'critical' : 'success'} icon={<XCircle className="w-4 h-4" />} />
        <KpiCard loading={loading} label="Node Error Rate" value={`${s?.node_error_rate_pct ?? 0}%`} />
        <KpiCard
          loading={loading}
          label="Gemini Engine"
          value={health?.gemini.mode === 'GEMINI_ENABLED' ? 'GEMINI' : 'ADAPTER'}
          sublabel={`${health?.gemini.mode || 'ADAPTER'} • CB: ${health?.gemini.circuit_breaker_state || 'CLOSED'}`}
          tone="info"
          icon={<Globe className="w-4 h-4" />}
        />
      </div>

      {/* Model & Pipeline Stage Visibility */}
      <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900">13-Node Orchestration Pipeline Stage Telemetry</h2>
            <p className="text-[11px] text-slate-500">
              Text Model: <span className="font-mono">{telemetry?.models.text_model || health?.gemini.text_model}</span> • Live Audio Model: <span className="font-mono">{telemetry?.models.live_model || health?.gemini.live_model}</span>
            </p>
          </div>
          <span className="font-mono text-[10px] px-2 py-0.5 rounded bg-slate-100 text-slate-600">
            Total Node Transitions: {s?.total_node_steps ?? 0}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-2.5 text-xs">
          {WORKFLOW_STAGES.map((stage, idx) => (
            <div key={stage} className="p-2.5 rounded-md border border-slate-200 bg-slate-50/70 flex items-center justify-between gap-2">
              <div className="min-w-0">
                <div className="text-[10px] font-mono text-slate-400">Stage {idx + 1}</div>
                <div className="font-mono text-[11px] font-medium text-slate-900 break-words" title={stage}>{stage}</div>
              </div>
              <span className="shrink-0 px-1.5 py-0.5 rounded bg-cyan-50 text-cyan-800 border border-cyan-200 font-mono text-[11px] font-semibold">
                {nodeMap.get(stage) ?? 0}
              </span>
            </div>
          ))}
        </div>
      </div>

      {(focusMode === 'agent-control' || focusMode === 'voice-analytics') && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          <ChartContainer
            title="Spoken / Input Language Distribution"
            subtitle="Detected input languages across persisted conversations"
            sourceMeta="conversations.detected_language"
            loading={loading}
          >
            <HorizontalBarChart
              items={(telemetry?.language_distribution || []).map((l) => ({
                key: l.language_code,
                label: l.language_code,
                count: l.count,
              }))}
              unitLabel="sessions"
            />
          </ChartContainer>

          <ChartContainer
            title="Workflow Node & Tool Execution Counts"
            subtitle="Observed invocations across persisted agent traces"
            sourceMeta="conversation_messages.metadata_json"
            loading={loading}
          >
            <HorizontalBarChart
              items={(telemetry?.node_statistics || []).slice(0, 8).map((n) => ({
                key: n.node,
                label: n.node,
                count: n.count,
              }))}
              unitLabel="runs"
            />
          </ChartContainer>
        </div>
      )}

      {/* Execution Traces Table */}
      <div className="space-y-2">
        <h2 className="text-sm font-semibold text-slate-900">Sanitized Agent Execution Traces</h2>
        <DataTable
          rows={telemetry?.traces || []}
          columns={traceCols}
          rowKey={(r) => r.trace_id}
          loading={loading}
          onRowClick={(t) => setSelectedTrace(t)}
          selectedRowKey={selectedTrace?.trace_id || null}
          searchPlaceholder="Search traces by conversation ID, dealer, language..."
          searchPredicate={(r, q) =>
            r.trace_id.toLowerCase().includes(q) ||
            r.conversation_id.toLowerCase().includes(q) ||
            r.detected_language.toLowerCase().includes(q) ||
            (r.dealer_code || '').toLowerCase().includes(q)
          }
        />
      </div>

      <DetailDrawer
        open={Boolean(selectedTrace)}
        onClose={() => setSelectedTrace(null)}
        title={selectedTrace ? `Execution Trace ${selectedTrace.trace_id}` : ''}
        subtitle={selectedTrace ? `${selectedTrace.conversation_id} • ${selectedTrace.detected_language}` : ''}
      >
        {selectedTrace && (
          <div className="space-y-3 text-xs">
            <div className="p-3 rounded-md bg-slate-50 border border-slate-200 font-mono space-y-1">
              <div>Channel: {selectedTrace.channel}</div>
              <div>Dealer: {selectedTrace.dealer_code || 'Unassigned'} • State: {selectedTrace.state_code || '—'}</div>
              <div>Terminal Node: {selectedTrace.current_node}</div>
            </div>
            <h3 className="font-semibold text-slate-800 uppercase tracking-wider text-[11px]">Node Execution Steps</h3>
            <div className="space-y-2">
              {selectedTrace.nodes.map((n, i) => (
                <div key={i} className="p-2.5 rounded-md border border-slate-200 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-semibold text-slate-900">{n.node}</span>
                    <StatusBadge status={n.status} />
                  </div>
                  <pre className="text-[10px] font-mono text-slate-600 bg-slate-50 p-2 rounded overflow-x-auto">
                    {JSON.stringify(n, null, 2)}
                  </pre>
                </div>
              ))}
            </div>
          </div>
        )}
      </DetailDrawer>
    </div>
  );
};
