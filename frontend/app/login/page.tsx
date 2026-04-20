"use client"
import { useState } from "react"
import { useRouter } from "next/navigation"
import { useAuth } from "../providers"

export default function LoginPage() {
  const { login } = useAuth()
  const router = useRouter()
  const [pw, setPw] = useState("")
  const [error, setError] = useState("")
  const [loading, setLoading] = useState(false)

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault()
    setLoading(true)
    setError("")
    const ok = await login(pw)
    setLoading(false)
    if (ok) router.push("/dashboard")
    else setError("Неверный пароль")
  }

  return (
    <div className="min-h-screen bg-gray-950 flex items-center justify-center p-4">
      <div className="w-full max-w-sm">
        {/* Логотип */}
        <div className="text-center mb-8">
          <div className="inline-flex items-center justify-center w-12 h-12 bg-brand-500 rounded-xl mb-4">
            <span className="text-white text-xl">📣</span>
          </div>
          <h1 className="text-xl font-semibold text-gray-100">Отдел продвижения</h1>
          <p className="text-sm text-gray-500 mt-1">Закрытый доступ</p>
        </div>

        <form onSubmit={handleSubmit} className="card space-y-4">
          <div>
            <label className="block text-sm text-gray-400 mb-1.5">Пароль</label>
            <input
              type="password"
              className="input"
              placeholder="Введи пароль"
              value={pw}
              onChange={(e) => setPw(e.target.value)}
              autoFocus
            />
          </div>

          {error && (
            <p className="text-sm text-red-400 bg-red-900/20 border border-red-800/50 rounded-lg px-3 py-2">
              {error}
            </p>
          )}

          <button type="submit" className="btn-primary w-full" disabled={loading || !pw}>
            {loading ? "Проверяю..." : "Войти"}
          </button>
        </form>
      </div>
    </div>
  )
}
