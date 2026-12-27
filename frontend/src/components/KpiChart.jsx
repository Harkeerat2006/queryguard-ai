import React from 'react'
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceArea,
  ReferenceLine,
} from 'recharts'
import { Play, Loader2, RotateCcw } from 'lucide-react'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

function formatAxisTick(label) {
  if (!label || !label.includes('-')) return label
  const [mm, dd] = label.split('-')
  const monthIdx = parseInt(mm, 10) - 1
  const month = MONTHS[monthIdx] || mm
  return `${month} ${dd}`
}

function formatMetric(value, unit) {
  if (value == null || Number.isNaN(Number(value))) return '—'
  if (unit === 'USD') {
    return `$${Number(value).toLocaleString('en-US', { minimumFractionDigits: 0, maximumFractionDigits: 0 })}`
  }
  return `${Number(value).toFixed(1)}%`
}

function CustomTooltip({ active, payload, label, unit, category }) {
  if (!active || !payload || !payload.length) return null
  const pt = payload[0]?.payload
  if (!pt) return null

  return (
    <div className="bg-[#09090B] border border-[#27272A] rounded-[4px] px-3 py-2 font-mono text-[11px] tabular-nums">
      <div className="flex items-center justify-between gap-4 mb-1.5 pb-1 border-b border-[#27272A]">
        <span className="text-[#FAFAFA] font-semibold">{pt.day}</span>
        {pt.is_anomaly && (
          <span className="text-[9.5px] px-1 py-0.2 rounded border border-[#EF4444]/50 bg-[#EF4444]/15 text-[#EF4444]">
            ANOMALY
          </span>
        )}
      </div>
      <div className="space-y-1">
        <div className="flex items-center justify-between gap-4">
          <span className="text-[#A1A1AA]">observed</span>
          <span className={pt.is_anomaly ? 'text-[#EF4444] font-semibold' : 'text-[#FAFAFA]'}>
            {formatMetric(pt.value, unit)}
          </span>
        </div>
        <div className="flex items-center justify-between gap-4">
          <span className="text-[#A1A1AA]">baseline</span>
          <span className="text-[#A1A1AA]">{formatMetric(pt.baseline, unit)}</span>
        </div>
        {category === 'revenue_spike' && pt.secondary_value != null && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-[#A1A1AA]">orders_rev</span>
            <span className="text-[#10B981]">{formatMetric(pt.secondary_value, unit)}</span>
          </div>
        )}
        {category === 'revenue_spike' && pt.dup_webhooks > 0 && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-[#F59E0B]">dup_webhooks</span>
            <span className="text-[#F59E0B] font-semibold">{pt.dup_webhooks}</span>
          </div>
        )}
        {category === 'revenue_drop' && pt.null_fee_count > 0 && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-[#EF4444]">null_fees</span>
            <span className="text-[#EF4444] font-semibold">{pt.null_fee_count}</span>
          </div>
        )}
        {category === 'regional_drop' && pt.secondary_value != null && (
          <div className="flex items-center justify-between gap-4">
            <span className="text-[#A1A1AA]">other_regions</span>
            <span className="text-[#10B981]">{formatMetric(pt.secondary_value, unit)}</span>
          </div>
        )}
      </div>
    </div>
  )
}

