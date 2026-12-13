import React, { useState } from 'react';
import { BookOpen, Sprout } from 'lucide-react';
import { useLocale } from '../context/LocaleContext';
import type { CropCalendarRecord, StateCode, StateConfig, StateCropProfile } from '../types';
import { PageHeader } from './ui/PageHeader';
import { StatusBadge } from './ui/StatusBadge';

interface CropStateViewProps {
  states: StateConfig[];
  districts: Array<{ id: string; state_code: StateCode; name: string; district_stats_status: string }>;
  profiles: StateCropProfile[];
  calendars: CropCalendarRecord[];
  sources: Array<{ id: string; title: string; publisher: string; publication_year: number; url_or_citation: string; scope_notes: string }>;
  activeState: StateCode;
}

export const CropStateView: React.FC<CropStateViewProps> = ({
  states,
  districts,
  profiles,
  calendars,
  sources,
  activeState,
}) => {
  const { strings } = useLocale();
  const [stateFilter, setStateFilter] = useState<'ALL' | StateCode>(activeState);

  const visibleProfiles = profiles.filter((p) => stateFilter === 'ALL' || p.state_code === stateFilter);
  const visibleCalendars = calendars.filter((c) => stateFilter === 'ALL' || c.state_code === stateFilter);
  const visibleDistricts = districts.filter((d) => stateFilter === 'ALL' || d.state_code === stateFilter);

  return (
    <div className="space-y-4">
      <PageHeader
        breadcrumbs={[strings.groups.intelligence, strings.nav['regional-insights']]}
        title={strings.nav['regional-insights']}
        subtitle="Authoritative state-crop significance and ICAR/NHB seasonal calendars. District-level rankings are marked UNAVAILABLE where unverified."
        actions={
          <select
            value={stateFilter}
            onChange={(e) => setStateFilter(e.target.value as 'ALL' | StateCode)}
            aria-label="Filter by state"
            className="px-3 py-1.5 text-xs border border-slate-300 rounded-md bg-white font-medium"
          >
            <option value="ALL">All 5 States</option>
            {states.map((s) => (
              <option key={s.code} value={s.code}>{s.name} ({s.code})</option>
            ))}
          </select>
        }
      />

      <div className="bg-white rounded-lg border border-slate-200 overflow-x-auto">
        <div className="px-4 py-3 border-b border-slate-200 flex items-center gap-2 text-sm font-semibold text-slate-900">
          <Sprout className="w-4 h-4 text-cyan-600" />
          <span>State × Crop Official Significance Matrix</span>
        </div>
        <table className="w-full text-xs text-left">
          <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
            <tr>
              <th className="py-2 px-3">State</th>
              <th className="py-2 px-3">Crop</th>
              <th className="py-2 px-3">Significance</th>
              <th className="py-2 px-3">Supported</th>
              <th className="py-2 px-3">District Stats</th>
              <th className="py-2 px-3">Source & Confidence</th>
              <th className="py-2 px-3">Notes</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-slate-100">
            {visibleProfiles.map((p) => (
              <tr key={p.id} className="hover:bg-slate-50">
                <td className="py-2 px-3 font-medium">{p.state_name} ({p.state_code})</td>
                <td className="py-2 px-3 font-semibold">{p.crop_name}</td>
                <td className="py-2 px-3">
                  <StatusBadge
                    status={p.significance_level}
                    tone={
                      p.significance_level === 'MAJOR'
                        ? 'success'
                        : p.significance_level === 'MODERATE'
                        ? 'info'
                        : p.significance_level === 'MINOR'
                        ? 'warning'
                        : 'neutral'
                    }
                  />
                </td>
                <td className="py-2 px-3 font-mono">{p.is_supported ? 'YES' : 'NO'}</td>
                <td className="py-2 px-3 font-mono text-[10px] text-slate-500">{p.district_ranking_status}</td>
                <td className="py-2 px-3">
                  <div className="font-medium text-slate-800">{p.source_title} ({p.source_publication_year})</div>
                  <div className="font-mono text-[10px] text-slate-500">{p.data_confidence} • {p.verification_status}</div>
                </td>
                <td className="py-2 px-3 text-slate-600 max-w-xs">{p.notes}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        <div className="lg:col-span-2 bg-white rounded-lg border border-slate-200 overflow-x-auto">
          <div className="px-4 py-3 border-b border-slate-200 text-sm font-semibold text-slate-900">
            Seasonal Crop Calendars (Sowing / Growing / Harvest)
          </div>
          <table className="w-full text-xs text-left">
            <thead className="bg-slate-50 text-slate-600 border-b border-slate-200">
              <tr>
                <th className="py-2 px-3">State / Crop</th>
                <th className="py-2 px-3">Season</th>
                <th className="py-2 px-3">Sowing</th>
                <th className="py-2 px-3">Growing</th>
                <th className="py-2 px-3">Harvest</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100">
              {visibleCalendars.map((c) => (
                <tr key={c.id}>
                  <td className="py-2 px-3 font-medium">{c.state_code} — {c.crop_name}</td>
                  <td className="py-2 px-3 font-mono">{c.season}</td>
                  <td className="py-2 px-3">{c.sowing_window}</td>
                  <td className="py-2 px-3">{c.growing_window}</td>
                  <td className="py-2 px-3">{c.harvest_window}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="bg-white rounded-lg border border-slate-200 p-4 space-y-3">
          <div className="text-sm font-semibold text-slate-900">Configured Districts</div>
          <div className="space-y-1.5 max-h-56 overflow-y-auto text-xs">
            {visibleDistricts.map((d) => (
              <div key={d.id} className="flex items-center justify-between p-2 rounded bg-slate-50 border border-slate-200">
                <span className="font-medium text-slate-800">{d.name} ({d.state_code})</span>
                <span className="font-mono text-[10px] text-slate-500">Stats: {d.district_stats_status}</span>
              </div>
            ))}
          </div>

          <div className="pt-2 border-t border-slate-100 space-y-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-800">
              <BookOpen className="w-3.5 h-3.5 text-cyan-600" />
              <span>Authoritative Sources</span>
            </div>
            {sources.map((s) => (
              <div key={s.id} className="text-[11px] text-slate-600">
                <span className="font-semibold text-slate-800">{s.title} ({s.publication_year}):</span> {s.publisher}
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
