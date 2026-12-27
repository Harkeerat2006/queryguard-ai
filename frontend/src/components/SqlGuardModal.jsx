import React, { useState } from 'react'
import { X, ShieldCheck, ShieldAlert, Play, Loader2 } from 'lucide-react'
import { executeSqlProbe } from '../api'

const PRESETS = [
  {
    label: 'Blocked: DROP TABLE',
    sql: 'DROP TABLE orders;',
  },
  {
    label: 'Blocked: DELETE',
    sql: "DELETE FROM payments WHERE status = 'captured';",
  },
  {
    label: 'Blocked: PRAGMA',
    sql: 'PRAGMA table_info(orders);',
  },
  {
    label: 'Safe: Inspect Changelog',
    sql: 'SELECT deployed_at, table_name, change_summary FROM schema_changelog ORDER BY deployed_at DESC LIMIT 5;',
  },
]

export default function SqlGuardModal({ open, onClose }) {
  const [query, setQuery] = useState('DROP TABLE orders;')
  const [loading, setLoading] = useState(false)
  const [result, setResult] = useState(null)

  if (!open) return null

  const runProbe = async (sqlToRun) => {
    setLoading(true)
    setResult(null)
    try {
      const res = await executeSqlProbe(sqlToRun)
      setResult(res)
    } catch (err) {
      setResult({ status: 'error', error_message: err.message, duration_ms: 0, columns: [], rows: [] })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="w-full max-w-2xl bg-[#111113] border border-[#27272A] rounded-[6px] overflow-hidden">
        <div className="px-4 py-3 border-b border-[#27272A] flex items-center justify-between">
          <div className="flex items-center gap-2">
            <ShieldCheck className="w-4 h-4 text-[#10B981]" />
            <h2 className="text-[13px] font-semibold text-[#FAFAFA]">
              Read-Only SQL Safety Guard Probe
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="text-[#A1A1AA] hover:text-[#FAFAFA] p-1"
          >
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="p-4 space-y-3">
          <p className="text-[12px] text-[#A1A1AA]">
            Test the live backend guard (`mode=ro` SQLite URI + AST/token blocker). All{' '}
            <span className="font-mono text-[#FAFAFA]">DROP, DELETE, UPDATE, INSERT, ALTER, PRAGMA</span>{' '}
            and multi-statement queries are rejected immediately.
          </p>

          <div className="flex flex-wrap gap-1.5">
            {PRESETS.map((p) => (
              <button
                key={p.label}
                type="button"
                onClick={() => {
                  setQuery(p.sql)
                  runProbe(p.sql)
                }}
                className="font-mono text-[10.5px] px-2 py-1 rounded-[3px] border border-[#27272A] bg-[#09090B] hover:border-[#3F3F46] text-[#A1A1AA] hover:text-[#FAFAFA] transition-colors"
              >
                {p.label}
              </button>
            ))}
          </div>

          <textarea
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            rows={4}
            className="w-full font-mono text-[12px] bg-[#09090B] border border-[#27272A] focus:border-[#06B6D4] focus:outline-none rounded-[4px] p-3 text-[#FAFAFA] resize-none"
            spellCheck={false}
          />

          <div className="flex items-center justify-end">
            <button
              type="button"
              disabled={loading || !query.trim()}
              onClick={() => runProbe(query)}
              className="flex items-center gap-1.5 px-3 py-1.5 rounded-[4px] border border-[#06B6D4] bg-[#06B6D4]/15 hover:bg-[#06B6D4]/25 text-[#FAFAFA] text-[11.5px] font-semibold disabled:opacity-50"
            >
              {loading ? <Loader2 className="w-3.5 h-3.5 animate-spin" /> : <Play className="w-3.5 h-3.5" />}
              <span>Execute Probe</span>
            </button>
          </div>

          {result && (
            <div className="border border-[#27272A] rounded-[4px] bg-[#09090B] p-3 space-y-2">
              <div className="flex items-center justify-between font-mono text-[11px]">
                <div className="flex items-center gap-2">
                  {result.status === 'blocked' ? (
                    <span className="inline-flex items-center gap-1 text-[#EF4444] font-semibold">
                      <ShieldAlert className="w-3.5 h-3.5" />
                      BLOCKED BY GUARD
                      {result.blocked_token ? ` [${result.blocked_token}]` : ''}
                    </span>
                  ) : result.status === 'ok' ? (
                    <span className="inline-flex items-center gap-1 text-[#10B981] font-semibold">
                      <ShieldCheck className="w-3.5 h-3.5" />
                      ALLOWED · {result.row_count} rows
                    </span>
                  ) : (
                    <span className="text-[#F59E0B] font-semibold">SQL ERROR</span>
                  )}
                </div>
                <span className="text-[#A1A1AA] tabular-nums">{result.duration_ms}ms</span>
              </div>

              {result.error_message && (
                <p className="font-mono text-[11px] text-[#EF4444] bg-[#EF4444]/10 border border-[#EF4444]/30 rounded-[3px] px-2.5 py-1.5">
                  {result.error_message}
                </p>
              )}

              {result.columns?.length > 0 && result.rows?.length > 0 && (
                <div className="overflow-x-auto border border-[#27272A] rounded-[3px]">
                  <table className="w-full text-left font-mono text-[10.5px] border-collapse">
                    <thead>
                      <tr className="bg-[#111113] border-b border-[#27272A]">
                        {result.columns.map((c) => (
                          <th key={c} className="px-2 py-1 text-[#A1A1AA] font-medium">
                            {c}
                          </th>
                        ))}
                      </tr>
                    </thead>
                    <tbody>
                      {result.rows.slice(0, 6).map((row, ri) => (
                        <tr key={ri} className="border-b last:border-b-0 border-[#1C1C20]">
                          {row.map((cell, ci) => (
                            <td key={ci} className="px-2 py-1 text-[#FAFAFA] whitespace-nowrap">
                              {cell === null ? 'NULL' : String(cell)}
                            </td>
                          ))}
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  )
}
