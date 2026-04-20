"use client"
import { QueryClient, QueryClientProvider } from "@tanstack/react-query"
import { createContext, useContext, useEffect, useRef, useState } from "react"

// ─── React Query ──────────────────────────────────────────
const qc = new QueryClient({ defaultOptions: { queries: { staleTime: 30_000, retry: 1 } } })

// ─── WebSocket контекст ───────────────────────────────────
type WSEvent = { type: string; data: unknown }
const WSContext = createContext<{ events: WSEvent[] }>({ events: [] })

function WSProvider({ children }: { children: React.ReactNode }) {
  const [events, setEvents] = useState<WSEvent[]>([])
  const wsRef = useRef<WebSocket | null>(null)

  useEffect(() => {
    const token = localStorage.getItem("access_token")
    if (!token) return

    const proto = window.location.protocol === "https:" ? "wss" : "ws"
    const ws = new WebSocket(`${proto}://${window.location.host}/api/notifications/ws`)
    wsRef.current = ws

    ws.onmessage = (e) => {
      try {
        const event = JSON.parse(e.data) as WSEvent
        setEvents((prev) => [event, ...prev].slice(0, 50))
      } catch {}
    }

    // Keepalive ping каждые 25 сек
    const ping = setInterval(() => ws.readyState === 1 && ws.send("ping"), 25_000)

    return () => {
      clearInterval(ping)
      ws.close()
    }
  }, [])

  return <WSContext.Provider value={{ events }}>{children}</WSContext.Provider>
}

export function useWSEvents() {
  return useContext(WSContext)
}

// ─── Auth store ───────────────────────────────────────────
export const AuthContext = createContext<{
  token: string | null
  login: (password: string) => Promise<boolean>
  logout: () => void
}>({ token: null, login: async () => false, logout: () => {} })

function AuthProvider({ children }: { children: React.ReactNode }) {
  const [token, setToken] = useState<string | null>(null)

  useEffect(() => {
    const t = localStorage.getItem("access_token")
    if (t) setToken(t)
  }, [])

  const login = async (password: string) => {
    try {
      const res = await fetch("/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ password }),
      })
      if (!res.ok) return false
      const data = await res.json()
      localStorage.setItem("access_token", data.access_token)
      localStorage.setItem("refresh_token", data.refresh_token)
      setToken(data.access_token)
      return true
    } catch {
      return false
    }
  }

  const logout = () => {
    localStorage.removeItem("access_token")
    localStorage.removeItem("refresh_token")
    setToken(null)
  }

  return (
    <AuthContext.Provider value={{ token, login, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  return useContext(AuthContext)
}

// ─── Главный Providers ────────────────────────────────────
export function Providers({ children }: { children: React.ReactNode }) {
  return (
    <QueryClientProvider client={qc}>
      <AuthProvider>
        <WSProvider>{children}</WSProvider>
      </AuthProvider>
    </QueryClientProvider>
  )
}
