"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type CommunityItem, type CommunityStats } from "../../../lib/api"
import { useProjectId } from "../layout"

const SENTIMENT_LABEL: Record<string, { label: string; cls: string; icon: string }> = {
  positive: { label: "Позитив",  cls: "text-green-400 bg-green-900/30",  icon: "👍" },
  negative: { label: "Негатив",  cls: "text-red-400 bg-red-900/30",    icon: "👎" },
  neutral:  { label: "Нейтраль", cls: "text-gray-400 bg-gray-800",      icon: "😐" },
}
const STATUS_LABEL: Record<string, { label: string; cls: string }> = {
  pending:   { label: "Ожидает",    cls: "badge-pending" },
  replied:   { label: "Отвечено",   cls: "badge-approved" },
  escalated: { label: "Эскалация", cls: "badge-failed" },
  ignored:   { label: "Игнор",      cls: "badge-draft" },
}
const PLATFORM_ICONS: Record<string, string> = {
  vk: "В", telegram: "T", youtube: "Y", instagram: "I"
}

export default function CommunityPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [filterStatus, setFilterStatus]     = useState<string>("pending")
  const [filterPlatform, setFilterPlatform] = useState<string>("")
  const [filterSentiment, setFilterSentiment] = useState<string>("")

  const { data: activities = [], isLoading } = useQuery({
    queryKey: ["community", projectId, filterStatus, filterPlatform, filterSentiment],
    queryFn: () => api.community.list(projectId, {
      status: filterStatus || undefined,
      platform: filterPlatform || undefined,
      sentiment: filterSentiment || undefined,
    }),
    refetchInterval: 60_000,
  })

  const { data: stats } = useQuery({
    queryKey: ["community-stats", projectId],
    queryFn: () => api.community.stats(projectId),
    refetchInterval: 120_000,
  })

  return (
    <div className="max-w-4xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Комьюнити</h1>
        <p className="text-sm text-gray-500">Комментарии и активность аудитории на всех платформах</p>
      </div>

      {/* Статистика */}
      {stats && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
          <StatCard label="Ожидают ответа" value={stats.pending_count} warn={stats.pending_count > 10} />
          <StatCard label="Эскалировано"   value={stats.escalated_count} warn={stats.escalated_count > 0} />
          <StatCard label="Позитивных"     value={stats.by_sentiment?.positive ?? 0} />
          <StatCard label="Негативных"     value={stats.by_sentiment?.negative ?? 0} />
        </div>
      )}

      {/* Тональность - пирог */}
      {stats && Object.keys(stats.by_sentiment ?? {}).length > 0 && (
        <div className="card">
          <p className="text-xs text-gray-500 mb-3 font-medium">Тональность</p>
          <div className="flex gap-4 flex-wrap">
            {Object.entries(stats.by_sentiment).map(([sentiment, count]) => {
              const info = SENTIMENT_LABEL[sentiment]
              return (
                <div key={sentiment} className="flex items-center gap-2">
                  <span className={`text-xs px-2 py-1 rounded ${info?.cls}`}>
                    {info?.icon} {info?.label ?? sentiment}
                  </span>
                  <span className="text-sm font-semibold text-gray-300">{count}</span>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Фильтры */}
      <div className="flex gap-2 flex-wrap items-center">
        <Select value={filterStatus} onChange={setFilterStatus} options={[
          { value: "", label: "Все статусы" },
          { value: "pending",   label: "Ожидают" },
          { value: "replied",   label: "Отвечено" },
          { value: "escalated", label: "Эскалация" },
          { value: "ignored",   label: "Игнор" },
        ]} />
        <Select value={filterSentiment} onChange={setFilterSentiment} options={[
          { value: "",         label: "Все тональности" },
          { value: "positive", label: "Позитив" },
          { value: "negative", label: "Негатив" },
          { value: "neutral",  label: "Нейтраль" },
        ]} />
        <Select value={filterPlatform} onChange={setFilterPlatform} options={[
          { value: "",         label: "Все платформы" },
          { value: "vk",       label: "ВКонтакте" },
          { value: "telegram", label: "Telegram" },
          { value: "youtube",  label: "YouTube" },
          { value: "instagram",label: "Instagram" },
        ]} />
      </div>

      {/* Список */}
      {isLoading ? (
        <p className="text-sm text-gray-600">Загрузка...</p>
      ) : activities.length === 0 ? (
        <div className="card text-center py-10">
          <p className="text-gray-600 text-sm">
            {filterStatus === "pending" ? "Нет новых комментариев — всё обработано ✓" : "Нет комментариев с данным фильтром"}
          </p>
        </div>
      ) : (
        <div className="space-y-3">
          {activities.map((a: CommunityItem) => (
            <ActivityCard key={a.id} activity={a} projectId={projectId}
              onAction={() => qc.invalidateQueries({ queryKey: ["community", projectId] })} />
          ))}
        </div>
      )}
    </div>
  )
}

function ActivityCard({ activity, projectId, onAction }: {
  activity: CommunityItem; projectId: number; onAction: () => void
}) {
  const qc = useQueryClient()
  const [showReply, setShowReply] = useState(false)
  const [replyText, setReplyText] = useState("")
  const [aiSuggestion, setAiSuggestion] = useState<string | null>(null)
  const [loadingAI, setLoadingAI] = useState(false)

  const sentiment = SENTIMENT_LABEL[activity.sentiment ?? "neutral"]
  const status    = STATUS_LABEL[activity.status]

  const reply = useMutation({
    mutationFn: (text: string) => api.community.reply(projectId, activity.id, text, true),
    onSuccess: () => { onAction(); setShowReply(false); setReplyText("") },
  })
  const escalate = useMutation({
    mutationFn: () => api.community.escalate(projectId, activity.id),
    onSuccess: onAction,
  })
  const ignore = useMutation({
    mutationFn: () => api.community.ignore(projectId, activity.id),
    onSuccess: onAction,
  })

  async function getAISuggestion() {
    setLoadingAI(true)
    try {
      const res = await api.community.aiReply(projectId, activity.id)
      setAiSuggestion(res.suggested_reply)
      setReplyText(res.suggested_reply)
    } finally {
      setLoadingAI(false)
    }
  }

  const isPending = activity.status === "pending"

  return (
    <div className={`card space-y-3 ${activity.status === "escalated" ? "border-red-800/50" : ""}`}>
      {/* Шапка */}
      <div className="flex items-start gap-3">
        <div className={`w-5 h-5 rounded text-xs font-bold flex items-center justify-center shrink-0 bg-gray-700 text-gray-400`}>
          {PLATFORM_ICONS[activity.platform] ?? "?"}
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <span className={`text-xs px-2 py-0.5 rounded ${status?.cls ?? "badge-draft"}`}>
              {status?.label ?? activity.status}
            </span>
            <span className={`text-xs px-2 py-0.5 rounded ${sentiment?.cls}`}>
              {sentiment?.icon} {sentiment?.label ?? activity.sentiment}
            </span>
            {activity.author_name && (
              <span className="text-xs text-gray-600">{activity.author_name}</span>
            )}
          </div>
          <p className="text-sm text-gray-200 mt-1.5 leading-relaxed">{activity.content}</p>
        </div>
        <span className="text-xs text-gray-700 shrink-0">
          {new Date(activity.created_at).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
        </span>
      </div>

      {/* Наш ответ (если есть) */}
      {activity.our_reply && (
        <div className="bg-brand-500/10 border border-brand-500/20 rounded-lg px-3 py-2 text-sm text-gray-300">
          <p className="text-xs text-gray-600 mb-1">Наш ответ:</p>
          {activity.our_reply}
        </div>
      )}

      {/* Действия (только для pending) */}
      {isPending && (
        <>
          {showReply ? (
            <div className="space-y-2">
              <div className="flex gap-2">
                <textarea
                  className="input resize-none h-16 text-sm flex-1"
                  placeholder="Текст ответа..."
                  value={replyText}
                  onChange={e => setReplyText(e.target.value)}
                  autoFocus
                />
              </div>
              {aiSuggestion && (
                <p className="text-xs text-gray-600">AI предложил ответ ↑ (можешь отредактировать)</p>
              )}
              <div className="flex gap-2 flex-wrap">
                <button className="btn-ghost text-xs" onClick={() => setShowReply(false)}>Отмена</button>
                <button
                  className="text-xs bg-gray-800 hover:bg-gray-700 text-brand-400 px-3 py-1.5 rounded-lg transition-colors"
                  onClick={getAISuggestion}
                  disabled={loadingAI}
                >
                  {loadingAI ? "Думаю..." : "✨ AI ответ"}
                </button>
                <button
                  className="btn-primary text-xs flex-1"
                  onClick={() => reply.mutate(replyText)}
                  disabled={!replyText.trim() || reply.isPending}
                >
                  {reply.isPending ? "Отправляю..." : "Опубликовать ответ"}
                </button>
              </div>
            </div>
          ) : (
            <div className="flex gap-2 flex-wrap">
              <button onClick={() => ignore.mutate()} className="btn-ghost text-xs">Игнор</button>
              <button
                onClick={() => escalate.mutate()}
                className="text-xs bg-red-900/20 hover:bg-red-900/40 text-red-400 px-3 py-1.5 rounded-lg transition-colors"
                disabled={escalate.isPending}
              >
                ⚠ Эскалировать
              </button>
              <button onClick={() => setShowReply(true)} className="btn-primary text-xs flex-1">
                Ответить
              </button>
            </div>
          )}
        </>
      )}
    </div>
  )
}

function StatCard({ label, value, warn }: { label: string; value: number; warn?: boolean }) {
  return (
    <div className={`card-sm ${warn ? "border-amber-700/50" : ""}`}>
      <p className="text-xs text-gray-500">{label}</p>
      <p className={`text-xl font-semibold mt-0.5 ${warn ? "text-amber-400" : "text-gray-100"}`}>{value}</p>
    </div>
  )
}

function Select({ value, onChange, options }: {
  value: string; onChange: (v: string) => void
  options: Array<{ value: string; label: string }>
}) {
  return (
    <select
      className="bg-gray-800 border border-gray-700 rounded-lg text-sm text-gray-300 px-2.5 py-1.5 focus:outline-none focus:border-brand-500"
      value={value}
      onChange={e => onChange(e.target.value)}
    >
      {options.map(o => <option key={o.value} value={o.value}>{o.label}</option>)}
    </select>
  )
}
