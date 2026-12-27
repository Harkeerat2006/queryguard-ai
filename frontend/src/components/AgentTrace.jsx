import React, { useEffect, useRef, useState } from 'react'
import {
  ChevronDown,
  ChevronRight,
  Terminal,
  CheckCircle2,
  ShieldAlert,
  Loader2,
  Activity,
  Clock,
} from 'lucide-react'
import SqlHighlight from './SqlHighlight'

function ToolTraceCard({ item, defaultOpen }) {
  const [open, setOpen] = useState(defaultOpen)
  const isBlocked = item.status === 'blocked'
  const isError = item.status === 'error'
  const isDone = item.status === 'ok' || isBlocked || isError

  useEffect(() => {
    if (defaultOpen) setOpen(true)
  }, [defaultOpen])

  return (
    <div className="relative pl-6">
      {/* Vertical timeline node */}
      <span
        className={`absolute left-0 top-3 w-3 h-3 rounded-full border-2 flex items-center justify-center ${
          isBlocked || isError
            ? 'border-[#EF4444] bg-[#EF4444]/20'
            : isDone
            ? 'border-[#10B981] bg-[#10B981]/20'
            : 'border-[#06B6D4] bg-[#06B6D4]/20'
        }`}
      />

      <div className="bg-[#111113] border border-[#27272A] rounded-[4px] overflow-hidden min-w-0">
        {/* Card Header */}
        <button
          type="button"
          onClick={() => setOpen((v) => !v)}
          className="w-full px-3 py-2 flex items-center justify-between gap-2 hover:bg-[#18181B] transition-colors text-left"
        >
          <div className="flex items-center gap-2 min-w-0">
            {open ? (
              <ChevronDown className="w-3.5 h-3.5 text-[#A1A1AA] shrink-0" />
            ) : (
              <ChevronRight className="w-3.5 h-3.5 text-[#A1A1AA] shrink-0" />
            )}
            <Terminal className="w-3.5 h-3.5 text-[#06B6D4] shrink-0" />
            <span className="font-mono text-[11.5px] font-semibold text-[#FAFAFA] shrink-0">
              [{item.tool_name}]
            </span>
            <span className="text-[11px] text-[#A1A1AA] truncate hidden sm:inline">
              {item.summary}
            </span>
          </div>

          <div className="flex items-center gap-2 shrink-0 font-mono text-[10.5px] tabular-nums">
            {item.row_count != null && isDone && !isBlocked && (
              <span className="text-[#A1A1AA]">{item.row_count} rows</span>
            )}
            {item.duration_ms != null ? (
              <span className="inline-flex items-center gap-1 text-[#06B6D4]">
                <Clock className="w-3 h-3" />
                {Number(item.duration_ms).toFixed(1)}ms
              </span>
            ) : (
              <Loader2 className="w-3 h-3 text-[#06B6D4] animate-spin" />
            )}
            {isBlocked && (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-[3px] border border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444] text-[9.5px] font-semibold">
                <ShieldAlert className="w-2.5 h-2.5" />
                BLOCKED
              </span>
            )}
            {isError && (
              <span className="px-1.5 py-0.5 rounded-[3px] border border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444] text-[9.5px] font-semibold">
                ERR
              </span>
            )}
            {item.status === 'ok' && (
              <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded-[3px] border border-[#10B981]/40 bg-[#10B981]/10 text-[#10B981] text-[9.5px] font-semibold">
                <CheckCircle2 className="w-2.5 h-2.5" />
                OK
              </span>
            )}
          </div>
        </button>

        {/* Expandable Terminal Body */}
        {open && (
          <div className="border-t border-[#27272A] bg-[#09090B] p-3 flex flex-col gap-3 min-w-0">
            {/* Args preview if no SQL */}
            {!item.sql && item.args && (
              <div className="border border-[#27272A] rounded-[3px] bg-[#111113] overflow-hidden min-w-0">
                <div className="px-2.5 py-1 border-b border-[#27272A] bg-[#18181B]/60 font-mono text-[9.5px] uppercase tracking-wider text-[#A1A1AA]">
                  Tool Arguments
                </div>
                <div className="max-h-36 overflow-auto px-2.5 py-2 font-mono text-[11px] text-[#A1A1AA] break-words">
                  {JSON.stringify(item.args, null, 2)}
                </div>
              </div>
            )}

            {/* Syntax-highlighted SQL (independent scroll container) */}
            {item.sql && (
              <div className="border border-[#27272A] rounded-[3px] bg-[#111113] overflow-hidden min-w-0">
                <div className="px-2.5 py-1 border-b border-[#27272A] bg-[#18181B]/60 flex items-center justify-between font-mono text-[9.5px] uppercase tracking-wider text-[#A1A1AA]">
                  <span>SQL Executed</span>
                  <span className="text-[#71717A]">read-only</span>
                </div>
                <div className="max-h-44 overflow-auto py-1">
                  <SqlHighlight code={item.sql} />
                </div>
              </div>
            )}

            {/* Safety Guard error */}
            {item.error_message && (
              <div className="font-mono text-[11px] text-[#EF4444] bg-[#EF4444]/10 border border-[#EF4444]/35 rounded-[3px] px-2.5 py-2 break-words">
                {item.error_message}
              </div>
            )}

            {/* Compact Result Table (independent scroll container) */}
            {item.columns && item.columns.length > 0 && item.rows && item.rows.length > 0 && (
              <div className="border border-[#27272A] rounded-[3px] bg-[#111113] overflow-hidden min-w-0">
                <div className="px-2.5 py-1 border-b border-[#27272A] bg-[#18181B]/60 flex items-center justify-between font-mono text-[9.5px] uppercase tracking-wider text-[#A1A1AA] tabular-nums">
                  <span>Result Rows</span>
                  <span className="text-[#FAFAFA]">
                    {item.rows.length > 8 ? `showing 8 of ${item.rows.length}` : `${item.rows.length} rows`}
                    {item.truncated ? ' (capped at 40)' : ''}
                  </span>
                </div>
                <div className="max-h-52 overflow-auto bg-[#09090B]">
                  <table className="w-full min-w-max text-left border-collapse font-mono text-[10.5px] tabular-nums">
                    <thead className="sticky top-0 z-10 bg-[#111113]">
                      <tr className="border-b border-[#27272A]">
                        {item.columns.map((col) => (
                          <th
                            key={col}
                            className="px-2.5 py-1.5 font-medium text-[#A1A1AA] whitespace-nowrap"
                          >
                            {col}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {item.rows.slice(0, 8).map((row, rIdx) => (
                        <tr
                          key={rIdx}
                          className="border-b last:border-b-0 border-[#1C1C20] hover:bg-[#111113]/70"
                        >
                          {row.map((cell, cIdx) => {
                            const display = cell === null ? 'NULL' : String(cell)
                            const isNull = cell === null
                            return (
                              <td
                                key={cIdx}
                                className={`px-2.5 py-1.5 whitespace-nowrap max-w-[260px] truncate ${
                                  isNull ? 'text-[#EF4444] font-semibold' : 'text-[#FAFAFA]'
                                }`}
                                title={display}
                              >
                                {display}
                              </td>
                            )
                          })}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  )
}

export default function AgentTrace({ traceItems, isInvestigating, activeModeLabel }) {
  const bottomRef = useRef(null)

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: 'smooth', block: 'end' })
  }, [traceItems.length])

  const toolCalls = traceItems.filter((i) => i.kind === 'tool')
  const totalMs = toolCalls.reduce((acc, t) => acc + (Number(t.duration_ms) || 0), 0)

  return (
    <section className="flex flex-col h-full min-w-0 overflow-hidden bg-[#09090B]">
      {/* Section Header */}
      <div className="px-4 py-2.5 bg-[#111113] border-b border-[#27272A] flex items-center justify-between shrink-0">
        <div className="flex items-center gap-2">
          <Activity className="w-3.5 h-3.5 text-[#06B6D4]" />
          <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#FAFAFA]">
            Live Agent Execution Trace
          </span>
          {isInvestigating && (
            <span className="font-mono text-[10px] text-[#06B6D4] flex items-center gap-1">
              <Loader2 className="w-3 h-3 animate-spin" />
              STREAMING SSE
            </span>
          )}
        </div>
        <div className="flex items-center gap-3 font-mono text-[10.5px] text-[#A1A1AA] tabular-nums">
          {activeModeLabel && (
            <span className="px-1.5 py-0.5 rounded-[3px] border border-[#27272A] bg-[#09090B] text-[#A1A1AA]">
              {activeModeLabel}
            </span>
          )}
          <span>{toolCalls.length} tools</span>
          <span className="text-[#FAFAFA]">{totalMs.toFixed(1)}ms total</span>
        </div>
      </div>

      {/* Timeline Body */}
      <div className="flex-1 overflow-y-auto p-4">
        {traceItems.length === 0 ? (
          <div className="h-full min-h-[160px] flex flex-col items-center justify-center text-center border border-dashed border-[#27272A] rounded-[4px] bg-[#111113]/40 p-6">
            <Terminal className="w-5 h-5 text-[#52525B] mb-2" />
            <p className="text-[12.5px] font-medium text-[#FAFAFA] mb-1">
              Awaiting autonomous triage
            </p>
            <p className="text-[11.5px] text-[#A1A1AA] max-w-md">
              Click <span className="font-mono text-[#06B6D4]">Run Autonomous Triage</span> above to stream real-time SSE tool calls against SQLite (`get_kpi_anomaly` → `inspect_schema_and_logs` → `run_diagnostic_sql` → `draft_remediation`).
            </p>
          </div>
        ) : (
          <div className="relative space-y-2.5 before:content-[''] before:absolute before:left-[5.5px] before:top-2 before:bottom-2 before:w-px before:bg-[#27272A]">
            {traceItems.map((item, idx) => {
              if (item.kind === 'thinking') {
                return (
                  <div key={item.id} className="relative pl-6">
                    <span className="absolute left-[1px] top-2 w-2.5 h-2.5 rounded-full bg-[#27272A] border border-[#52525B]" />
                    <div className="py-1 text-[11.5px] leading-[1.45] text-[#A1A1AA]">
                      <span className="font-mono text-[10px] uppercase tracking-wider text-[#71717A] mr-2">
                        [{item.stage || 'thought'}]
                      </span>
                      <span>{item.message}</span>
                    </div>
                  </div>
                )
              }
              return (
                <ToolTraceCard
                  key={item.id}
                  item={item}
                  defaultOpen={idx >= traceItems.length - 2 || item.tool_name === 'run_diagnostic_sql'}
                />
              )
            })}
            <div ref={bottomRef} />
          </div>
        )}
      </div>
    </section>
  )
}
