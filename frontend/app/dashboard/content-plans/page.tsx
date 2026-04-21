"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api } from "../../../lib/api"
import { useProjectId } from "../layout"

interface PlanEntry {
  day: number; date: string; platform: string; content_type: string
  topic: string; angle: string; publish_time: string; hashtags: string[]
}

const STATUS_CLASS: Record<string, string> = {
  draft: "badge-draft", pending_approval: "badge-pending",
  approved: "badge-approved", archived: "badge-draft",
}
const STATUS_LABEL: Record<string, string> = {
  draft: "Черновик", pending_approval: "На утверждении",
  approved: "Утверждён", archived: "Архив",
}
const TYPE_ICONS: Record<string, string> = {
  post: "📝", video: "🎬", carousel: "🖼", story: "⭕",
  short: "⚡", reel: "🎞", article: "📰",
}
const PLATFORM_COLORS: Record<string, string> = {
  vk: "bg-blue-900/30 text-blue-300",
  telegram: "bg-sky-900/30 text-sky-300",
  youtube: "bg-red-900/30 text-red-300",
  instagram: "bg-pink-900/30 text-pink-300",
  rutube: "bg-orange-900/30 text-orange-300",
  dzen: "bg-yellow-900/30 text-yellow-300",
}

export default function ContentPlansPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [selected, setSelected] = useState<number | null>(null)
  const [generating, setGenerating] = useState(false)
  const [days, setDays] = useState(30)

  const { data: plans = [], isLoading } = useQuery({
    queryKey: ["content-plans", projectId],
    queryFn: () => fetch(`/api/content-plans/${projectId}`, {
      headers: { Authorization: `Bearer ${localStorage.getItem("access_token")}` }
    }).then(r => r.json()),
  })

  async function generatePlan() {
    setGenerating(true)
    try {
      await fetch(`/api/content-plans/${projectId}/generate?days=${days}`, {
        method: "POST",
        headers: { Authorization: `Bearer ${localStorage.getItem("access_token")}` },
      })
      qc.invalidateQueries({ queryKey: ["content-plans", projectId] })
      qc.invalidateQueries({ queryKey: ["approvals", projectId] })
    } finally {
      setGenerating(false)
    }
  }

  async function generateContent(planId: number) {
    await fetch(`/api/content-plans/${projectId}/${planId}/generate-content`, {
      method: "POST",
      headers: { Authorization: `Bearer ${localStorage.getItem("access_token")}` },
    })
    qc.invalidateQueries({ queryKey: ["approvals", projectId] })
    alert("Контент создаётся. Проверь раздел Утверждения.")
  }

  const selectedPlan = plans.find((p: any) => p.id === selected) ?? plans[0]

  return (
    <div className="max-w-5xl space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-lg font-semibold text-gray-100">Контент-планы</h1>
          <p className="text-sm text-gray-500">Расписание публикаций по платформам</p>
        </div>
        <div className="flex items-center gap-2">
          <select
            className="bg-gray-800 border border-gray-700 rounded-lg text-sm text-gray-300 px-2 py-1.5 focus:outline-none"
            value={days}
            onChange={e => setDays(Number(e.target.value))}
          >
            {[14, 30, 45, 60].map(d => (
              <option key={d} value={d}>{d} дней</option>
            ))}
          </select>
          <button
            className="btn-primary text-sm"
            onClick={generatePlan}
            disabled={generating}
          >
            {generating ? "⏳ Создаю..." : "📅 Новый план"}
          </button>
        </div>
      </div>

      {generating && (
        <div className="card bg-blue-900/20 border-blue-800/40 text-sm text-blue-300 flex items-center gap-3">
          <span className="animate-spin">⟳</span>
          Контент-плановик строит план на {days} дней с учётом стратегии и платформ...
        </div>
      )}

      {isLoading ? (
        <p className="text-sm text-gray-600">Загрузка...</p>
      ) : plans.length === 0 ? (
        <div className="card text-center py-12">
          <p className="text-3xl mb-3">📅</p>
          <p className="text-sm text-gray-400 mb-1">Планов ещё нет</p>
          <p className="text-xs text-gray-600">
            Нажми «Новый план» — контент-плановик автоматически составит расписание
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {/* Список планов */}
          <div className="space-y-2">
            <p className="text-xs text-gray-500 font-medium uppercase tracking-wider px-1">Планы</p>
            {plans.map((p: any) => (
              <button
                key={p.id}
                onClick={() => setSelected(p.id)}
                className={`w-full text-left card-sm transition-colors ${
                  (selected === p.id || (!selected && p.id === plans[0]?.id))
                    ? "border-brand-500/50 bg-brand-500/10"
                    : "hover:border-gray-700"
                }`}
              >
                <div className="flex items-center gap-2">
                  <span className={`text-xs px-1.5 py-0.5 rounded ${STATUS_CLASS[p.status] ?? "badge-draft"}`}>
                    {STATUS_LABEL[p.status] ?? p.status}
                  </span>
                </div>
                <p className="text-xs text-gray-300 mt-1 font-medium">{p.period_start} — {p.period_end}</p>
                <p className="text-xs text-gray-600 mt-0.5">
                  {p.plan_data?.plan?.length ?? 0} публикаций
                </p>
              </button>
            ))}
          </div>

          {/* Просмотр плана */}
          <div className="lg:col-span-2">
            {selectedPlan && <PlanViewer plan={selectedPlan} onGenerateContent={() => generateContent(selectedPlan.id)} />}
          </div>
        </div>
      )}
    </div>
  )
}

