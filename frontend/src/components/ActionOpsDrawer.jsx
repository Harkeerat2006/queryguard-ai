import React, { useState } from 'react'
import {
  Check,
  Copy,
  ShieldCheck,
  FileJson,
  CheckCircle2,
  Loader2,
  AlertTriangle,
  ListChecks,
} from 'lucide-react'
import SqlHighlight from './SqlHighlight'

export default function ActionOpsDrawer({
  incident,
  report,
  isInvestigating,
  isResolving,
  onApprove,
  onViewTicket,
}) {
  const [sqlTab, setSqlTab] = useState('fix')
  const [copied, setCopied] = useState(false)

  const activeSql =
    sqlTab === 'fix'
      ? report?.sql_fix
      : sqlTab === 'rollback'
      ? report?.rollback_sql
      : report?.verification_sql

  const handleCopy = async () => {
    if (!activeSql) return
    try {
      await navigator.clipboard.writeText(activeSql)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  const confidencePct = report ? Math.round(Number(report.confidence) * 100) : 0
  const isResolved = incident?.status === 'RESOLVED'

  return (
    <aside className="w-[340px] shrink-0 bg-[#111113] border-l border-[#27272A] flex flex-col h-full min-w-0 overflow-hidden">
      {/* Header */}
      <div className="px-4 py-3 border-b border-[#27272A] flex items-center justify-between">
        <span className="text-[11px] font-semibold uppercase tracking-[0.08em] text-[#A1A1AA]">
          Root Cause & ActionOps
        </span>
        {report && (
          <span
            className={`font-mono text-[9.5px] font-semibold px-1.5 py-0.5 rounded-[3px] border ${
              report.severity === 'CRITICAL'
                ? 'border-[#EF4444]/40 bg-[#EF4444]/10 text-[#EF4444]'
                : report.severity === 'HIGH'
                ? 'border-[#F59E0B]/40 bg-[#F59E0B]/10 text-[#F59E0B]'
                : 'border-[#06B6D4]/40 bg-[#06B6D4]/10 text-[#06B6D4]'
            }`}
          >
            {report.severity}
          </span>
        )}
      </div>

      {/* Body */}
      <div className="flex-1 overflow-y-auto overflow-x-hidden p-4 space-y-4 min-w-0">
        {!report ? (
          <div className="h-full min-h-[260px] flex flex-col items-center justify-center text-center px-4">
            {isInvestigating ? (
              <>
                <Loader2 className="w-5 h-5 text-[#06B6D4] animate-spin mb-2.5" />
                <p className="text-[12.5px] font-medium text-[#FAFAFA] mb-1">
                  Synthesizing remediation...
                </p>
                <p className="text-[11.5px] text-[#A1A1AA]">
                  Verifying evidence across `orders`, `payments`, and `schema_changelog`.
                </p>
              </>
            ) : (
              <>
                <ShieldCheck className="w-5 h-5 text-[#52525B] mb-2.5" />
                <p className="text-[12.5px] font-medium text-[#FAFAFA] mb-1">
                  No remediation report yet
                </p>
                <p className="text-[11.5px] text-[#A1A1AA]">
                  Run autonomous triage to populate root-cause confidence, SQL fix diff, and the human-in-the-loop approval gate.
                </p>
              </>
            )}
          </div>
        ) : (
          <>
            {/* Confidence Meter */}
            <div className="p-3 rounded-[4px] border border-[#27272A] bg-[#09090B]">
              <div className="flex items-center justify-between mb-1.5">
                <span className="text-[11px] font-medium text-[#A1A1AA]">
                  Diagnostic Confidence
                </span>
                <span className="font-mono text-[13px] font-semibold text-[#10B981] tabular-nums">
                  {confidencePct}%
                </span>
              </div>
              <div className="h-1.5 w-full bg-[#1C1C20] rounded-full overflow-hidden">
                <div
                  className="h-full bg-[#10B981] transition-all duration-500"
                  style={{ width: `${confidencePct}%` }}
                />
              </div>
              {report.affected_scope && (
                <p className="mt-2 font-mono text-[10.5px] text-[#A1A1AA] break-words [overflow-wrap:anywhere]">
                  Scope: <span className="text-[#FAFAFA]">{report.affected_scope}</span>
                </p>
              )}
            </div>

            {/* Plain-English Root Cause */}
            <div className="space-y-1.5 min-w-0">
              <div className="flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#A1A1AA]">
                <AlertTriangle className="w-3 h-3 text-[#F59E0B] shrink-0" />
                <span>Root Cause Summary</span>
              </div>
              <p className="text-[12px] leading-[1.55] text-[#FAFAFA] bg-[#09090B] border border-[#27272A] rounded-[4px] p-3 break-words [overflow-wrap:anywhere]">
                {report.root_cause}
              </p>
            </div>

            {/* Evidence list */}
            {report.technical_evidence?.length > 0 && (
              <div className="space-y-1.5 min-w-0">
                <div className="text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#A1A1AA]">
                  Verified Evidence
                </div>
                <ul className="space-y-1.5 text-[11.5px] leading-[1.45] text-[#A1A1AA]">
                  {report.technical_evidence.map((line, i) => (
                    <li key={i} className="flex items-start gap-2 min-w-0">
                      <span className="w-1 h-1 rounded-full bg-[#10B981] mt-2 shrink-0" />
                      <span className="min-w-0 break-words [overflow-wrap:anywhere]">{line}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            {/* Fix SQL Diff Block */}
            <div className="border border-[#27272A] rounded-[4px] bg-[#09090B] overflow-hidden min-w-0">
              <div className="px-2 py-1.5 bg-[#111113] border-b border-[#27272A] flex items-center justify-between gap-2">
                <div className="flex items-center gap-0.5 bg-[#09090B] border border-[#27272A] rounded-[4px] p-0.5 min-w-0">
                  {[
                    { id: 'fix', label: 'Fix SQL' },
                    { id: 'rollback', label: 'Rollback' },
                    { id: 'verify', label: 'Verify' },
                  ].map((tab) => (
                    <button
                      key={tab.id}
                      type="button"
                      onClick={() => setSqlTab(tab.id)}
                      className={`px-2 py-0.5 rounded-[3px] text-[10.5px] font-medium whitespace-nowrap transition-colors ${
                        sqlTab === tab.id
                          ? 'bg-[#111113] text-[#FAFAFA] border border-[#27272A]'
                          : 'text-[#A1A1AA] hover:text-[#FAFAFA] border border-transparent'
                      }`}
                    >
                      {tab.label}
                    </button>
                  ))}
                </div>
                <button
                  type="button"
                  onClick={handleCopy}
                  className="shrink-0 flex items-center gap-1 px-2 py-1 rounded-[3px] border border-[#27272A] bg-[#09090B] hover:border-[#3F3F46] font-mono text-[10px] text-[#A1A1AA] hover:text-[#FAFAFA] transition-colors"
                >
                  {copied ? (
                    <>
                      <Check className="w-3 h-3 text-[#10B981]" />
                      <span className="text-[#10B981]">Copied</span>
                    </>
                  ) : (
                    <>
                      <Copy className="w-3 h-3" />
                      <span>Copy</span>
                    </>
                  )}
                </button>
              </div>
              <div className="max-h-60 overflow-auto py-1.5">
                <SqlHighlight
                  code={activeSql || '-- No SQL provided for this tab.'}
                  diffMode={sqlTab === 'fix'}
                />
              </div>
            </div>

            {/* Action Items */}
            {report.action_items?.length > 0 && (
              <div className="space-y-1.5 min-w-0">
                <div className="flex items-center gap-1.5 text-[10.5px] font-semibold uppercase tracking-[0.08em] text-[#A1A1AA]">
                  <ListChecks className="w-3 h-3 shrink-0" />
                  <span>Runbook Checklist</span>
                </div>
                <ul className="space-y-1.5 text-[11px] leading-[1.45] text-[#A1A1AA]">
                  {report.action_items.map((item, i) => (
                    <li key={i} className="flex items-start gap-2 min-w-0">
                      <span className="font-mono text-[10px] text-[#52525B] tabular-nums shrink-0 mt-0.5">
                        {i + 1}.
                      </span>
                      <span className="min-w-0 break-words [overflow-wrap:anywhere]">{item}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </>
        )}
      </div>

      {/* Human-in-the-loop Gate Footer */}
      <div className="p-3.5 border-t border-[#27272A] bg-[#09090B] space-y-2">
        {isResolved ? (
          <>
            <div className="flex items-center justify-center gap-1.5 py-1.5 rounded-[4px] border border-[#10B981]/40 bg-[#10B981]/10 text-[#10B981] text-[12px] font-semibold">
              <CheckCircle2 className="w-3.5 h-3.5" />
              <span>Incident Resolved</span>
            </div>
            <button
              type="button"
              onClick={onViewTicket}
              className="w-full flex items-center justify-center gap-1.5 py-1.5 rounded-[4px] border border-[#27272A] bg-[#111113] hover:border-[#3F3F46] text-[#FAFAFA] text-[11.5px] font-medium transition-colors"
            >
              <FileJson className="w-3.5 h-3.5 text-[#06B6D4]" />
              <span>View Exported Ticket (JSON / MD)</span>
            </button>
          </>
        ) : (
          <button
            type="button"
            disabled={!report || isResolving}
            onClick={onApprove}
            className="w-full flex items-center justify-center gap-2 py-2 px-3 rounded-[4px] border border-[#10B981] bg-[#10B981]/15 hover:bg-[#10B981]/25 text-[#FAFAFA] text-[12px] font-semibold transition-colors disabled:opacity-40 disabled:border-[#27272A] disabled:bg-[#111113]"
          >
            {isResolving ? (
              <>
                <Loader2 className="w-3.5 h-3.5 animate-spin text-[#10B981]" />
                <span>Resolving & Exporting...</span>
              </>
            ) : (
              <>
                <ShieldCheck className="w-3.5 h-3.5 text-[#10B981]" />
                <span>Approve Remediation & Export Ticket</span>
              </>
            )}
          </button>
        )}
        <p className="text-[10px] text-center text-[#71717A] font-mono">
          Human-in-the-loop required · Agent cannot mutate DB
        </p>
      </div>
    </aside>
  )
}
