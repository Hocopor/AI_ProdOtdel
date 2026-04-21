"use client"
import { useState } from "react"
import { useQuery, useQueryClient } from "@tanstack/react-query"
import { useProjectId } from "../layout"

interface SupportConfig {
  configured: boolean
  knowledge_base: string
  greeting: string
  platforms: Record<string, boolean>
  llm_provider: string
  is_enabled: boolean
}

interface TestMessage { role: "user" | "bot"; text: string; needs_owner?: boolean }

async function apiFetch(path: string, opts: RequestInit = {}) {
  const token = localStorage.getItem("access_token") || ""
  const res = await fetch(`/api${path}`, {
    ...opts,
    headers: { "Content-Type": "application/json", Authorization: `Bearer ${token}`, ...(opts.headers || {}) },
  })
  if (!res.ok) throw new Error(`HTTP ${res.status}`)
  return res.json()
}

export default function SupportPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [tab, setTab] = useState<"config" | "test" | "dialogs">("config")

  const { data: config, isLoading } = useQuery<SupportConfig>({
    queryKey: ["support-config", projectId],
    queryFn: () => apiFetch(`/support/${projectId}/config`),
  })

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Агент поддержки</h1>
        <p className="text-sm text-gray-500">
          AI-бот отвечает на вопросы пользователей 24/7. Всегда представляется как ИИ.
        </p>
      </div>

      {/* Статус */}
      {!isLoading && (
        <div className={`card flex items-center gap-3 ${config?.configured ? "border-green-800/40" : "border-amber-800/40"}`}>
          <span className="text-2xl">{config?.configured ? "✅" : "⚠️"}</span>
          <div>
            <p className="text-sm font-medium text-gray-200">
              {config?.configured ? "Агент настроен и активен" : "Требует настройки"}
            </p>
            <p className="text-xs text-gray-500">
              {config?.configured
                ? `Работает в: ${Object.keys(config.platforms || {}).join(", ") || "дашборд"}`
                : "Добавь базу знаний и подключи хотя бы одну платформу"
              }
            </p>
          </div>
        </div>
      )}

      {/* Вкладки */}
      <div className="flex gap-1 bg-gray-800 rounded-lg p-1 w-fit">
        {(["config", "test", "dialogs"] as const).map(t => (
          <button key={t} onClick={() => setTab(t)}
            className={`text-sm px-4 py-1.5 rounded-md transition-colors ${tab === t ? "bg-gray-700 text-gray-100" : "text-gray-500 hover:text-gray-300"}`}>
            {t === "config" ? "Настройки" : t === "test" ? "Тест" : "Диалоги"}
          </button>
        ))}
      </div>

      {tab === "config" && <ConfigTab projectId={projectId} config={config} onSaved={() => qc.invalidateQueries({ queryKey: ["support-config", projectId] })} />}
      {tab === "test" && <TestTab projectId={projectId} />}
      {tab === "dialogs" && <DialogsTab projectId={projectId} />}
    </div>
  )
}

