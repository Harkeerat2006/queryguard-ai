import React from 'react'
import { AlertCircle, CheckCircle2, Loader2, Database } from 'lucide-react'

const SEVERITY_STYLE = {
  CRITICAL: { dot: 'bg-[#EF4444]', text: 'text-[#EF4444]', badge: 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444]' },
  HIGH: { dot: 'bg-[#F59E0B]', text: 'text-[#F59E0B]', badge: 'border-[#F59E0B]/40 bg-[#F59E0B]/10 text-[#F59E0B]' },
  MEDIUM: { dot: 'bg-[#06B6D4]', text: 'text-[#06B6D4]', badge: 'border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#06B6D4]' },
  LOW: { dot: 'bg-[#A1A1AA]', text: 'text-[#A1A1AA]', badge: 'border-[#27272A] bg-[#09090B] text-[#A1A1AA]' },
}

const STATUS_STYLE = {
  OPEN: { label: 'OPEN', className: 'border-[#EF4444]/35 bg-[#EF4444]/10 text-[#EF4444]' },
  INVESTIGATING: { label: 'INVESTIGATING', className: 'border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#06B6D4]' },
  RESOLVED: { label: 'RESOLVED', className: 'border-[#10B981]/40 bg-[#10B981]/10 text-[#10B981]' },
}

export default function IncidentRail({
  incidents,
  selectedId,
  onSelect,
  health,
}) {
  const openCount = incidents.filter((i) => i.status === 'OPEN').length
  const investigatingCount = incidents.filter((i) => i.status === 'INVESTIGATING').length
  const resolvedCount = incidents.filter((i) => i.status === 'RESOLVED').length

  return (
    <aside className="w-[280px] shrink-0 bg-[#111113] border-r border-[#27272A] flex flex-col h-full">
      {/* Rail Header */}
      <div className="px-3.5 py-3 border-b border-[#27272A] space-y-1.5">
        <span className="block text-[11px] font-semibold uppercase tracking-[0.08em] text-[#A1A1AA]">
          Active Incidents
        </span>
        <div className="flex items-center gap-2 font-mono text-[10px] tabular-nums">
          <span className="inline-flex items-center gap-1 text-[#FAFAFA]">
            <span className="w-1.5 h-1.5 rounded-full bg-[#EF4444]" />
            {openCount} open
          </span>
          <span className="text-[#3F3F46]">·</span>
          <span className="inline-flex items-center gap-1 text-[#06B6D4]">
            <span className="w-1.5 h-1.5 rounded-full bg-[#06B6D4]" />
            {investigatingCount} inv
          </span>
          <span className="text-[#3F3F46]">·</span>
          <span className="inline-flex items-center gap-1 text-[#10B981]">
            <span className="w-1.5 h-1.5 rounded-full bg-[#10B981]" />
            {resolvedCount} ok
          </span>
        </div>
      </div>

      {/* Incident List */}
      <div className="flex-1 overflow-y-auto p-2 space-y-1.5">
        {incidents.map((inc) => {
          const isSelected = inc.incident_id === selectedId
          const sev = SEVERITY_STYLE[inc.severity] || SEVERITY_STYLE.MEDIUM
          const st = STATUS_STYLE[inc.status] || STATUS_STYLE.OPEN
          const deltaStr = `${inc.delta_pct > 0 ? '+' : ''}${Number(inc.delta_pct).toFixed(1)}%`
          const isPositiveSpike = inc.delta_pct > 0

          return (
            <button
              key={inc.incident_id}
              type="button"
              onClick={() => onSelect(inc.incident_id)}
              className={`w-full text-left p-3 rounded-[4px] border transition-colors ${
                isSelected
                  ? 'bg-[#09090B] border-[#06B6D4]/60'
                  : 'bg-[#09090B]/40 border-[#27272A] hover:border-[#3F3F46] hover:bg-[#09090B]/80'
              }`}
            >
              {/* Top row: severity dot + ID + delta badge */}
              <div className="flex items-center justify-between gap-2 mb-1.5">
                <div className="flex items-center gap-2">
                  <span
                    className={`w-2 h-2 rounded-full shrink-0 ${
                      inc.status === 'RESOLVED' ? 'bg-[#10B981]' : sev.dot
                    }`}
                  />
                  <span className="font-mono text-[12px] font-semibold text-[#FAFAFA] tabular-nums">
                    {inc.incident_id}
                  </span>
                </div>
                <span
                  className={`font-mono text-[11px] font-semibold px-1.5 py-0.5 rounded-[3px] border tabular-nums ${
                    inc.severity === 'CRITICAL'
                      ? 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444]'
                      : isPositiveSpike
                      ? 'border-[#F59E0B]/40 bg-[#F59E0B]/10 text-[#F59E0B]'
                      : 'border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#06B6D4]'
                  }`}
                >
                  {deltaStr}
                </span>
              </div>

              {/* Title */}
              <p className="text-[12px] leading-[1.35] font-medium text-[#FAFAFA] mb-2 line-clamp-2">
                {inc.title}
              </p>

              {/* Bottom row: status pill + window date */}
              <div className="flex items-center justify-between gap-2">
                <span
                  className={`inline-flex items-center gap-1 font-mono text-[9.5px] font-medium px-1.5 py-0.5 rounded-[3px] border ${st.className}`}
                >
                  {inc.status === 'INVESTIGATING' && (
                    <Loader2 className="w-2.5 h-2.5 animate-spin" />
                  )}
                  {inc.status === 'RESOLVED' && (
                    <CheckCircle2 className="w-2.5 h-2.5" />
                  )}
                  {inc.status === 'OPEN' && (
                    <AlertCircle className="w-2.5 h-2.5" />
                  )}
                  {st.label}
                </span>
                <span className="font-mono text-[10px] text-[#A1A1AA] tabular-nums">
                  {inc.anomaly_start.slice(0, 10)}
                </span>
              </div>
            </button>
          )
        })}
      </div>

      {/* Footer: Database Telemetry */}
      <div className="p-3 border-t border-[#27272A] bg-[#09090B]/60 space-y-2">
        <div className="flex items-center gap-1.5 text-[10px] font-semibold uppercase tracking-[0.08em] text-[#A1A1AA]">
          <Database className="w-3 h-3" />
          <span>SQLite Telemetry</span>
        </div>
        <div className="grid grid-cols-2 gap-1.5 font-mono text-[10.5px] tabular-nums">
          <div className="p-1.5 rounded-[3px] border border-[#27272A] bg-[#111113]">
            <div className="text-[#A1A1AA] text-[9.5px]">orders</div>
            <div className="text-[#FAFAFA] font-medium">
              {health?.tables?.orders?.toLocaleString() ?? '—'}
            </div>
          </div>
          <div className="p-1.5 rounded-[3px] border border-[#27272A] bg-[#111113]">
            <div className="text-[#A1A1AA] text-[9.5px]">payments</div>
            <div className="text-[#FAFAFA] font-medium">
              {health?.tables?.payments?.toLocaleString() ?? '—'}
            </div>
          </div>
        </div>
        <div className="flex items-center justify-between font-mono text-[10px] text-[#A1A1AA] px-0.5">
          <span>schema_changelog</span>
          <span className="text-[#FAFAFA] tabular-nums">
            {health?.tables?.schema_changelog ?? '—'} deploys
          </span>
        </div>
      </div>
    </aside>
  )
}
