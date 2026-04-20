"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type Approval } from "../../../lib/api"
import { useProjectId } from "../layout"

const TYPE_LABELS: Record<string, string> = {
  strategy: "Стратегия", content: "Контент", content_plan: "Контент-план",
  report: "Отчёт", correction: "Корректировка",
}

export default function ApprovalsPage() {
  const projectId = useProjectId()
  const [filter, setFilter] = useState("pending")
  const qc = useQueryClient()

  const { data: approvals = [], isLoading } = useQuery({
    queryKey: ["approvals", projectId, filter],
    queryFn: () => api.approvals.list(projectId, filter),
    refetchInterval: filter === "pending" ? 20_000 : false,
  })

  const decide = useMutation({
    mutationFn: ({ id, decision, feedback }: { id: number; decision: string; feedback?: string }) =>
      api.approvals.decide(projectId, id, decision, feedback),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["approvals"] }),
  })

  return (
    <div className="max-w-3xl space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-gray-100">Утверждения</h1>
          <p className="text-sm text-gray-500">Всё что требует твоего решения</p>
        </div>
        {/* Фильтр статусов */}
        <div className="flex gap-1 bg-gray-800 rounded-lg p-1">
          {["pending","approved","rejected"].map(s => (
            <button
              key={s}
              onClick={() => setFilter(s)}
              className={`text-xs px-3 py-1 rounded-md transition-colors ${
                filter === s ? "bg-gray-700 text-gray-100" : "text-gray-500 hover:text-gray-300"
              }`}
            >
              {s === "pending" ? "Ожидают" : s === "approved" ? "Утверждены" : "Отклонены"}
            </button>
          ))}
        </div>
      </div>

      {isLoading && <p className="text-sm text-gray-600">Загрузка...</p>}

      {!isLoading && approvals.length === 0 && (
        <div className="card text-center py-10">
          <p className="text-3xl mb-2">✓</p>
          <p className="text-sm text-gray-500">
            {filter === "pending" ? "Всё утверждено — нечего ожидает решения" : "Нет записей"}
          </p>
        </div>
      )}

      <div className="space-y-3">
        {approvals.map((a: Approval) => (
          <ApprovalCard key={a.id} approval={a} onDecide={decide.mutate} loading={decide.isPending} />
        ))}
      </div>
    </div>
  )
}

function ApprovalCard({
  approval, onDecide, loading,
}: {
  approval: Approval
  onDecide: (args: { id: number; decision: string; feedback?: string }) => void
  loading: boolean
}) {
  const [expanded, setExpanded] = useState(false)
  const [feedback, setFeedback] = useState("")
  const [mode, setMode] = useState<null | "reject">(null)

  const isPending = approval.status === "pending"

  return (
    <div className="card space-y-3">
      {/* Заголовок */}
      <div className="flex items-start gap-3">
        <span className="text-lg mt-0.5">
          {approval.status === "pending" ? "🔔" : approval.status === "approved" ? "✅" : "❌"}
        </span>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className="text-xs badge-draft px-2 py-0.5 rounded">
              {TYPE_LABELS[approval.approval_type] ?? approval.approval_type}
            </span>
            <span className={`text-xs px-2 py-0.5 rounded ${
              approval.status === "pending" ? "badge-pending" :
              approval.status === "approved" ? "badge-approved" : "badge-failed"
            }`}>
              {approval.status === "pending" ? "ожидает" : approval.status === "approved" ? "утверждено" : "отклонено"}
            </span>
          </div>
          <p className="text-sm font-medium text-gray-200 mt-1">{approval.title ?? "Без названия"}</p>
          {approval.message && (
            <p className="text-xs text-gray-500 mt-0.5 line-clamp-2">{approval.message}</p>
          )}
        </div>
        <span className="text-xs text-gray-600 shrink-0">
          {new Date(approval.created_at).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
        </span>
      </div>

      {/* Данные (раскрывается) */}
      {approval.data && (
        <button onClick={() => setExpanded(!expanded)} className="text-xs text-gray-600 hover:text-gray-400 transition-colors">
          {expanded ? "Скрыть детали ↑" : "Посмотреть детали ↓"}
        </button>
      )}
      {expanded && approval.data && (
        <pre className="text-xs text-gray-400 bg-gray-800 rounded-lg p-3 overflow-auto max-h-60 whitespace-pre-wrap">
          {JSON.stringify(approval.data, null, 2)}
        </pre>
      )}

      {/* Фидбек (если есть) */}
      {approval.feedback_text && (
        <div className="bg-gray-800 rounded-lg px-3 py-2 text-xs text-gray-400">
          <span className="text-gray-600">Комментарий: </span>{approval.feedback_text}
        </div>
      )}

      {/* Кнопки действий (только для pending) */}
      {isPending && (
        <>
          {mode === "reject" ? (
            <div className="space-y-2">
              <textarea
                className="input resize-none h-16 text-xs"
                placeholder="Что нужно исправить? (агенты получат это задание)"
                value={feedback}
                onChange={e => setFeedback(e.target.value)}
                autoFocus
              />
              <div className="flex gap-2">
                <button className="btn-ghost text-xs" onClick={() => setMode(null)}>Отмена</button>
                <button
                  className="btn-danger text-xs flex-1"
                  onClick={() => onDecide({ id: approval.id, decision: "revision_requested", feedback })}
                  disabled={!feedback.trim() || loading}
                >
                  Отправить на доработку
                </button>
                <button
                  className="btn-danger text-xs"
                  onClick={() => onDecide({ id: approval.id, decision: "rejected", feedback })}
                  disabled={loading}
                >
                  Отклонить
                </button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2">
              <button
                className="text-xs bg-gray-800 hover:bg-gray-700 text-gray-400 px-3 py-1.5 rounded-lg transition-colors"
                onClick={() => setMode("reject")}
              >
                Скорректировать
              </button>
              <button
                className="btn-primary text-xs flex-1"
                onClick={() => onDecide({ id: approval.id, decision: "approved" })}
                disabled={loading}
              >
                ✓ Утвердить
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}
