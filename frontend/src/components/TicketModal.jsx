import React, { useState } from 'react'
import { X, Download, Copy, Check, CheckCircle2 } from 'lucide-react'

export default function TicketModal({ ticket, onClose }) {
  const [format, setFormat] = useState('markdown')
  const [copied, setCopied] = useState(false)

  if (!ticket) return null

  const content =
    format === 'markdown'
      ? ticket.markdown || ''
      : JSON.stringify(
          {
            ticket_id: ticket.ticket_id,
            incident_id: ticket.incident_id,
            status: ticket.status,
            approved_by: ticket.approved_by,
            resolved_at: ticket.resolved_at,
            report: ticket.report,
          },
          null,
          2,
        )

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(content)
      setCopied(true)
      setTimeout(() => setCopied(false), 1800)
    } catch {
      setCopied(false)
    }
  }

  const handleDownload = () => {
    const ext = format === 'markdown' ? 'md' : 'json'
    const mime = format === 'markdown' ? 'text/markdown' : 'application/json'
    const blob = new Blob([content], { type: mime })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = `${ticket.ticket_id.toLowerCase()}.${ext}`
    a.click()
    URL.revokeObjectURL(url)
  }

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4">
      <div className="w-full max-w-2xl max-h-[85vh] flex flex-col bg-[#111113] border border-[#27272A] rounded-[6px] overflow-hidden">
        <div className="px-4 py-3 border-b border-[#27272A] flex items-center justify-between shrink-0">
          <div className="flex items-center gap-2">
            <CheckCircle2 className="w-4 h-4 text-[#10B981]" />
            <span className="font-mono text-[12px] font-semibold text-[#FAFAFA]">
              {ticket.ticket_id}
            </span>
            <span className="text-[11px] px-1.5 py-0.5 rounded-[3px] border border-[#10B981]/40 bg-[#10B981]/10 text-[#10B981] font-mono">
              RESOLVED
            </span>
          </div>
          <button type="button" onClick={onClose} className="text-[#A1A1AA] hover:text-[#FAFAFA] p-1">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="px-4 py-2 border-b border-[#27272A] bg-[#09090B] flex items-center justify-between gap-2 shrink-0">
          <div className="flex items-center gap-1 border border-[#27272A] rounded-[4px] p-0.5 bg-[#111113]">
            {['markdown', 'json'].map((tab) => (
              <button
                key={tab}
                type="button"
                onClick={() => setFormat(tab)}
                className={`px-2.5 py-0.5 rounded-[3px] text-[11px] font-mono uppercase transition-colors ${
                  format === tab
                    ? 'bg-[#09090B] text-[#FAFAFA] border border-[#27272A]'
                    : 'text-[#A1A1AA] hover:text-[#FAFAFA] border border-transparent'
                }`}
              >
                {tab}
              </button>
            ))}
          </div>

          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={handleCopy}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-[3px] border border-[#27272A] bg-[#111113] hover:border-[#3F3F46] text-[11px] font-mono text-[#FAFAFA]"
            >
              {copied ? <Check className="w-3 h-3 text-[#10B981]" /> : <Copy className="w-3 h-3" />}
              <span>{copied ? 'Copied' : 'Copy'}</span>
            </button>
            <button
              type="button"
              onClick={handleDownload}
              className="flex items-center gap-1.5 px-2.5 py-1 rounded-[3px] border border-[#10B981] bg-[#10B981]/15 hover:bg-[#10B981]/25 text-[11px] font-mono text-[#FAFAFA]"
            >
              <Download className="w-3 h-3 text-[#10B981]" />
              <span>Download .{format === 'markdown' ? 'md' : 'json'}</span>
            </button>
          </div>
        </div>

        <pre className="flex-1 overflow-auto p-4 font-mono text-[11.5px] leading-[1.55] text-[#FAFAFA] bg-[#09090B] whitespace-pre-wrap">
          {content}
        </pre>
      </div>
    </div>
  )
}
