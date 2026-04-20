"use client"
import { useQuery } from "@tanstack/react-query"
import { api } from "../../lib/api"
import { useProjectId } from "./layout"
import { LineChart, Line, XAxis, YAxis, Tooltip, ResponsiveContainer, CartesianGrid } from "recharts"

const AGENT_LABELS: Record<string, string> = {
  cmo: "CMO-агент", market_analyst: "Аналитик рынка", strategist: "Стратег",
  content_planner: "Контент-плановик", copywriter: "Копирайтер",
  visual_producer: "Визуальный продюсер", seo: "SEO-специалист",
  publisher: "Публикатор", community: "Комьюнити", kpi_analyst: "Аналитик KPI",
  support: "Поддержка",
}

export default function DashboardHome() {
  const projectId = useProjectId()

  const { data: agents = [] }    = useQuery({ queryKey: ["agents", projectId], queryFn: () => api.agents.list(projectId) })
  const { data: approvals = [] } = useQuery({ queryKey: ["approvals", projectId], queryFn: () => api.approvals.list(projectId, "pending"), refetchInterval: 30_000 })
  const { data: analytics }      = useQuery({ queryKey: ["analytics", projectId], queryFn: () => api.analytics.dashboard(projectId, 14) })
  const { data: queueStatus }    = useQuery({ queryKey: ["queue", projectId], queryFn: () => api.publications.queueStatus(projectId), refetchInterval: 60_000 })
  const { data: upcoming = [] }  = useQuery({ queryKey: ["upcoming", projectId], queryFn: () => api.publications.list(projectId, "scheduled") })

  const enabledAgents = agents.filter((a: any) => a.is_enabled)

  return (
    <div className="space-y-6 max-w-5xl">
      {/* Заголовок */}
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Главная</h1>
        <p className="text-sm text-gray-500 mt-0.5">Сводка состояния отдела</p>
      </div>

      {/* Метрики верхней строки */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
        <StatCard label="Охват за 14 дней" value={fmt(analytics?.totals.reach ?? 0)} />
        <StatCard label="Просмотры" value={fmt(analytics?.totals.views ?? 0)} />
        <StatCard label="ER средний" value={`${analytics?.totals.avg_er ?? 0}%`} />
        <StatCard
          label="Буфер контента"
          value={`${queueStatus?.days_ahead ?? 0} дн.`}
          warn={!queueStatus?.buffer_ok}
        />
      </div>

      {/* Главная строка: утверждения + очередь */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* Ожидают утверждения */}
        <div className="card">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-medium text-gray-300">Ждут утверждения</h2>
            {approvals.length > 0 && (
              <span className="text-xs bg-amber-500 text-white rounded-full px-2 py-0.5">{approvals.length}</span>
            )}
          </div>
          {approvals.length === 0 ? (
            <p className="text-sm text-gray-600">Всё утверждено ✓</p>
          ) : (
            <ul className="space-y-2">
              {approvals.slice(0, 5).map((a: any) => (
                <li key={a.id} className="flex items-start gap-2 text-sm">
                  <span className="text-amber-400 mt-0.5 shrink-0">🔔</span>
                  <div className="min-w-0">
                    <p className="text-gray-200 truncate">{a.title ?? a.approval_type}</p>
                    <p className="text-gray-500 text-xs">{a.approval_type}</p>
                  </div>
                </li>
              ))}
              {approvals.length > 5 && (
                <li className="text-xs text-gray-600">...и ещё {approvals.length - 5}</li>
              )}
            </ul>
          )}
        </div>

        {/* Ближайшие публикации */}
        <div className="card">
          <h2 className="text-sm font-medium text-gray-300 mb-3">Ближайшие публикации</h2>
          {upcoming.length === 0 ? (
            <p className="text-sm text-gray-600">Очередь пуста</p>
          ) : (
            <ul className="space-y-2">
              {upcoming.slice(0, 5).map((p: any) => (
                <li key={p.id} className="flex items-center gap-2 text-sm">
                  <PlatformIcon platform={p.platform} />
                  <span className="text-gray-300 flex-1 truncate">{p.platform.toUpperCase()}</span>
                  <span className="text-gray-500 text-xs shrink-0">
                    {new Date(p.scheduled_for).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {/* График просмотров за 14 дней */}
      {analytics?.daily && analytics.daily.length > 0 && (
        <div className="card">
          <h2 className="text-sm font-medium text-gray-300 mb-4">Просмотры за 14 дней</h2>
          <ResponsiveContainer width="100%" height={160}>
            <LineChart data={analytics.daily} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
              <XAxis dataKey="day" tick={{ fill: "#6b7280", fontSize: 11 }} tickFormatter={(v: string) => v.slice(5)} />
              <YAxis tick={{ fill: "#6b7280", fontSize: 11 }} width={40} />
              <Tooltip
                contentStyle={{ background: "#111827", border: "1px solid #374151", borderRadius: 8, fontSize: 12 }}
                labelStyle={{ color: "#9ca3af" }}
              />
              <Line type="monotone" dataKey="views" stroke="#4f6ef7" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="likes" stroke="#10b981" strokeWidth={1.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
          <div className="flex gap-4 mt-2 text-xs text-gray-500">
            <span className="flex items-center gap-1.5"><span className="w-3 h-0.5 bg-brand-500 inline-block" />Просмотры</span>
            <span className="flex items-center gap-1.5"><span className="w-3 h-0.5 bg-emerald-500 inline-block" />Лайки</span>
          </div>
        </div>
      )}

      {/* Статус агентов */}
      <div className="card">
        <h2 className="text-sm font-medium text-gray-300 mb-3">Статус агентов</h2>
        <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-2">
          {agents.map((a: any) => (
            <div key={a.agent_type} className={`card-sm flex items-center gap-2 ${!a.is_enabled ? "opacity-40" : ""}`}>
              <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${a.is_enabled ? "bg-emerald-400" : "bg-gray-600"}`} />
              <div className="min-w-0">
                <p className="text-xs text-gray-300 truncate">{AGENT_LABELS[a.agent_type] ?? a.agent_type}</p>
                <p className="text-xs text-gray-600">{a.llm_provider}</p>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function StatCard({ label, value, warn }: { label: string; value: string; warn?: boolean }) {
  return (
    <div className={`card-sm ${warn ? "border-amber-700/50" : ""}`}>
      <p className="text-xs text-gray-500 mb-1">{label}</p>
      <p className={`text-xl font-semibold ${warn ? "text-amber-400" : "text-gray-100"}`}>{value}</p>
    </div>
  )
}

function PlatformIcon({ platform }: { platform: string }) {
  const icons: Record<string, string> = {
    vk: "В", telegram: "T", youtube: "Y", rutube: "R", instagram: "I", dzen: "Д"
  }
  return (
    <span className="w-5 h-5 rounded text-xs font-bold bg-gray-700 text-gray-300 flex items-center justify-center shrink-0">
      {icons[platform] ?? "?"}
    </span>
  )
}

function fmt(n: number) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(n)
}
