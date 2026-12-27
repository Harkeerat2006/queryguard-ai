import React, { useCallback, useEffect, useRef, useState } from 'react'
import {
  fetchHealth,
  fetchIncidentDetail,
  fetchIncidents,
  resetIncident,
  resolveIncident,
  streamInvestigation,
} from './api'
import TopBar from './components/TopBar'
import IncidentRail from './components/IncidentRail'
import KpiChart from './components/KpiChart'
import AgentTrace from './components/AgentTrace'
import ActionOpsDrawer from './components/ActionOpsDrawer'
import SqlGuardModal from './components/SqlGuardModal'
import TicketModal from './components/TicketModal'

export default function App() {
  const [health, setHealth] = useState(null)
  const [incidents, setIncidents] = useState([])
  const [selectedId, setSelectedId] = useState(null)
  const [timeseriesMap, setTimeseriesMap] = useState({})
  const [traceMap, setTraceMap] = useState({})
  const [reportMap, setReportMap] = useState({})
  const [modeMap, setModeMap] = useState({})

  const [mode, setMode] = useState('replay')
  const [isInvestigating, setIsInvestigating] = useState(false)
  const [isResolving, setIsResolving] = useState(false)
  const [errorMsg, setErrorMsg] = useState(null)
  const [sqlGuardOpen, setSqlGuardOpen] = useState(false)
  const [activeTicket, setActiveTicket] = useState(null)

  const abortRef = useRef(null)

  const loadBootstrap = useCallback(async () => {
    try {
      const [h, incResp] = await Promise.all([fetchHealth(), fetchIncidents()])
      setHealth(h)
      setMode(h.default_mode || 'replay')
      const list = incResp.incidents || []
      setIncidents(list)
      if (list.length > 0) {
        setSelectedId((prev) => prev || list[0].incident_id)
      }
      // Hydrate any persisted remediation report from resolved tickets
      const hydrated = {}
      list.forEach((inc) => {
        if (inc.ticket?.report) hydrated[inc.incident_id] = inc.ticket.report
      })
      setReportMap((prev) => ({ ...hydrated, ...prev }))
      setErrorMsg(null)
    } catch (err) {
      setErrorMsg(`Backend unreachable: ${err.message}. Start FastAPI on port 8000.`)
    }
  }, [])

  useEffect(() => {
    loadBootstrap()
  }, [loadBootstrap])

  useEffect(() => {
    if (!selectedId) return
    let cancelled = false
    fetchIncidentDetail(selectedId)
      .then((data) => {
        if (cancelled) return
        setTimeseriesMap((prev) => ({ ...prev, [selectedId]: data.timeseries || [] }))
        setIncidents((prev) =>
          prev.map((i) => (i.incident_id === selectedId ? data.incident : i)),
        )
        if (data.incident?.ticket?.report) {
          setReportMap((prev) => ({ ...prev, [selectedId]: data.incident.ticket.report }))
        }
      })
      .catch((err) => {
        if (!cancelled) setErrorMsg(err.message)
      })
    return () => {
      cancelled = true
    }
  }, [selectedId])

  const selectedIncident = incidents.find((i) => i.incident_id === selectedId) || null
  const currentTimeseries = selectedId ? timeseriesMap[selectedId] || [] : []
  const currentTrace = selectedId ? traceMap[selectedId] || [] : []
  const currentReport = selectedId ? reportMap[selectedId] || null : null
  const activeModeLabel = selectedId ? modeMap[selectedId] || null : null

  const handleSelectIncident = (id) => {
    if (isInvestigating) return
    setSelectedId(id)
    setErrorMsg(null)
  }

  const handleRunTriage = async () => {
    if (!selectedId || isInvestigating) return
    abortRef.current?.abort()
    const controller = new AbortController()
    abortRef.current = controller

    const targetId = selectedId
    setIsInvestigating(true)
    setErrorMsg(null)
    setTraceMap((prev) => ({ ...prev, [targetId]: [] }))
    setReportMap((prev) => ({ ...prev, [targetId]: null }))
    setIncidents((prev) =>
      prev.map((i) =>
        i.incident_id === targetId && i.status !== 'RESOLVED'
          ? { ...i, status: 'INVESTIGATING' }
          : i,
      ),
    )

    try {
      await streamInvestigation(
        targetId,
        mode,
        (ev) => {
          if (ev.mode) {
            setModeMap((prev) => ({ ...prev, [targetId]: ev.mode }))
          }
          if (ev.type === 'thinking') {
            setTraceMap((prev) => ({
              ...prev,
              [targetId]: [
                ...(prev[targetId] || []),
                {
                  id: `${ev.timestamp}-${Math.random()}`,
                  kind: 'thinking',
                  stage: ev.stage,
                  message: ev.message,
                },
              ],
            }))
          } else if (ev.type === 'tool_call') {
            setTraceMap((prev) => ({
              ...prev,
              [targetId]: [
                ...(prev[targetId] || []),
                {
                  id: ev.call_id,
                  kind: 'tool',
                  tool_name: ev.tool_name,
                  summary: ev.summary || '',
                  args: ev.args,
                  sql: ev.sql,
                  status: 'running',
                },
              ],
            }))
          } else if (ev.type === 'tool_result') {
            setTraceMap((prev) => ({
              ...prev,
              [targetId]: (prev[targetId] || []).map((item) =>
                item.id === ev.call_id
                  ? {
                      ...item,
                      status: ev.status,
                      duration_ms: ev.duration_ms,
                      sql: ev.sql || item.sql,
                      columns: ev.columns,
                      rows: ev.rows,
                      row_count: ev.row_count,
                      truncated: ev.truncated,
                      error_message: ev.error_message,
                    }
                  : item,
              ),
            }))
          } else if (ev.type === 'remediation_ready') {
            setReportMap((prev) => ({ ...prev, [targetId]: ev.report }))
          } else if (ev.type === 'error') {
            setErrorMsg(ev.message || 'Investigation stream failed.')
          }
        },
        controller.signal,
      )
    } catch (err) {
      if (err.name !== 'AbortError') {
        setErrorMsg(`Triage stream error: ${err.message}`)
      }
    } finally {
      setIsInvestigating(false)
    }
  }

  const handleApproveRemediation = async () => {
    if (!selectedId || !currentReport || isResolving) return
    setIsResolving(true)
    try {
      const resp = await resolveIncident(selectedId, currentReport)
      setIncidents((prev) =>
        prev.map((i) =>
          i.incident_id === selectedId
            ? { ...i, status: 'RESOLVED', resolved_at: resp.ticket.resolved_at, ticket: resp.ticket }
            : i,
        ),
      )
      setActiveTicket(resp.ticket)
    } catch (err) {
      setErrorMsg(err.message)
    } finally {
      setIsResolving(false)
    }
  }

  const handleResetIncident = async () => {
    if (!selectedId) return
    try {
      await resetIncident(selectedId)
      setIncidents((prev) =>
        prev.map((i) =>
          i.incident_id === selectedId
            ? { ...i, status: 'OPEN', resolved_at: null, ticket: null }
            : i,
        ),
      )
      setTraceMap((prev) => ({ ...prev, [selectedId]: [] }))
      setReportMap((prev) => ({ ...prev, [selectedId]: null }))
      setModeMap((prev) => ({ ...prev, [selectedId]: null }))
    } catch (err) {
      setErrorMsg(err.message)
    }
  }

  return (
    <div className="h-screen w-screen flex flex-col bg-[#09090B] text-[#FAFAFA] overflow-hidden">
      <TopBar
        health={health}
        mode={mode}
        onModeChange={setMode}
        onOpenSqlGuard={() => setSqlGuardOpen(true)}
        isInvestigating={isInvestigating}
      />

      {errorMsg && (
        <div className="px-4 py-1.5 bg-[#EF4444]/15 border-b border-[#EF4444]/40 font-mono text-[11px] text-[#EF4444] flex items-center justify-between">
          <span>{errorMsg}</span>
          <button
            type="button"
            onClick={() => setErrorMsg(null)}
            className="underline text-[#FAFAFA]/80 hover:text-[#FAFAFA]"
          >
            dismiss
          </button>
        </div>
      )}

      {/* Full-Height 3-Pane Command Center */}
      <main className="flex-1 flex min-h-0 overflow-hidden">
        <IncidentRail
          incidents={incidents}
          selectedId={selectedId}
          onSelect={handleSelectIncident}
          health={health}
        />

        {/* Center Stage: Top half KPI Chart + Bottom half Live Agent Execution Trace */}
        <div className="flex-1 flex flex-col min-w-0 min-h-0 overflow-hidden">
          <div className="h-[46%] min-h-[250px] shrink-0">
            <KpiChart
              incident={selectedIncident}
              timeseries={currentTimeseries}
              isInvestigating={isInvestigating}
              onRunTriage={handleRunTriage}
              onResetIncident={handleResetIncident}
            />
          </div>
          <div className="flex-1 min-h-0 overflow-hidden">
            <AgentTrace
              traceItems={currentTrace}
              isInvestigating={isInvestigating}
              activeModeLabel={activeModeLabel}
            />
          </div>
        </div>

        <ActionOpsDrawer
          incident={selectedIncident}
          report={currentReport}
          isInvestigating={isInvestigating}
          isResolving={isResolving}
          onApprove={handleApproveRemediation}
          onViewTicket={() => setActiveTicket(selectedIncident?.ticket || null)}
        />
      </main>

      <SqlGuardModal open={sqlGuardOpen} onClose={() => setSqlGuardOpen(false)} />
      <TicketModal ticket={activeTicket} onClose={() => setActiveTicket(null)} />
    </div>
  )
}