function PlanViewer({ plan, onGenerateContent }: { plan: any; onGenerateContent: () => void }) {
  const entries: PlanEntry[] = plan.plan_data?.plan ?? []
  const [filter, setFilter] = useState<string>("")

  const filtered = filter
    ? entries.filter(e => e.platform === filter || e.content_type === filter)
    : entries

  const platforms = [...new Set(entries.map(e => e.platform))]

  return (
    <div className="card space-y-4">
      <div className="flex items-center justify-between">
        <div>
          <h2 className="text-sm font-semibold text-gray-200">
            {plan.period_start} — {plan.period_end}
          </h2>
          <p className="text-xs text-gray-500">{entries.length} публикаций</p>
        </div>
        {plan.status === "approved" && (
          <button className="btn-primary text-xs" onClick={onGenerateContent}>
            ✍️ Создать контент
          </button>
        )}
      </div>

      {/* Фильтр по платформе */}
      <div className="flex gap-1.5 flex-wrap">
        <button
          onClick={() => setFilter("")}
          className={`text-xs px-2.5 py-1 rounded-lg border transition-colors ${
            !filter ? "border-brand-500/50 bg-brand-500/15 text-brand-300" : "border-gray-700 text-gray-600"
          }`}
        >
          Все
        </button>
        {platforms.map(p => (
          <button
            key={p}
            onClick={() => setFilter(filter === p ? "" : p)}
            className={`text-xs px-2.5 py-1 rounded-lg border transition-colors ${
              filter === p
                ? "border-brand-500/50 bg-brand-500/15 text-brand-300"
                : "border-gray-700 text-gray-600 hover:text-gray-400"
            }`}
          >
            {p.toUpperCase()}
          </button>
        ))}
      </div>

      {/* Таблица записей */}
      <div className="space-y-1.5 max-h-[480px] overflow-y-auto pr-1">
        {filtered.map((entry, i) => (
          <div key={i} className="flex items-start gap-3 text-sm py-2 border-b border-gray-800 last:border-0">
            {/* Дата и время */}
            <div className="shrink-0 text-center w-14">
              <p className="text-xs text-gray-500">{entry.date?.slice(5)}</p>
              <p className="text-xs text-gray-700">{entry.publish_time}</p>
            </div>

            {/* Платформа */}
            <span className={`text-xs px-1.5 py-0.5 rounded shrink-0 font-medium ${PLATFORM_COLORS[entry.platform] ?? "bg-gray-800 text-gray-400"}`}>
              {entry.platform?.toUpperCase()}
            </span>

            {/* Тип */}
            <span className="text-base shrink-0" title={entry.content_type}>
              {TYPE_ICONS[entry.content_type] ?? "📄"}
            </span>

            {/* Тема */}
            <div className="flex-1 min-w-0">
              <p className="text-gray-200 truncate font-medium">{entry.topic}</p>
              {entry.angle && (
                <p className="text-xs text-gray-500 truncate">{entry.angle}</p>
              )}
              {entry.hashtags?.length > 0 && (
                <p className="text-xs text-gray-700 truncate mt-0.5">
                  {entry.hashtags.slice(0, 4).map((h: string) => `#${h}`).join(" ")}
                </p>
              )}
            </div>
          </div>
        ))}

        {filtered.length === 0 && (
          <p className="text-sm text-gray-600 text-center py-6">Нет записей</p>
        )}
      </div>
    </div>
  )
}
