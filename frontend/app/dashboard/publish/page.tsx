"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type Publication } from "../../../lib/api"
import { useProjectId } from "../layout"

const PLATFORMS = ["vk", "telegram", "youtube", "rutube", "instagram", "dzen"]
const PLATFORM_LABELS: Record<string, string> = {
  vk: "ВКонтакте", telegram: "Telegram", youtube: "YouTube",
  rutube: "RuTube", instagram: "Instagram", dzen: "Яндекс.Дзен",
}

export default function PublishPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [tab, setTab] = useState<"queue" | "new">("queue")

  const { data: publications = [] } = useQuery({
    queryKey: ["publications", projectId],
    queryFn: () => api.publications.list(projectId),
    refetchInterval: 30_000,
  })
  const { data: queueStatus } = useQuery({
    queryKey: ["queue", projectId],
    queryFn: () => api.publications.queueStatus(projectId),
    refetchInterval: 60_000,
  })

  const cancel = useMutation({
    mutationFn: (pubId: number) => api.publications.cancel(projectId, pubId),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["publications"] }),
  })

  const scheduled = publications.filter((p: Publication) => p.status === "scheduled")
  const published  = publications.filter((p: Publication) => p.status === "published")
  const failed     = publications.filter((p: Publication) => p.status === "failed")

  return (
    <div className="max-w-4xl space-y-5">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-lg font-semibold text-gray-100">Публикации</h1>
          <p className="text-sm text-gray-500">Очередь и ручная публикация</p>
        </div>
        {/* Буфер */}
        <div className={`card-sm text-right ${!queueStatus?.buffer_ok ? "border-amber-700/50" : ""}`}>
          <p className="text-xs text-gray-500">Буфер</p>
          <p className={`text-lg font-semibold ${queueStatus?.buffer_ok ? "text-emerald-400" : "text-amber-400"}`}>
            {queueStatus?.days_ahead ?? 0} дн.
          </p>
        </div>
      </div>

      {/* Табы */}
      <div className="flex gap-1 bg-gray-800 rounded-lg p-1 w-fit">
        {(["queue", "new"] as const).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`text-sm px-4 py-1.5 rounded-md transition-colors ${tab === t ? "bg-gray-700 text-gray-100" : "text-gray-500 hover:text-gray-300"}`}>
            {t === "queue" ? `Очередь (${scheduled.length})` : "Новая публикация"}
          </button>
        ))}
      </div>

      {tab === "queue" ? (
        <div className="space-y-4">
          {/* Запланированные */}
          <Section title="Запланировано" count={scheduled.length}>
            {scheduled.map((p: Publication) => (
              <PubRow key={p.id} pub={p} onCancel={() => cancel.mutate(p.id)} />
            ))}
          </Section>

          {/* Ошибки */}
          {failed.length > 0 && (
            <Section title="Ошибки" count={failed.length} warn>
              {failed.map((p: Publication) => (
                <PubRow key={p.id} pub={p} />
              ))}
            </Section>
          )}

          {/* Опубликованные */}
          <Section title="Опубликовано" count={published.length}>
            {published.slice(0, 10).map((p: Publication) => (
              <PubRow key={p.id} pub={p} />
            ))}
          </Section>
        </div>
      ) : (
        <NewPublicationForm projectId={projectId} onDone={() => { setTab("queue"); qc.invalidateQueries({ queryKey: ["publications"] }) }} />
      )}
    </div>
  )
}

function Section({ title, count, warn, children }: { title: string; count: number; warn?: boolean; children: React.ReactNode }) {
  if (count === 0) return null
  return (
    <div className="card space-y-2">
      <h2 className={`text-sm font-medium ${warn ? "text-amber-400" : "text-gray-300"}`}>{title} · {count}</h2>
      <div className="space-y-1.5">{children}</div>
    </div>
  )
}

function PubRow({ pub, onCancel }: { pub: Publication; onCancel?: () => void }) {
  const statusClass: Record<string, string> = {
    scheduled: "badge-pending", published: "badge-published", failed: "badge-failed",
    publishing: "badge-running", cancelled: "badge-draft",
  }
  return (
    <div className="flex items-center gap-3 text-sm py-1 border-b border-gray-800 last:border-0">
      <span className={`text-xs px-1.5 py-0.5 rounded ${statusClass[pub.status] ?? "badge-draft"}`}>
        {pub.platform.toUpperCase()}
      </span>
      <span className="text-gray-400 flex-1 truncate">{pub.platform_url ?? "—"}</span>
      <span className="text-gray-600 text-xs shrink-0">
        {new Date(pub.scheduled_for).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
      </span>
      {onCancel && pub.status === "scheduled" && (
        <button onClick={onCancel} className="text-xs text-red-500 hover:text-red-400 shrink-0">✕</button>
      )}
    </div>
  )
}

function NewPublicationForm({ projectId, onDone }: { projectId: number; onDone: () => void }) {
  const [text, setText] = useState("")
  const [platforms, setPlatforms] = useState<string[]>([])
  const [scheduleAt, setScheduleAt] = useState("")
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState("")

  const togglePlatform = (p: string) =>
    setPlatforms(prev => prev.includes(p) ? prev.filter(x => x !== p) : [...prev, p])

  async function submit() {
    if (!text || platforms.length === 0) { setError("Введи текст и выбери хотя бы одну платформу"); return }
    setLoading(true)
    setError("")
    try {
      await api.publications.schedule(projectId, {
        body_text: text, platforms,
        scheduled_for: scheduleAt || undefined,
      })
      onDone()
    } catch (e: any) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card space-y-4 max-w-2xl">
      <div>
        <label className="block text-sm text-gray-400 mb-1.5">Текст публикации</label>
        <textarea className="input resize-none h-28" placeholder="Текст поста..." value={text} onChange={e => setText(e.target.value)} />
      </div>

      <div>
        <label className="block text-sm text-gray-400 mb-2">Платформы</label>
        <div className="flex flex-wrap gap-2">
          {PLATFORMS.map(p => (
            <button key={p} onClick={() => togglePlatform(p)}
              className={`text-sm px-3 py-1.5 rounded-lg border transition-colors ${
                platforms.includes(p)
                  ? "border-brand-500 bg-brand-500/20 text-brand-300"
                  : "border-gray-700 bg-gray-800 text-gray-500 hover:text-gray-300"
              }`}>
              {PLATFORM_LABELS[p]}
            </button>
          ))}
        </div>
      </div>

      <div>
        <label className="block text-sm text-gray-400 mb-1.5">Дата и время публикации (пусто = сейчас)</label>
        <input type="datetime-local" className="input" value={scheduleAt} onChange={e => setScheduleAt(e.target.value)} />
      </div>

      {error && <p className="text-sm text-red-400">{error}</p>}

      <div className="flex gap-2">
        <button className="btn-primary flex-1" onClick={submit} disabled={loading}>
          {loading ? "Публикую..." : scheduleAt ? "Запланировать" : "Опубликовать сейчас"}
        </button>
      </div>
    </div>
  )
}
