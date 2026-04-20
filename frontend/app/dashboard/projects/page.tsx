"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type Project } from "../../../lib/api"

export default function ProjectsPage() {
  const qc = useQueryClient()
  const [starting, setStarting] = useState<number | null>(null)
  const [description, setDescription] = useState("")
  const [result, setResult] = useState<string | null>(null)

  const { data: projects = [] } = useQuery({ queryKey: ["projects"], queryFn: api.projects.list })

  const deleteProject = useMutation({
    mutationFn: (id: number) => api.projects.delete(id),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["projects"] }),
  })

  async function startPromotion(projectId: number) {
    if (!description.trim()) return
    try {
      const res = await api.projects.startPromotion(projectId, description)
      setResult(JSON.stringify(res.plan, null, 2))
      setStarting(null)
      setDescription("")
    } catch (e: any) {
      setResult(`Ошибка: ${e.message}`)
    }
  }

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Проекты</h1>
        <p className="text-sm text-gray-500">Управление проектами. Переключение — в топбаре.</p>
      </div>

      <div className="space-y-3">
        {projects.map((p: Project) => (
          <div key={p.id} className="card space-y-3">
            <div className="flex items-start gap-3">
              <div className="flex-1">
                <p className="text-sm font-medium text-gray-200">{p.name}</p>
                {p.description && <p className="text-xs text-gray-500 mt-0.5">{p.description}</p>}
                <p className="text-xs text-gray-700 mt-1">Создан: {new Date(p.created_at).toLocaleDateString("ru")}</p>
              </div>
              <span className={`text-xs px-2 py-0.5 rounded shrink-0 ${p.status === "active" ? "badge-approved" : "badge-draft"}`}>
                {p.status === "active" ? "активен" : p.status}
              </span>
            </div>

            <div className="flex gap-2 flex-wrap">
              <button
                onClick={() => setStarting(starting === p.id ? null : p.id)}
                className="btn-primary text-xs"
              >
                🚀 Запустить продвижение
              </button>
              <button
                onClick={() => { if (confirm(`Удалить «${p.name}»?`)) deleteProject.mutate(p.id) }}
                className="btn-danger text-xs"
              >
                Удалить
              </button>
            </div>

            {/* Форма запуска продвижения */}
            {starting === p.id && (
              <div className="bg-gray-800 rounded-lg p-3 space-y-3">
                <p className="text-xs text-gray-400">Опиши проект — CMO-агент запустит полный цикл анализа и стратегии</p>
                <textarea
                  className="input resize-none h-24 text-sm"
                  placeholder="Опиши проект: что это, для кого, какую проблему решает, что уникального..."
                  value={description}
                  onChange={e => setDescription(e.target.value)}
                  autoFocus
                />
                <div className="flex gap-2">
                  <button className="btn-ghost text-xs" onClick={() => setStarting(null)}>Отмена</button>
                  <button className="btn-primary text-xs flex-1" onClick={() => startPromotion(p.id)} disabled={!description.trim()}>
                    Запустить CMO-агента
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}

        {projects.length === 0 && (
          <div className="card text-center py-10">
            <p className="text-gray-600 text-sm">Нет проектов. Создай первый через кнопку «+ Новый проект» в топбаре.</p>
          </div>
        )}
      </div>

      {/* Ответ CMO */}
      {result && (
        <div className="card">
          <div className="flex items-center justify-between mb-2">
            <p className="text-sm font-medium text-gray-300">Ответ CMO-агента:</p>
            <button onClick={() => setResult(null)} className="text-gray-600 hover:text-gray-400 text-xs">Закрыть</button>
          </div>
          <pre className="text-xs text-gray-400 bg-gray-800 rounded-lg p-3 overflow-auto max-h-80 whitespace-pre-wrap">
            {result}
          </pre>
        </div>
      )}
    </div>
  )
}
