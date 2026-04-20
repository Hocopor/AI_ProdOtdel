"use client"
import { useState } from "react"
import { useQuery } from "@tanstack/react-query"
import { api, type ContentItem } from "../../../lib/api"
import { useProjectId } from "../layout"

const STATUS_LABELS: Record<string, string> = {
  draft: "Черновик", pending_approval: "На утверждении", approved: "Утверждён",
  scheduled: "Запланирован", published: "Опубликован", failed: "Ошибка",
}
const TYPE_LABELS: Record<string, string> = {
  post: "Пост", video: "Видео", carousel: "Карусель", story: "История",
  short: "Shorts", reel: "Reel", article: "Статья",
}
const STATUS_CLASS: Record<string, string> = {
  draft: "badge-draft", pending_approval: "badge-pending", approved: "badge-approved",
  scheduled: "badge-running", published: "badge-published", failed: "badge-failed",
}

export default function ContentPage() {
  const projectId = useProjectId()
  const [filter, setFilter] = useState<string>("all")
  const [selected, setSelected] = useState<ContentItem | null>(null)

  const { data: items = [], isLoading } = useQuery({
    queryKey: ["content", projectId, filter],
    queryFn: () => api.content.list(projectId, filter === "all" ? undefined : filter),
    refetchInterval: 30_000,
  })

  const filters = ["all", "draft", "pending_approval", "approved", "scheduled", "published"]

  return (
    <div className="max-w-5xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Контент</h1>
        <p className="text-sm text-gray-500">Весь контент, созданный агентами и вручную</p>
      </div>

      {/* Фильтры */}
      <div className="flex gap-1 flex-wrap">
        {filters.map(f => (
          <button key={f} onClick={() => setFilter(f)}
            className={`text-xs px-3 py-1.5 rounded-lg border transition-colors ${
              filter === f ? "border-brand-500/50 bg-brand-500/15 text-brand-300" : "border-gray-700 text-gray-600 hover:text-gray-400"
            }`}>
            {f === "all" ? "Все" : STATUS_LABELS[f] ?? f}
          </button>
        ))}
      </div>

      {isLoading && <p className="text-sm text-gray-600">Загрузка...</p>}

      {/* Список */}
      <div className="space-y-2">
        {items.map((item: ContentItem) => (
          <div
            key={item.id}
            className="card cursor-pointer hover:border-gray-700 transition-colors"
            onClick={() => setSelected(selected?.id === item.id ? null : item)}
          >
            <div className="flex items-start gap-3">
              <div className="flex-1 min-w-0">
                <div className="flex items-center gap-2 flex-wrap">
                  <span className={`text-xs px-2 py-0.5 rounded ${STATUS_CLASS[item.status] ?? "badge-draft"}`}>
                    {STATUS_LABELS[item.status] ?? item.status}
                  </span>
                  <span className="text-xs badge-draft px-2 py-0.5 rounded">
                    {TYPE_LABELS[item.content_type] ?? item.content_type}
                  </span>
                  {item.created_by_agent && (
                    <span className="text-xs text-gray-600">от {item.created_by_agent}</span>
                  )}
                </div>
                <p className="text-sm text-gray-200 mt-1 font-medium truncate">{item.title ?? "Без заголовка"}</p>
                {item.body_text && (
                  <p className="text-xs text-gray-500 mt-0.5 line-clamp-2">{item.body_text}</p>
                )}
              </div>
              <span className="text-xs text-gray-700 shrink-0">
                {new Date(item.created_at).toLocaleDateString("ru")}
              </span>
            </div>

            {/* Развёрнутый вид */}
            {selected?.id === item.id && (
              <div className="mt-3 pt-3 border-t border-gray-800 space-y-2">
                {item.body_text && (
                  <div>
                    <p className="text-xs text-gray-600 mb-1">Текст:</p>
                    <p className="text-sm text-gray-300 whitespace-pre-wrap">{item.body_text}</p>
                  </div>
                )}
                {item.media_urls?.length > 0 && (
                  <div>
                    <p className="text-xs text-gray-600 mb-1">Медиа ({item.media_urls.length}):</p>
                    <div className="flex gap-2 flex-wrap">
                      {item.media_urls.map((url, i) => (
                        <a key={i} href={url} target="_blank" rel="noreferrer" className="text-xs text-brand-400 hover:underline">
                          Файл {i + 1}
                        </a>
                      ))}
                    </div>
                  </div>
                )}
                {Object.keys(item.metadata ?? {}).length > 0 && (
                  <pre className="text-xs text-gray-500 bg-gray-800 rounded p-2 overflow-auto">
                    {JSON.stringify(item.metadata, null, 2)}
                  </pre>
                )}
              </div>
            )}
          </div>
        ))}

        {!isLoading && items.length === 0 && (
          <div className="card text-center py-10">
            <p className="text-gray-600 text-sm">Нет контента с данным статусом</p>
          </div>
        )}
      </div>
    </div>
  )
}
