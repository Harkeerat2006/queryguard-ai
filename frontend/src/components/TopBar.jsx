import React from 'react'
import { ShieldCheck, Database, Terminal, Cpu, History } from 'lucide-react'

export default function TopBar({
  health,
  mode,
  onModeChange,
  onOpenSqlGuard,
  isInvestigating,
}) {
  const liveAvailable = Boolean(health?.live_llm_available)

  return (
    <header className="h-12 shrink-0 bg-[#111113] border-b border-[#27272A] px-4 flex items-center justify-between gap-4 select-none">
      {/* Left: Brand + DB & Safety pills */}
      <div className="flex items-center gap-3 min-w-0">
        <div className="flex items-center gap-2">
          <div className="w-6 h-6 rounded-[4px] border border-[#27272A] bg-[#09090B] flex items-center justify-center">
            <span className="w-2.5 h-2.5 rounded-[2px] bg-[#06B6D4]" />
          </div>
          <span className="font-semibold tracking-tight text-[14px] text-[#FAFAFA]">
            QueryGuard
          </span>
          <span className="font-mono text-[10px] text-[#A1A1AA] border border-[#27272A] rounded px-1.5 py-0.5 bg-[#09090B]">
            AI
          </span>
        </div>

        <span className="h-4 w-px bg-[#27272A]" />

        <div className="hidden sm:flex items-center gap-1.5 px-2 py-0.5 rounded-[4px] border border-[#27272A] bg-[#09090B]">
          <span className="w-1.5 h-1.5 rounded-full bg-[#10B981]" />
          <Database className="w-3 h-3 text-[#A1A1AA]" />
          <span className="font-mono text-[10.5px] tracking-wide text-[#FAFAFA]">
            LIVE DB: SQLITE
          </span>
        </div>

        <button
          type="button"
          onClick={onOpenSqlGuard}
          className="flex items-center gap-1.5 px-2 py-0.5 rounded-[4px] border border-[#10B981]/40 bg-[#10B981]/10 hover:bg-[#10B981]/15 transition-colors"
          title="Open Read-Only SQL Safety Guard probe"
        >
          <ShieldCheck className="w-3 h-3 text-[#10B981]" />
          <span className="font-mono text-[10.5px] font-medium text-[#10B981]">
            Safety Guard: Read-Only
          </span>
        </button>
      </div>

      {/* Right: Mode Toggle + Probe Trigger */}
      <div className="flex items-center gap-2.5">
        <div
          className="flex items-center p-0.5 rounded-[4px] border border-[#27272A] bg-[#09090B]"
          role="group"
          aria-label="Execution Mode"
        >
          <button
            type="button"
            disabled={isInvestigating}
            onClick={() => onModeChange('live')}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-[3px] text-[11px] font-medium transition-colors ${
              mode === 'live'
                ? 'bg-[#111113] text-[#FAFAFA] border border-[#27272A]'
                : 'text-[#A1A1AA] hover:text-[#FAFAFA] border border-transparent'
            } disabled:opacity-50`}
            title={
              liveAvailable
                ? `Live LLM (${health?.llm_model})`
                : 'No LLM_API_KEY configured — auto-falls back to Deterministic Replay'
            }
          >
            <Cpu className="w-3 h-3 text-[#06B6D4]" />
            <span>Live LLM</span>
            {!liveAvailable && (
              <span className="font-mono text-[9.5px] text-[#F59E0B]">NO KEY</span>
            )}
          </button>

          <button
            type="button"
            disabled={isInvestigating}
            onClick={() => onModeChange('replay')}
            className={`flex items-center gap-1.5 px-2.5 py-1 rounded-[3px] text-[11px] font-medium transition-colors ${
              mode === 'replay'
                ? 'bg-[#111113] text-[#FAFAFA] border border-[#27272A]'
                : 'text-[#A1A1AA] hover:text-[#FAFAFA] border border-transparent'
            } disabled:opacity-50`}
            title="Deterministic Replay (executes all 4 real SQLite tools live)"
          >
            <History className="w-3 h-3 text-[#10B981]" />
            <span>Deterministic Replay</span>
          </button>
        </div>

        <button
          type="button"
          onClick={onOpenSqlGuard}
          className="hidden md:flex items-center gap-1.5 px-2.5 py-1 rounded-[4px] border border-[#27272A] bg-[#09090B] hover:border-[#3F3F46] text-[11px] font-medium text-[#A1A1AA] hover:text-[#FAFAFA] transition-colors"
        >
          <Terminal className="w-3 h-3" />
          <span className="font-mono">SQL Probe</span>
        </button>
      </div>
    </header>
  )
}