export default function KpiChart({
  incident,
  timeseries,
  isInvestigating,
  onRunTriage,
  onResetIncident,
}) {
  if (!incident) {
    return (
      <div className="h-full flex items-center justify-center text-[#A1A1AA] text-[12px]">
        Select an incident from the left rail to inspect telemetry.
      </div>
    )
  }

  const anomalyIdx = timeseries.findIndex((p) => p.is_anomaly)
  const anomalyStartLabel =
    anomalyIdx > 0 ? timeseries[anomalyIdx - 1].label : timeseries[anomalyIdx]?.label
  const anomalyEndLabel =
    anomalyIdx >= 0 && anomalyIdx < timeseries.length - 1
      ? timeseries[anomalyIdx + 1].label
      : timeseries[anomalyIdx]?.label

  const unit = incident.metric_unit
  const deltaStr = `${incident.delta_pct > 0 ? '+' : ''}${Number(incident.delta_pct).toFixed(1)}%`
  const accentColor =
    incident.severity === 'CRITICAL'
      ? '#EF4444'
      : incident.delta_pct > 0
      ? '#F59E0B'
      : '#06B6D4'

  return (
    <section className="flex flex-col h-full bg-[#111113] border-b border-[#27272A]">
      {/* Header + Action CTA */}
      <div className="px-4 py-3 border-b border-[#27272A] flex flex-wrap items-center justify-between gap-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2 mb-0.5">
            <span className="font-mono text-[11px] font-semibold text-[#A1A1AA]">
              {incident.incident_id}
            </span>
            <span className="text-[#3F3F46]">/</span>
            <h1 className="text-[14px] font-semibold text-[#FAFAFA] truncate">
              {incident.title}
            </h1>
          </div>
          <div className="flex items-center gap-3 font-mono text-[11px] text-[#A1A1AA] tabular-nums">
            <span>{incident.metric_name}</span>
            <span className="text-[#3F3F46]">|</span>
            <span>
              Base: <span className="text-[#FAFAFA]">{formatMetric(incident.baseline_value, unit)}</span>
            </span>
            <span>
              Obs:{' '}
              <span className={incident.severity === 'CRITICAL' ? 'text-[#EF4444] font-semibold' : 'text-[#F59E0B] font-semibold'}>
                {formatMetric(incident.current_value, unit)}
              </span>
            </span>
            <span
              className="px-1.5 py-0.5 rounded-[3px] border text-[10.5px] font-semibold"
              style={{
                borderColor: `${accentColor}66`,
                backgroundColor: `${accentColor}1A`,
                color: accentColor,
              }}
            >
              {deltaStr}
            </span>
            <span className="hidden lg:inline text-[#71717A]">
              Window: {incident.anomaly_start.slice(0, 10)} (UTC)
            </span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {incident.status === 'RESOLVED' && (
            <button
              type="button"
              onClick={onResetIncident}
              className="flex items-center gap-1.5 px-2.5 py-1.5 rounded-[4px] border border-[#27272A] bg-[#09090B] hover:border-[#3F3F46] text-[11.5px] font-medium text-[#A1A1AA] hover:text-[#FAFAFA] transition-colors"
              title="Reset incident back to OPEN for re-running triage"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              <span>Reset</span>
            </button>
          )}
          <button
            type="button"
            disabled={isInvestigating}
            onClick={onRunTriage}
            className="flex items-center gap-2 px-3.5 py-1.5 rounded-[4px] border border-[#06B6D4] bg-[#06B6D4]/15 hover:bg-[#06B6D4]/25 text-[#FAFAFA] text-[12px] font-semibold transition-colors disabled:opacity-60"
          >
            {isInvestigating ? (
              <>
                <Loader2 className="w-3.5 h-3.5 text-[#06B6D4] animate-spin" />
                <span>Investigating...</span>
              </>
            ) : (
              <>
                <Play className="w-3.5 h-3.5 text-[#06B6D4] fill-[#06B6D4]" />
                <span>Run Autonomous Triage</span>
              </>
            )}
          </button>
        </div>
      </div>

      {/* 30-Day Recharts Canvas */}
      <div className="flex-1 min-h-[190px] px-3 pt-3 pb-2 bg-[#09090B]">
        <ResponsiveContainer width="100%" height="100%">
          <AreaChart data={timeseries} margin={{ top: 10, right: 16, left: 4, bottom: 0 }}>
            <defs>
              <linearGradient id="kpiFill" x1="0" y1="0" x2="0" y2="1">
                <stop offset="0%" stopColor={accentColor} stopOpacity={0.18} />
                <stop offset="100%" stopColor={accentColor} stopOpacity={0.0} />
              </linearGradient>
            </defs>
            <CartesianGrid stroke="#1C1C20" strokeDasharray="3 3" vertical={false} />
            <XAxis
              dataKey="label"
              tickFormatter={formatAxisTick}
              tick={{ fill: '#71717A', fontSize: 10, fontFamily: 'JetBrains Mono, monospace' }}
              axisLine={{ stroke: '#27272A' }}
              tickLine={false}
              interval="preserveStartEnd"
              minTickGap={42}
              tickMargin={8}
            />
            <YAxis
              tickFormatter={(v) => (unit === 'USD' ? `$${Math.round(v / 1000)}k` : `${v}%`)}
              tick={{ fill: '#71717A', fontSize: 10, fontFamily: 'JetBrains Mono, monospace' }}
              axisLine={false}
              tickLine={false}
              width={48}
              domain={unit === '%' ? [40, 100] : ['auto', 'auto']}
            />
            <Tooltip
              content={<CustomTooltip unit={unit} category={incident.category} />}
              cursor={{ stroke: '#3F3F46', strokeWidth: 1, strokeDasharray: '3 3' }}
            />
            {anomalyStartLabel && anomalyEndLabel && (
              <ReferenceArea
                x1={anomalyStartLabel}
                x2={anomalyEndLabel}
                fill="#EF4444"
                fillOpacity={0.125}
                stroke="#EF4444"
                strokeOpacity={0.35}
                strokeDasharray="3 3"
              />
            )}
            <ReferenceLine
              y={incident.baseline_value}
              stroke="#52525B"
              strokeDasharray="4 4"
              strokeWidth={1}
            />
            {incident.category !== 'revenue_drop' && (
              <Area
                type="monotone"
                dataKey="secondary_value"
                stroke="#10B981"
                strokeWidth={1.25}
                strokeDasharray="3 3"
                fill="none"
                dot={false}
                isAnimationActive={false}
              />
            )}
            <Area
              type="monotone"
              dataKey="value"
              stroke={accentColor}
              strokeWidth={1.75}
              fill="url(#kpiFill)"
              isAnimationActive={false}
              dot={(props) => {
                const { cx, cy, payload, index } = props
                if (!payload?.is_anomaly) return <g key={index} />
                return (
                  <circle
                    key={index}
                    cx={cx}
                    cy={cy}
                    r={4.5}
                    fill="#EF4444"
                    stroke="#09090B"
                    strokeWidth={2}
                  />
                )
              }}
              activeDot={{ r: 4, fill: '#FAFAFA', stroke: accentColor, strokeWidth: 1.5 }}
            />
          </AreaChart>
        </ResponsiveContainer>
      </div>
    </section>
  )
}