function ConfigTab({ projectId, config, onSaved }: { projectId: number; config?: SupportConfig; onSaved: () => void }) {
  const [kb, setKb] = useState(config?.knowledge_base || "")
  const [greeting, setGreeting] = useState(config?.greeting || "")
  const [tgToken, setTgToken] = useState("")
  const [vkToken, setVkToken] = useState("")
  const [vkGroupId, setVkGroupId] = useState("")
  const [saving, setSaving] = useState(false)
  const [result, setResult] = useState<{ ok: boolean; msg: string } | null>(null)

  async function save() {
    setSaving(true)
    setResult(null)
    try {
      await apiFetch(`/support/${projectId}/configure`, {
        method: "POST",
        body: JSON.stringify({
          knowledge_base: kb,
          greeting,
          telegram_token: tgToken || undefined,
          vk_group_token: vkToken || undefined,
          vk_group_id: vkGroupId || undefined,
        }),
      })
      setResult({ ok: true, msg: "Сохранено и верифицировано" })
      onSaved()
    } catch (e: any) {
      setResult({ ok: false, msg: e.message })
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="space-y-5">
      {/* База знаний */}
      <section className="card space-y-3">
        <h2 className="text-sm font-semibold text-gray-200">База знаний проекта</h2>
        <p className="text-xs text-gray-500">
          Опиши проект подробно — что это, для кого, какие проблемы решает, FAQ.
          Агент будет отвечать строго на основе этого текста.
        </p>
        <textarea
          className="input resize-none h-40 text-sm"
          placeholder={"Название: ...\nОписание: ...\nЧто умеет: ...\nЧасто задаваемые вопросы:\nВопрос: ...\nОтвет: ..."}
          value={kb}
          onChange={e => setKb(e.target.value)}
        />
        <div>
          <label className="block text-xs text-gray-400 mb-1">Приветственное сообщение (опционально)</label>
          <input
            className="input text-sm"
            placeholder="Привет! Я ИИ-ассистент ProjectName. Чем могу помочь?"
            value={greeting}
            onChange={e => setGreeting(e.target.value)}
          />
        </div>
      </section>

      {/* Платформы */}
      <section className="card space-y-4">
        <h2 className="text-sm font-semibold text-gray-200">Платформы</h2>

        <div className="space-y-3">
          <div>
            <label className="block text-xs text-gray-400 mb-1">Telegram Bot Token</label>
            <input className="input font-mono text-xs" placeholder="123456:ABC-DEF..." value={tgToken} onChange={e => setTgToken(e.target.value)} />
            <p className="text-xs text-gray-600 mt-1">Создать через @BotFather → /newbot</p>
          </div>
          <div>
            <label className="block text-xs text-gray-400 mb-1">VK Group Token</label>
            <input className="input font-mono text-xs" placeholder="vk1.a...." value={vkToken} onChange={e => setVkToken(e.target.value)} />
          </div>
          {vkToken && (
            <div>
              <label className="block text-xs text-gray-400 mb-1">VK Group ID</label>
              <input className="input" placeholder="123456789" value={vkGroupId} onChange={e => setVkGroupId(e.target.value)} />
            </div>
          )}
        </div>
      </section>

      {result && (
        <p className={`text-sm px-3 py-2 rounded-lg ${result.ok ? "bg-green-900/30 text-green-400" : "bg-red-900/30 text-red-400"}`}>
          {result.ok ? "✓" : "✗"} {result.msg}
        </p>
      )}

      <button className="btn-primary w-full" onClick={save} disabled={!kb.trim() || saving}>
        {saving ? "Сохраняю и проверяю ключи..." : "Сохранить настройки"}
      </button>
    </div>
  )
}

function TestTab({ projectId }: { projectId: number }) {
  const [messages, setMessages] = useState<TestMessage[]>([])
  const [input, setInput] = useState("")
  const [loading, setLoading] = useState(false)

  async function send() {
    if (!input.trim() || loading) return
    const text = input.trim()
    setInput("")
    setMessages(m => [...m, { role: "user", text }])
    setLoading(true)
    try {
      const res = await apiFetch(`/support/${projectId}/test`, {
        method: "POST",
        body: JSON.stringify({ message: text, platform: "dashboard" }),
      })
      setMessages(m => [...m, { role: "bot", text: res.reply, needs_owner: res.needs_owner }])
    } catch (e: any) {
      setMessages(m => [...m, { role: "bot", text: `Ошибка: ${e.message}` }])
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="card flex flex-col" style={{ height: "500px" }}>
      <div className="text-xs text-gray-600 pb-3 border-b border-gray-800 mb-3">
        Диалог с агентом поддержки — как видит его пользователь
      </div>

      <div className="flex-1 overflow-y-auto space-y-3 min-h-0">
        {messages.length === 0 && (
          <p className="text-sm text-gray-600 text-center py-8">Напиши что-нибудь — агент ответит от лица проекта</p>
        )}
        {messages.map((m, i) => (
          <div key={i} className={`flex ${m.role === "user" ? "justify-end" : "justify-start"}`}>
            <div className={`max-w-[85%] text-sm rounded-xl px-3 py-2 ${
              m.role === "user"
                ? "bg-brand-500/30 text-gray-200 rounded-br-sm"
                : "bg-gray-800 text-gray-300 rounded-bl-sm"
            }`}>
              {m.text}
              {m.needs_owner && (
                <p className="text-xs text-amber-400 mt-1 border-t border-gray-700 pt-1">
                  ⚠ Агент считает что нужен специалист
                </p>
              )}
            </div>
          </div>
        ))}
        {loading && (
          <div className="flex justify-start">
            <div className="bg-gray-800 text-gray-500 text-sm rounded-xl rounded-bl-sm px-3 py-2 animate-pulse">
              Думаю...
            </div>
          </div>
        )}
      </div>

      <div className="flex gap-2 mt-3 pt-3 border-t border-gray-800">
        <input
          className="input flex-1 text-sm"
          placeholder="Сообщение пользователя..."
          value={input}
          onChange={e => setInput(e.target.value)}
          onKeyDown={e => e.key === "Enter" && send()}
          autoFocus
        />
        <button className="btn-primary shrink-0" onClick={send} disabled={!input.trim() || loading}>→</button>
      </div>
    </div>
  )
}

function DialogsTab({ projectId }: { projectId: number }) {
  const { data: dialogs = [], isLoading } = useQuery({
    queryKey: ["support-dialogs", projectId],
    queryFn: () => apiFetch(`/support/${projectId}/dialogs`),
    refetchInterval: 60_000,
  })

  if (isLoading) return <p className="text-sm text-gray-600">Загрузка...</p>
  if (dialogs.length === 0) return (
    <div className="card text-center py-10">
      <p className="text-gray-600 text-sm">Обращений пока нет</p>
    </div>
  )

  return (
    <div className="space-y-2">
      {dialogs.map((d: any) => (
        <div key={d.id} className={`card text-sm space-y-2 ${d.status === "escalated" ? "border-amber-800/50" : ""}`}>
          <div className="flex items-center gap-2">
            <span className="text-xs bg-gray-800 px-2 py-0.5 rounded text-gray-400">{d.platform}</span>
            {d.author_name && <span className="text-xs text-gray-600">{d.author_name}</span>}
            {d.status === "escalated" && <span className="text-xs text-amber-400">⚠ Эскалировано</span>}
            <span className="text-xs text-gray-700 ml-auto">
              {new Date(d.created_at).toLocaleString("ru", { day: "2-digit", month: "2-digit", hour: "2-digit", minute: "2-digit" })}
            </span>
          </div>
          <p className="text-gray-300">👤 {d.content}</p>
          {d.our_reply && (
            <p className="text-gray-400 border-l-2 border-brand-500/50 pl-2">🤖 {d.our_reply}</p>
          )}
        </div>
      ))}
    </div>
  )
}
