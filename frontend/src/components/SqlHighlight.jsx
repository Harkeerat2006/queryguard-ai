import React from 'react'

const SQL_KEYWORDS = new Set([
  'SELECT', 'FROM', 'WHERE', 'JOIN', 'INNER', 'LEFT', 'RIGHT', 'ON', 'AS',
  'AND', 'OR', 'NOT', 'IN', 'IS', 'NULL', 'CASE', 'WHEN', 'THEN', 'ELSE',
  'END', 'GROUP', 'BY', 'ORDER', 'HAVING', 'LIMIT', 'ASC', 'DESC', 'BETWEEN',
  'DISTINCT', 'COUNT', 'SUM', 'AVG', 'MIN', 'MAX', 'ROUND', 'SUBSTR', 'DATE',
  'BEGIN', 'TRANSACTION', 'COMMIT', 'UPDATE', 'SET', 'DELETE', 'INSERT',
  'CREATE', 'UNIQUE', 'INDEX', 'TABLE', 'WITH', 'UNION', 'ALL', 'CAST',
])

const TOKEN_REGEX = /(--[^\n]*|'[^']*'|\b[A-Za-z_][A-Za-z0-9_]*\b|\b\d+(?:\.\d+)?\b|[(),.=<>!+\-*/;])/g

function highlightLine(line, lineKey) {
  const parts = []
  let lastIndex = 0
  let match
  TOKEN_REGEX.lastIndex = 0

  while ((match = TOKEN_REGEX.exec(line)) !== null) {
    if (match.index > lastIndex) {
      parts.push(line.slice(lastIndex, match.index))
    }
    const token = match[0]
    const upper = token.toUpperCase()
    if (token.startsWith('--')) {
      parts.push(
        <span key={`${lineKey}-${match.index}`} className="text-[#71717A] italic">
          {token}
        </span>,
      )
    } else if (token.startsWith("'") && token.endsWith("'")) {
      parts.push(
        <span key={`${lineKey}-${match.index}`} className="text-[#10B981]">
          {token}
        </span>,
      )
    } else if (SQL_KEYWORDS.has(upper)) {
      const isMutation = upper === 'UPDATE' || upper === 'DELETE' || upper === 'INSERT' || upper === 'CREATE'
      parts.push(
        <span
          key={`${lineKey}-${match.index}`}
          className={isMutation ? 'text-[#F59E0B] font-semibold' : 'text-[#06B6D4] font-medium'}
        >
          {token}
        </span>,
      )
    } else if (/^\d/.test(token)) {
      parts.push(
        <span key={`${lineKey}-${match.index}`} className="text-[#F59E0B]">
          {token}
        </span>,
      )
    } else {
      parts.push(
        <span key={`${lineKey}-${match.index}`} className="text-[#FAFAFA]">
          {token}
        </span>,
      )
    }
    lastIndex = match.index + token.length
  }

  if (lastIndex < line.length) {
    parts.push(line.slice(lastIndex))
  }
  return parts
}

export default function SqlHighlight({ code, diffMode = false, className = '' }) {
  const lines = (code || '').split('\n')
  return (
    <pre
      className={`font-mono text-[11px] leading-[1.6] whitespace-pre min-w-0 ${className}`}
    >
      <div className="min-w-max py-1">
        {lines.map((line, idx) => {
          const trimmed = line.trim()
          const isAdd =
            diffMode &&
            (trimmed.startsWith('UPDATE') ||
              trimmed.startsWith('SET') ||
              trimmed.startsWith('DELETE') ||
              trimmed.startsWith('CREATE') ||
              trimmed.startsWith('gateway_fee') ||
              trimmed.startsWith('total_amount'))
          return (
            <div
              key={idx}
              className={`flex pr-3 ${
                isAdd
                  ? 'bg-[#10B981]/10 border-l-2 border-[#10B981] pl-2.5'
                  : 'border-l-2 border-transparent pl-2.5'
              }`}
            >
              <span className="select-none w-6 shrink-0 text-right pr-2.5 text-[#52525B] tabular-nums">
                {idx + 1}
              </span>
              <code className="whitespace-pre">{highlightLine(line, idx)}</code>
            </div>
          )
        })}
      </div>
    </pre>
  )
}
