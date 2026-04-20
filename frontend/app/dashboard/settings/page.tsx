"use client"
import { useState } from "react"
import { api } from "../../../lib/api"

export default function SettingsPage() {
  return (
    <div className="max-w-2xl space-y-6">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Настройки</h1>
        <p className="text-sm text-gray-500">Интеграции и конфигурация</p>
      </div>
      <VKNotifySettings />
      <SoraSettings />
      <LLMSettings />
    </div>
  )
}

function VKNotifySettings() {
  const [token, setToken] = useState("")
  const [userId, setUserId] = useState("")
  const [status, setStatus] = useState<null | { ok: boolean; message: string }>(null)
  const [loading, setLoading] = useState(false)

  async function validate() {
    setLoading(true)
    setStatus(null)
    try {
      const res = await api.notifications.validateVK({ group_token: token, owner_user_id: userId })
      setStatus(res.ok ? { ok: true, message: `Группа «${res.group_name}» — всё работает` } : { ok: false, message: res.error ?? "Ошибка" })
    } catch (e: any) {
      setStatus({ ok: false, message: e.message })
    } finally {
      setLoading(false)
    }
  }

  async function sendTest() {
    setLoading(true)
    try {
      const res = await api.notifications.testVK()
      setStatus({ ok: res.sent, message: res.sent ? "Тестовое сообщение отправлено в ВК!" : "Не удалось отправить" })
    } catch (e: any) {
      setStatus({ ok: false, message: e.message })
    } finally {
      setLoading(false)
    }
  }

  return (
    <section className="card space-y-4">
      <h2 className="text-sm font-semibold text-gray-200">VK-уведомления</h2>
      <p className="text-xs text-gray-500">Группа пишет тебе в личку — только тебе, не подписчикам.</p>

      <div className="space-y-3">
        <div>
          <label className="block text-xs text-gray-400 mb-1">Токен группы (с правами messages)</label>
          <input className="input font-mono text-xs" placeholder="vk1.a...." value={token} onChange={e => setToken(e.target.value)} />
        </div>
        <div>
          <label className="block text-xs text-gray-400 mb-1">Твой VK ID (числовой)</label>
          <input className="input" placeholder="123456789" value={userId} onChange={e => setUserId(e.target.value)} />
        </div>
      </div>

      {status && (
        <p className={`text-xs px-3 py-2 rounded-lg ${status.ok ? "bg-green-900/30 text-green-400 border border-green-800/50" : "bg-red-900/30 text-red-400 border border-red-800/50"}`}>
          {status.message}
        </p>
      )}

      <div className="flex gap-2">
        <button className="btn-ghost text-xs flex-1" onClick={validate} disabled={!token || !userId || loading}>
          Проверить соединение
        </button>
        <button className="btn-primary text-xs flex-1" onClick={sendTest} disabled={loading}>
          Отправить тест
        </button>
      </div>
    </section>
  )
}

function SoraSettings() {
  return (
    <section className="card space-y-3">
      <h2 className="text-sm font-semibold text-gray-200">Sora (генерация видео)</h2>
      <p className="text-xs text-gray-500">
        Подключение через браузерную автоматизацию (Playwright). Токены задаются в файле <code className="bg-gray-800 px-1 rounded">.env</code> на сервере.
      </p>
      <div className="bg-gray-800 rounded-lg p-3 text-xs text-gray-400 space-y-1">
        <p><span className="text-gray-600">SORA_EMAIL</span> — email от ChatGPT аккаунта</p>
        <p><span className="text-gray-600">SORA_PASSWORD</span> — пароль</p>
        <p><span className="text-gray-600">SORA_MAX_CONCURRENT</span> — 2 (Business лимит)</p>
      </div>
      <p className="text-xs text-gray-600">
        Визуальный продюсер автоматически следит за слотами и ставит задачи в очередь при занятости.
      </p>
    </section>
  )
}

function LLMSettings() {
  return (
    <section className="card space-y-3">
      <h2 className="text-sm font-semibold text-gray-200">LLM провайдеры</h2>
      <p className="text-xs text-gray-500">
        Ключи задаются в <code className="bg-gray-800 px-1 rounded">.env</code>. Переключение между DeepSeek и Codex — на странице Агентов (per-агент или глобально).
      </p>
      <div className="grid grid-cols-2 gap-3">
        <div className="bg-gray-800 rounded-lg p-3">
          <p className="text-xs font-medium text-gray-300">DeepSeek API</p>
          <p className="text-xs text-gray-500 mt-1">platform.deepseek.com → API Keys</p>
          <code className="text-xs text-gray-600">DEEPSEEK_API_KEY</code>
        </div>
        <div className="bg-gray-800 rounded-lg p-3">
          <p className="text-xs font-medium text-gray-300">Codex OAuth</p>
          <p className="text-xs text-gray-500 mt-1">ChatGPT OAuth flow (как CodexMonitor)</p>
          <code className="text-xs text-gray-600">CODEX_CLIENT_ID / SECRET</code>
        </div>
      </div>
      <div className="bg-gray-800/50 rounded-lg p-3 text-xs text-gray-500">
        При недоступности основного провайдера — автоматический fallback на второй.
      </div>
    </section>
  )
}
