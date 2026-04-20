"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type AgentConfig } from "../../../lib/api"
import { useProjectId } from "../layout"

const AGENT_INFO: Record<string, { name: string; role: string; emoji: string }> = {
  cmo:             { name: "CMO-агент",            role: "Директор отдела, оркестратор",            emoji: "👔" },
  market_analyst:  { name: "Аналитик рынка",       role: "ЦА, конкуренты, боли, платформы",        emoji: "🔍" },
  strategist:      { name: "Стратег",              role: "Стратегия, позиционирование, KPI",        emoji: "🎯" },
  content_planner: { name: "Контент-плановик",     role: "Контент-план 30 дней, буфер",            emoji: "📅" },
  copywriter:      { name: "Копирайтер",           role: "Тексты, посты, описания",                emoji: "✍️" },
  visual_producer: { name: "Визуальный продюсер",  role: "Изображения, видео, Sora",               emoji: "🎬" },
  seo:             { name: "SEO-специалист",        role: "Ключи, оптимизация, Дзен, YouTube",     emoji: "📈" },
  publisher:       { name: "Публикатор",           role: "API платформ, очередь, архив",           emoji: "📤" },
  community:       { name: "Комьюнити-менеджер",   role: "Комментарии, ответы, вовлечённость",     emoji: "💬" },
  kpi_analyst:     { name: "Аналитик KPI",         role: "Метрики, отчёты, корректировки",         emoji: "📊" },
  support:         { name: "Агент поддержки",      role: "Поддержка пользователей проекта",        emoji: "🎧" },
}

export default function AgentsPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [chatAgent, setChatAgent] = useState<string | null>(null)

  const { data: agents = [], isLoading } = useQuery({
    queryKey: ["agents", projectId],
    queryFn: () => api.agents.list(projectId),
  })

  const update = useMutation({
    mutationFn: ({ type, data }: { type: string; data: Partial<AgentConfig> }) =>
      api.agents.update(projectId, type, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["agents", projectId] }),
  })

  if (isLoading) return <p className="text-sm text-gray-600">Загрузка...</p>

  return (
    <div className="max-w-4xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Агенты</h1>
        <p className="text-sm text-gray-500">Управление командой. Нажми на агента — открыть чат или настройки.</p>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        {agents.map((a: AgentConfig) => {
          const info = AGENT_INFO[a.agent_type] ?? { name: a.agent_type, role: "", emoji: "🤖" }
          return (
            <div key={a.agent_type} className={`card space-y-3 ${!a.is_enabled ? "opacity-60" : ""}`}>
              <div className="flex items-start gap-3">
                <span className="text-2xl">{info.emoji}</span>
                <div className="flex-1 min-w-0">
                  <p className="text-sm font-medium text-gray-200">{info.name}</p>
                  <p className="text-xs text-gray-500 mt-0.5">{info.role}</p>
                </div>
                {/* Вкл/выкл */}
                <button
                  onClick={() => update.mutate({ type: a.agent_type, data: { is_enabled: !a.is_enabled } })}
                  className={`relative w-9 h-5 rounded-full transition-colors shrink-0 ${
                    a.is_enabled ? "bg-brand-500" : "bg-gray-700"
                  }`}
                >
                  <span className={`absolute top-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform ${
                    a.is_enabled ? "translate-x-4" : "translate-x-0.5"
                  }`} />
                </button>
              </div>

              {/* LLM переключение */}
              <div className="flex items-center gap-2">
                <span className="text-xs text-gray-500">LLM:</span>
                <div className="flex gap-1">
                  {["deepseek", "codex"].map(p => (
                    <button
                      key={p}
                      onClick={() => update.mutate({ type: a.agent_type, data: { llm_provider: p } })}
                      className={`text-xs px-2 py-0.5 rounded transition-colors ${
                        a.llm_provider === p
                          ? "bg-brand-500/30 text-brand-300 border border-brand-500/50"
                          : "bg-gray-800 text-gray-500 hover:text-gray-300 border border-gray-700"
                      }`}
                    >
                      {p === "deepseek" ? "DeepSeek" : "Codex"}
                    </button>
                  ))}
                </div>
                <div className="flex-1" />
                <button
                  onClick={() => setChatAgent(a.agent_type)}
                  className="text-xs text-brand-400 hover:text-brand-300 transition-colors"
                >
                  Чат →
                </button>
              </div>

              {/* Последняя активность */}
              {a.last_active_at && (
                <p className="text-xs text-gray-700">
                  Активен: {new Date(a.last_active_at).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
                </p>
              )}
            </div>
          )
        })}
      </div>

      {/* Чат с агентом */}
      {chatAgent && (
        <AgentChatModal
          projectId={projectId}
          agentType={chatAgent}
          agentName={AGENT_INFO[chatAgent]?.name ?? chatAgent}
          onClose={() => setChatAgent(null)}
        />
      )}
    </div>
  )
}

function AgentChatModal({ projectId, agentType, agentName, onClose }: {
  projectId: number; agentType: string; agentName: string; onClose: () => void
}) {
  const [messages, setMessages] = useState<{ role: "user" | "agent"; text: string }[]>([])
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)

  async function send() {
    if (!input.trim() || loading) return
    const text = input.trim()
    setInput("")
    setMessages(m => [...m, { role: "user", text }])
    setLoading(true)
    try {
      const res = await api.agents.chat(projectId, agentType, text)
      setMessages(m => [...m, { role: "agent", text: res.reply }])
    } catch (e: any) {
      setMessages(m => [...m, { role: "agent", text: `Ошибка: ${e.message}` }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="fixed inset-0 bg-black/70 flex items-end md:items-center justify-center z-50 p-4">
      <div className="bg-gray-900 border border-gray-800 rounded-xl w-full max-w-lg flex flex-col" style={{ maxHeight: "80vh" }}>
        {/* Хедер */}
        <div className="flex items-center gap-2 p-4 border-b border-gray-800">
          <span className="text-lg">{AGENT_INFO[agentType]?.emoji ?? "🤖"}</span>
          <span className="font-medium text-sm text-gray-200">{agentName}</span>
          <div className="flex-1" />
          <button onClick={onClose} className="text-gray-600 hover:text-gray-300 text-lg">×</button>
        </div>

        {/* Сообщения */}
        <div className="flex-1 overflow-y-auto p-4 space-y-3 min-h-0">
          {messages.length === 0 && (
            <p className="text-sm text-gray-600 text-center py-6">Напиши что-нибудь — агент ответит</p>
          )}
          {messages.map((m, i) => (
            <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
              <div className={`max-w-[85%] text-sm rounded-xl px-3 py-2 ${
                m.role === "user"
                  ? "bg-brand-500/30 text-gray-200 rounded-br-sm"
                  : "bg-gray-800 text-gray-300 rounded-bl-sm"
              }`}>
                {m.text}
              </div>
            </div>
          ))}
          {loading && (
            <div className="flex justify-start">
              <div className="bg-gray-800 text-gray-500 text-sm rounded-xl px-3 py-2 rounded-bl-sm">
                Думаю...
              </div>
            </div>
          )}
        </div>

        {/* Ввод */}
        <div className="p-3 border-t border-gray-800 flex gap-2">
          <input
            className="input flex-1 text-sm"
            placeholder="Сообщение..."
            value={input}
            onChange={e => setInput(e.target.value)}
            onKeyDown={e => e.key === "Enter" && !e.shiftKey && send()}
            autoFocus
          />
          <button className="btn-primary shrink-0" onClick={send} disabled={!input.trim() || loading}>
            →
          </button>
        </div>
      </div>
    </div>
  )
}
