"use client"
import { useState, useEffect } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useProjectId } from "../layout"

async function apiFetch(path: string, opts: RequestInit = {}) {
  const token = localStorage.getItem("access_token") || ""
  const res = await fetch(`/api${path}`, {
    ...opts,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(opts.headers || {}) },
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

interface QueueStatus {
  active_video_jobs: number
  max_concurrent_video: number
  video_slots_free: number
  pending_in_queue: number
  sora_configured: boolean
}

interface GenerateForm {
  prompt: string
  gen_type: "video" | "image"
  aspect_ratio: string
  duration_seconds: number
}

const ASPECT_RATIOS = ["16:9", "9:16", "1:1"]
const DURATIONS = [5, 10, 15, 20]

const RATIO_LABELS: Record<string, string> = {
  "16:9": "Горизонталь (YouTube, RuTube)",
  "9:16": "Вертикаль (Reels, Shorts, Stories)",
  "1:1":  "Квадрат (посты ВК, Instagram)",
}

export default function SoraPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [jobs, setJobs] = useState<Array<{ job_id: string; status: string; prompt: string; submitted_at: string }>>([])
  const [form, setForm] = useState<GenerateForm>({ prompt: "", gen_type: "image", aspect_ratio: "1:1", duration_seconds: 5 })
  const [submitting, setSubmitting] = useState(false)
  const [submitResult, setSubmitResult] = useState<string | null>(null)

  const { data: queue } = useQuery<QueueStatus>({
    queryKey: ["sora-queue"],
    queryFn: () => apiFetch("/sora/queue"),
    refetchInterval: 10_000,
  })

  // Загружаем историю задач из localStorage
  useEffect(() => {
    const saved = localStorage.getItem(`sora_jobs_${projectId}`)
    if (saved) setJobs(JSON.parse(saved))
  }, [projectId])

  async function submit() {
    if (!form.prompt.trim()) return
    setSubmitting(true)
    setSubmitResult(null)
    try {
      // Для теста используем content_item_id=0
      const res = await apiFetch("/sora/submit", {
        method: "POST",
        body: JSON.stringify({
          content_item_id: 0,
          project_id: projectId,
          prompt: form.prompt,
          gen_type: form.gen_type,
          aspect_ratio: form.aspect_ratio,
          duration_seconds: form.duration_seconds,
        }),
      })
      const newJob = {
        job_id: res.job_id,
        status: "queued",
        prompt: form.prompt,
        submitted_at: new Date().toISOString(),
      }
      const updated = [newJob, ...jobs].slice(0, 20)
      setJobs(updated)
      localStorage.setItem(`sora_jobs_${projectId}`, JSON.stringify(updated))
      setSubmitResult(`✓ Задача поставлена в очередь. ID: ${res.job_id.slice(0, 8)}...`)
      setForm(f => ({ ...f, prompt: "" }))
      qc.invalidateQueries({ queryKey: ["sora-queue"] })
    } catch (e: any) {
      setSubmitResult(`✗ Ошибка: ${e.message}`)
    } finally {
      setSubmitting(false)
    }
  }

  async function refreshJob(jobId: string) {
    try {
      const res = await apiFetch(`/sora/status/${jobId}`)
      setJobs(prev => {
        const updated = prev.map(j => j.job_id === jobId ? { ...j, status: res.status } : j)
        localStorage.setItem(`sora_jobs_${projectId}`, JSON.stringify(updated))
        return updated
      })
    } catch {}
  }

  const STATUS_CLASS: Record<string, string> = {
    queued: "badge-pending", generating: "badge-running",
    done: "badge-published", failed: "badge-failed",
  }
  const STATUS_LABEL: Record<string, string> = {
    queued: "В очереди", generating: "⟳ Генерируется",
    done: "✓ Готово", failed: "✗ Ошибка",
  }

  return (
    <div className="max-w-3xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Sora — генерация визуала</h1>
        <p className="text-sm text-gray-500">Создание изображений и видео через ChatGPT Sora (Business)</p>
      </div>

      {/* Статус очереди */}
      {queue && (
        <div className={`card ${!queue.sora_configured ? "border-amber-800/40" : ""}`}>
          {!queue.sora_configured ? (
            <p className="text-sm text-amber-400">⚠ Sora не настроена. Добавь SORA_EMAIL и SORA_PASSWORD в .env</p>
          ) : (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
              <div>
                <p className="text-xs text-gray-500">Видео слоты</p>
                <p className="text-lg font-semibold text-gray-100">
                  {queue.active_video_jobs}/{queue.max_concurrent_video}
                </p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Свободно</p>
                <p className={`text-lg font-semibold ${queue.video_slots_free > 0 ? "text-green-400" : "text-amber-400"}`}>
                  {queue.video_slots_free} слота
                </p>
              </div>
              <div>
                <p className="text-xs text-gray-500">В очереди</p>
                <p className="text-lg font-semibold text-gray-100">{queue.pending_in_queue}</p>
              </div>
              <div>
                <p className="text-xs text-gray-500">Статус</p>
                <p className="text-sm text-green-400 mt-1">● Воркер активен</p>
              </div>
            </div>
          )}
        </div>
      )}

      {/* Форма генерации */}
      <div className="card space-y-4">
        <h2 className="text-sm font-semibold text-gray-200">Новая генерация</h2>

        {/* Тип */}
        <div className="flex gap-2">
          {(["image", "video"] as const).map(t => (
            <button key={t} onClick={() => setForm(f => ({
              ...f, gen_type: t,
              aspect_ratio: t === "video" ? "16:9" : "1:1",
            }))}
              className={`flex-1 py-2 text-sm rounded-lg border transition-colors ${
                form.gen_type === t
                  ? "border-brand-500/50 bg-brand-500/15 text-brand-300 font-medium"
                  : "border-gray-700 text-gray-500 hover:text-gray-300"
              }`}>
              {t === "image" ? "🖼 Изображение" : "🎬 Видео"}
            </button>
          ))}
        </div>

        {/* Промпт */}
        <div>
          <label className="block text-xs text-gray-400 mb-1.5">Промпт (на английском)</label>
          <textarea
            className="input resize-none h-20 text-sm"
            placeholder={form.gen_type === "video"
              ? "Cinematic slow motion shot of morning coffee brewing, steam rising, golden hour light..."
              : "Minimalist flat lay of laptop and notebook on clean white desk, soft natural light..."
            }
            value={form.prompt}
            onChange={e => setForm(f => ({ ...f, prompt: e.target.value }))}
          />
          <p className="text-xs text-gray-700 mt-1">
            Совет: начни с типа кадра, опиши субъект, укажи освещение и настроение
          </p>
        </div>

        {/* Соотношение сторон */}
        <div>
          <label className="block text-xs text-gray-400 mb-1.5">Формат</label>
          <div className="space-y-1.5">
            {ASPECT_RATIOS.map(r => (
              <button key={r} onClick={() => setForm(f => ({ ...f, aspect_ratio: r }))}
                className={`w-full text-left px-3 py-2 rounded-lg border text-sm transition-colors ${
                  form.aspect_ratio === r
                    ? "border-brand-500/50 bg-brand-500/15 text-brand-300"
                    : "border-gray-700 text-gray-500 hover:text-gray-400"
                }`}>
                <span className="font-mono text-xs mr-2">{r}</span>
                <span className="text-xs">{RATIO_LABELS[r]}</span>
              </button>
            ))}
          </div>
        </div>

        {/* Длительность (только для видео) */}
        {form.gen_type === "video" && (
          <div>
            <label className="block text-xs text-gray-400 mb-1.5">Длительность</label>
            <div className="flex gap-2">
              {DURATIONS.map(d => (
                <button key={d} onClick={() => setForm(f => ({ ...f, duration_seconds: d }))}
                  className={`flex-1 py-1.5 text-sm rounded-lg border transition-colors ${
                    form.duration_seconds === d
                      ? "border-brand-500/50 bg-brand-500/15 text-brand-300"
                      : "border-gray-700 text-gray-500 hover:text-gray-400"
                  }`}>
                  {d}с
                </button>
              ))}
            </div>
            <p className="text-xs text-gray-700 mt-1">
              Business план: макс 2 видео одновременно. Следующие ждут в очереди.
            </p>
          </div>
        )}

        {submitResult && (
          <p className={`text-sm px-3 py-2 rounded-lg ${
            submitResult.startsWith("✓")
              ? "bg-green-900/30 text-green-400"
              : "bg-red-900/30 text-red-400"
          }`}>
            {submitResult}
          </p>
        )}

        <button
          className="btn-primary w-full"
          onClick={submit}
          disabled={!form.prompt.trim() || submitting || !queue?.sora_configured}
        >
          {submitting ? "⟳ Отправляю..." : `Генерировать ${form.gen_type === "video" ? "видео" : "изображение"}`}
        </button>
      </div>

      {/* История задач */}
      {jobs.length > 0 && (
        <div className="card space-y-3">
          <h2 className="text-sm font-semibold text-gray-200">История задач</h2>
          <div className="space-y-2">
            {jobs.map(job => (
              <div key={job.job_id} className="flex items-start gap-3 py-2 border-b border-gray-800 last:border-0 text-sm">
                <span className={`text-xs px-2 py-0.5 rounded shrink-0 ${STATUS_CLASS[job.status] ?? "badge-draft"}`}>
                  {STATUS_LABEL[job.status] ?? job.status}
                </span>
                <p className="text-gray-400 flex-1 truncate text-xs">{job.prompt}</p>
                <div className="flex items-center gap-2 shrink-0">
                  <span className="text-xs text-gray-700">
                    {new Date(job.submitted_at).toLocaleTimeString("ru", { hour: "2-digit", minute: "2-digit" })}
                  </span>
                  {job.status !== "done" && job.status !== "failed" && (
                    <button
                      onClick={() => refreshJob(job.job_id)}
                      className="text-xs text-brand-400 hover:text-brand-300"
                    >
                      ↻
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
