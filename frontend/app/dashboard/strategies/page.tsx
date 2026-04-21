"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type StrategyItem } from "../../../lib/api"
import { useProjectId } from "../layout"

const STATUS_LABELS: Record<string, string> = {
  draft: "Черновик",
  pending_approval: "На утверждении",
  approved: "Активна",
  superseded: "Заменена",
  archived: "Архив",
}
const STATUS_CLASS: Record<string, string> = {
  draft: "badge-draft",
  pending_approval: "badge-pending",
  approved: "badge-approved",
  superseded: "badge-draft",
  archived: "badge-draft",
}

const SECTION_LABELS: Record<string, string> = {
  project_understanding: "Понимание проекта",
  positioning: "Позиционирование",
  utp: "УТП",
  tone_of_voice: "Tone of voice",
  content_pillars: "Контентные столпы",
  growth_strategy: "Стратегия роста",
  kpi: "KPI",
  priority_platforms: "Приоритетные платформы",
  target_audience: "Целевая аудитория",
  recommended_platforms: "Рекомендуемые платформы",
  content_opportunities: "Возможности контента",
  raw: "Содержание",
}

export default function StrategiesPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [selected, setSelected] = useState<number | null>(null)
  const [generating, setGenerating] = useState(false)

  const { data: strategies = [], isLoading } = useQuery({
    queryKey: ["strategies", projectId],
    queryFn: () => api.strategies.list(projectId),
  })

  const generate = useMutation({
    mutationFn: async () => {
      // Сначала создаём черновик, потом запускаем генерацию
      const draft = await api.strategies.create(projectId, {}, false)
      return api.strategies.generate(projectId, draft.id)
    },
    onSuccess: () => {
      qc.invalidateQueries({ queryKey: ["strategies", projectId] })
      qc.invalidateQueries({ queryKey: ["approvals", projectId] })
    },
  })

  const activeStrategy = strategies.find((s: StrategyItem) => s.status === "approved")
  const selectedStrategy = strategies.find((s: StrategyItem) => s.id === selected) ?? strategies[0]

  return (
    <div className="max-w-5xl space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-lg font-semibold text-gray-100">Стратегии</h1>
          <p className="text-sm text-gray-500">История версий маркетинговых стратегий</p>
        </div>
        <button
          className="btn-primary text-sm"
          onClick={() => generate.mutate()}
          disabled={generate.isPending}
        >
          {generate.isPending ? "⏳ Генерирую..." : "🎯 Новая стратегия"}
        </button>
      </div>

      {generate.isPending && (
        <div className="card bg-blue-900/20 border-blue-800/40 text-sm text-blue-300 flex items-center gap-3">
          <span className="animate-spin text-base">⟳</span>
          Стратег анализирует данные и формирует стратегию... (~1-2 минуты)
        </div>
      )}

      {isLoading ? (
        <p className="text-sm text-gray-600">Загрузка...</p>
      ) : strategies.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-3xl mb-3">🎯</p>
          <p className="text-sm text-gray-400 mb-1">Стратегий пока нет</p>
          <p className="text-xs text-gray-600">
            Нажми «Новая стратегия» — Стратег проведёт анализ и подготовит план продвижения
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Список версий */}
          <div className="space-y-2">
            <p className="text-xs text-gray-500 font-medium uppercase tracking-wider px-1">Версии</p>
            {strategies.map((s: StrategyItem) => (
              <button
                key={s.id}
                onClick={() => setSelected(s.id)}
                className={`w-full text-left card-sm transition-colors ${
                  (selected === s.id || (!selected && s.id === strategies[0]?.id))
                    ? "border-brand-500/50 bg-brand-500/10"
                    : "hover:border-gray-700"
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className={`text-xs px-1.5 py-0.5 rounded ${STATUS_CLASS[s.status] ?? "badge-draft"}`}>
                    {STATUS_LABELS[s.status] ?? s.status}
                  </span>
                  <span className="text-sm font-medium text-gray-300">v{s.version}</span>
                </div>
                <p className="text-xs text-gray-600 mt-1">
                  {new Date(s.created_at).toLocaleDateString("ru", { day: "2-digit", month: "long", year: "numeric" })}
                </p>
              </button>
            ))}
          </div>

          {/* Просмотр стратегии */}
          <div className="lg:col-span-2">
            {selectedStrategy && (
              <StrategyViewer strategy={selectedStrategy} />
            )}
          </div>
        </div>
      )}
    </div>
  )
}

function StrategyViewer({ strategy }: { strategy: StrategyItem }) {
  const content = strategy.content as Record<string, unknown>
  const [expanded, setExpanded] = useState<string | null>(null)

  // Собираем секции
  const sections = Object.entries(content).filter(([, v]) => v !== null && v !== undefined)

  return (
    <div className="card space-y-4">
      <div className="flex items-center gap-3 pb-3 border-b border-gray-800">
        <div>
          <h2 className="text-sm font-semibold text-gray-200">
            Стратегия v{strategy.version}
          </h2>
          <p className="text-xs text-gray-500 mt-0.5">
            {new Date(strategy.created_at).toLocaleString("ru")}
            {strategy.approved_at && ` · утверждена ${new Date(strategy.approved_at).toLocaleDateString("ru")}`}
          </p>
        </div>
        <div className="flex-1" />
        <span className={`text-xs px-2 py-1 rounded ${
          strategy.status === "approved" ? "badge-approved" :
          strategy.status === "pending_approval" ? "badge-pending" : "badge-draft"
        }`}>
          {STATUS_LABELS[strategy.status] ?? strategy.status}
        </span>
      </div>

      {/* Секции стратегии */}
      <div className="space-y-2">
        {sections.map(([key, value]) => {
          const label = SECTION_LABELS[key] ?? key.replace(/_/g, " ")
          const isOpen = expanded === key
          const displayValue = formatValue(value)

          return (
            <div key={key} className="border border-gray-800 rounded-lg overflow-hidden">
              <button
                className="w-full flex items-center justify-between px-3 py-2.5 text-sm hover:bg-gray-800/50 transition-colors"
                onClick={() => setExpanded(isOpen ? null : key)}
              >
                <span className="font-medium text-gray-300">{label}</span>
                <span className="text-gray-600 text-xs ml-2">{isOpen ? "▲" : "▼"}</span>
              </button>
              {isOpen && (
                <div className="px-3 pb-3 text-sm text-gray-400 border-t border-gray-800 pt-2">
                  {displayValue}
                </div>
              )}
              {!isOpen && (
                <div className="px-3 pb-2">
                  <p className="text-xs text-gray-600 truncate">{previewValue(value)}</p>
                </div>
              )}
            </div>
          )
        })}
      </div>

      {sections.length === 0 && (
        <p className="text-sm text-gray-600 text-center py-4">Стратегия пуста или в процессе генерации</p>
      )}
    </div>
  )
}

function formatValue(value: unknown): React.ReactNode {
  if (typeof value === "string") {
    return <p className="whitespace-pre-wrap leading-relaxed">{value}</p>
  }
  if (Array.isArray(value)) {
    return (
      <ul className="space-y-1 list-none">
        {value.map((item, i) => (
          <li key={i} className="flex gap-2">
            <span className="text-brand-500 shrink-0">·</span>
            <span>{typeof item === "object" ? JSON.stringify(item, null, 2) : String(item)}</span>
          </li>
        ))}
      </ul>
    )
  }
  if (typeof value === "object" && value !== null) {
    return (
      <pre className="text-xs overflow-auto bg-gray-800 rounded p-2 whitespace-pre-wrap">
        {JSON.stringify(value, null, 2)}
      </pre>
    )
  }
  return <span>{String(value)}</span>
}

function previewValue(value: unknown): string {
  if (typeof value === "string") return value.slice(0, 100)
  if (Array.isArray(value)) return value.slice(0, 3).join(", ")
  if (typeof value === "object") return JSON.stringify(value).slice(0, 100)
  return String(value).slice(0, 100)
}
