"use client"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { api } from "../../../lib/api"
import { useProjectId } from "../layout"
import {
  LineChart, Line, BarChart, Bar, XAxis, YAxis, Tooltip,
  CartesianGrid, ResponsiveContainer, RadarChart, PolarGrid,
  PolarAngleAxis, Radar, Legend,
} from "recharts"

const PERIODS = [7, 14, 30, 90]
const PLATFORM_LABELS: Record<string, string> = {
  vk: "ВК", telegram: "TG", youtube: "YT", rutube: "RT", instagram: "IG", dzen: "ДЗ"
}

export default function AnalyticsPage() {
  const projectId = useProjectId()
  const [days, setDays] = useState(30)

  const { data, isLoading } = useQuery({
    queryKey: ["analytics", projectId, days],
    queryFn: () => api.analytics.dashboard(projectId, days),
  })

  const { data: reports = [] } = useQuery({
    queryKey: ["reports", projectId],
    queryFn: () => api.analytics.reports(projectId),
  })

  if (isLoading) return <p className="text-sm text-gray-600">Загрузка аналитики...</p>

  const totals = data?.totals
  const byPlatform = data?.by_platform ?? []
  const daily = data?.daily ?? []

  // Воронка
  const funnel = totals ? [
    { name: "Охват",       value: totals.reach },
    { name: "Просмотры",   value: totals.views },
    { name: "Лайки",       value: totals.likes },
    { name: "Комментарии", value: totals.comments },
    { name: "Репосты",     value: totals.shares },
  ] : []

  const maxFunnel = funnel[0]?.value || 1

  return (
    <div className="max-w-5xl space-y-6">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-lg font-semibold text-gray-100">Аналитика</h1>
          <p className="text-sm text-gray-500">Эффективность продвижения</p>
        </div>
        {/* Период */}
        <div className="flex gap-1 bg-gray-800 rounded-lg p-1">
          {PERIODS.map(d => (
            <button key={d} onClick={() => setDays(d)}
              className={`text-xs px-3 py-1 rounded-md transition-colors ${days === d ? "bg-gray-700 text-gray-100" : "text-gray-500 hover:text-gray-300"}`}>
              {d}д
            </button>
          ))}
        </div>
      </div>

      {/* Топ-метрики */}
      <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3">
        {[
          { label: "Охват",    val: fmt(totals?.reach ?? 0) },
          { label: "Просм.",   val: fmt(totals?.views ?? 0) },
          { label: "Лайки",    val: fmt(totals?.likes ?? 0) },
          { label: "Коммент.", val: fmt(totals?.comments ?? 0) },
          { label: "Репосты",  val: fmt(totals?.shares ?? 0) },
          { label: "ER",       val: `${totals?.avg_er ?? 0}%` },
        ].map(({ label, val }) => (
          <div key={label} className="card-sm">
            <p className="text-xs text-gray-500">{label}</p>
            <p className="text-lg font-semibold text-gray-100 mt-0.5">{val}</p>
          </div>
        ))}
      </div>

      {/* Двойной график */}
      {daily.length > 0 && (
        <div className="card">
          <h2 className="text-sm font-medium text-gray-300 mb-4">Динамика по дням</h2>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={daily} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
              <XAxis dataKey="day" tick={{ fill: "#6b7280", fontSize: 11 }} tickFormatter={(v: string) => v.slice(5)} />
              <YAxis tick={{ fill: "#6b7280", fontSize: 11 }} width={40} />
              <Tooltip contentStyle={{ background: "#111827", border: "1px solid #374151", borderRadius: 8, fontSize: 12 }} labelStyle={{ color: "#9ca3af" }} />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 11, color: "#9ca3af" }} />
              <Line type="monotone" dataKey="views" name="Просмотры" stroke="#4f6ef7" strokeWidth={2} dot={false} />
              <Line type="monotone" dataKey="likes" name="Лайки" stroke="#10b981" strokeWidth={1.5} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Платформы + Воронка */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {/* По платформам */}
        {byPlatform.length > 0 && (
          <div className="card">
            <h2 className="text-sm font-medium text-gray-300 mb-4">По платформам</h2>
            <ResponsiveContainer width="100%" height={180}>
              <BarChart data={byPlatform.map((p: any) => ({ ...p, name: PLATFORM_LABELS[p.platform] ?? p.platform }))} margin={{ top: 4, right: 8, bottom: 0, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" />
                <XAxis dataKey="name" tick={{ fill: "#6b7280", fontSize: 11 }} />
                <YAxis tick={{ fill: "#6b7280", fontSize: 11 }} width={40} />
                <Tooltip contentStyle={{ background: "#111827", border: "1px solid #374151", borderRadius: 8, fontSize: 12 }} />
                <Bar dataKey="views" name="Просмотры" fill="#4f6ef7" radius={[4,4,0,0]} />
                <Bar dataKey="likes" name="Лайки" fill="#10b981" radius={[4,4,0,0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        )}

        {/* Воронка */}
        <div className="card">
          <h2 className="text-sm font-medium text-gray-300 mb-4">Воронка вовлечённости</h2>
          <div className="space-y-2">
            {funnel.map(({ name, value }) => {
              const pct = maxFunnel > 0 ? (value / maxFunnel) * 100 : 0
              return (
                <div key={name} className="space-y-1">
                  <div className="flex justify-between text-xs text-gray-400">
                    <span>{name}</span>
                    <span>{fmt(value)}</span>
                  </div>
                  <div className="h-2 bg-gray-800 rounded-full overflow-hidden">
                    <div
                      className="h-full bg-brand-500 rounded-full transition-all"
                      style={{ width: `${pct.toFixed(1)}%` }}
                    />
                  </div>
                </div>
              )
            })}
          </div>
        </div>
      </div>

      {/* Отчёты */}
      {reports.length > 0 && (
        <div className="card">
          <h2 className="text-sm font-medium text-gray-300 mb-3">Отчёты от Аналитика</h2>
          <div className="space-y-2">
            {reports.map((r: any) => (
              <div key={r.id} className="flex items-center gap-3 py-2 border-b border-gray-800 last:border-0 text-sm">
                <span className={`text-xs px-2 py-0.5 rounded ${r.status === "approved" ? "badge-approved" : "badge-pending"}`}>
                  {r.period_type}
                </span>
                <span className="text-gray-400">
                  {r.period_start} — {r.period_end}
                </span>
                <div className="flex-1" />
                <span className="text-xs text-gray-600">
                  {new Date(r.created_at).toLocaleDateString("ru")}
                </span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}

function fmt(n: number) {
  if (n >= 1_000_000) return `${(n / 1_000_000).toFixed(1)}M`
  if (n >= 1_000) return `${(n / 1_000).toFixed(1)}K`
  return String(n)
}
