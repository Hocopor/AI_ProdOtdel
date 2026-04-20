"use client"
import { useEffect, useState } from "react"
import { useRouter } from "next/navigation"
import { useQuery } from "@tanstack/react-query"
import { useAuth } from "../providers"
import { api } from "../../lib/api"
import Sidebar from "../../components/Sidebar"
import type { Project } from "../../lib/api"

export default function DashboardLayout({ children }: { children: React.ReactNode }) {
  const { token } = useAuth()
  const router = useRouter()
  const [projectId, setProjectId] = useState<number | null>(null)

  useEffect(() => {
    if (!token && !localStorage.getItem("access_token")) {
      router.replace("/login")
    }
  }, [token, router])

  const { data: projects = [] } = useQuery({
    queryKey: ["projects"],
    queryFn: api.projects.list,
  })

  // Выбираем первый проект по умолчанию
  useEffect(() => {
    if (projects.length && !projectId) {
      const saved = localStorage.getItem("active_project_id")
      const id = saved ? Number(saved) : projects[0].id
      setProjectId(id)
    }
  }, [projects, projectId])

  const activeProject = projects.find((p: Project) => p.id === projectId)

  const switchProject = (id: number) => {
    setProjectId(id)
    localStorage.setItem("active_project_id", String(id))
  }

  return (
    <div className="flex min-h-screen">
      <Sidebar projectId={projectId ?? undefined} />

      <div className="flex-1 flex flex-col min-w-0">
        {/* Топбар */}
        <header className="h-12 bg-gray-900 border-b border-gray-800 flex items-center px-4 gap-3 shrink-0">
          {/* Project switcher */}
          <select
            className="bg-gray-800 border border-gray-700 rounded-lg text-sm text-gray-300 px-2 py-1 focus:outline-none focus:border-brand-500 max-w-[200px]"
            value={projectId ?? ""}
            onChange={(e) => switchProject(Number(e.target.value))}
          >
            {projects.map((p: Project) => (
              <option key={p.id} value={p.id}>{p.name}</option>
            ))}
          </select>

          {activeProject && (
            <span className={`text-xs px-2 py-0.5 rounded-full ${
              activeProject.status === "active" ? "badge-approved" : "badge-draft"
            }`}>
              {activeProject.status === "active" ? "активен" : activeProject.status}
            </span>
          )}

          <div className="flex-1" />

          {/* Кнопка нового проекта */}
          <NewProjectButton onCreated={switchProject} />
        </header>

        {/* Контент */}
        <main className="flex-1 p-5 overflow-auto">
          {projectId
            ? <ProjectContext projectId={projectId}>{children}</ProjectContext>
            : <EmptyState />
          }
        </main>
      </div>
    </div>
  )
}

// ─── Контекст текущего проекта ────────────────────────────
import { createContext, useContext } from "react"
const Ctx = createContext<number>(0)
export const useProjectId = () => useContext(Ctx)

function ProjectContext({ projectId, children }: { projectId: number; children: React.ReactNode }) {
  return <Ctx.Provider value={projectId}>{children}</Ctx.Provider>
}

// ─── Создать проект ───────────────────────────────────────
function NewProjectButton({ onCreated }: { onCreated: (id: number) => void }) {
  const [open, setOpen] = useState(false)
  const [name, setName] = useState("")
  const [desc, setDesc] = useState("")
  const [loading, setLoading] = useState(false)

  async function create() {
    if (!name.trim()) return
    setLoading(true)
    try {
      const p = await api.projects.create({ name: name.trim(), description: desc || undefined })
      onCreated(p.id)
      setOpen(false)
      setName("")
      setDesc("")
      window.location.reload()
    } finally {
      setLoading(false)
    }
  }

  if (!open) {
    return (
      <button onClick={() => setOpen(true)} className="btn-primary text-xs py-1.5 px-3">
        + Новый проект
      </button>
    )
  }

  return (
    <div className="fixed inset-0 bg-black/60 flex items-center justify-center z-50 p-4">
      <div className="card w-full max-w-sm space-y-4">
        <h2 className="font-semibold text-gray-100">Новый проект</h2>
        <input className="input" placeholder="Название проекта" value={name} onChange={e => setName(e.target.value)} autoFocus />
        <textarea className="input resize-none h-20" placeholder="Описание (опционально)" value={desc} onChange={e => setDesc(e.target.value)} />
        <div className="flex gap-2">
          <button className="btn-ghost flex-1" onClick={() => setOpen(false)}>Отмена</button>
          <button className="btn-primary flex-1" onClick={create} disabled={!name || loading}>
            {loading ? "Создаю..." : "Создать"}
          </button>
        </div>
      </div>
    </div>
  )
}

function EmptyState() {
  return (
    <div className="flex flex-col items-center justify-center h-64 text-gray-500">
      <span className="text-4xl mb-3">📁</span>
      <p className="text-sm">Создай первый проект, чтобы начать</p>
    </div>
  )
}
