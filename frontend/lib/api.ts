const BASE = "/api"

async function refreshToken() {
  const refresh = localStorage.getItem("refresh_token")
  if (!refresh) return null
  try {
    const res = await fetch(`${BASE}/auth/refresh`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ refresh_token: refresh }),
    })
    if (!res.ok) return null
    const data = await res.json()
    localStorage.setItem("access_token", data.access_token)
    localStorage.setItem("refresh_token", data.refresh_token)
    return data.access_token
  } catch {
    return null
  }
}

async function apiFetch<T>(path: string, options: RequestInit = {}): Promise<T> {
  let token = localStorage.getItem("access_token")

  const doFetch = async (t: string | null) => {
    return fetch(`${BASE}${path}`, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...(t ? { Authorization: `Bearer ${t}` } : {}),
        ...(options.headers || {}),
      },
    })
  }

  let res = await doFetch(token)

  // Токен устарел — обновляем и повторяем
  if (res.status === 401) {
    token = await refreshToken()
    if (!token) {
      window.location.href = "/login"
      throw new Error("Unauthorized")
    }
    res = await doFetch(token)
  }

  if (!res.ok) {
    const err = await res.json().catch(() => ({}))
    throw new Error((err as any).detail || `HTTP ${res.status}`)
  }

  return res.json() as Promise<T>
}

// ─── Проекты ──────────────────────────────────────────────
export const api = {
  projects: {
    list: () => apiFetch<Project[]>("/projects/"),
    get: (id: number) => apiFetch<Project>(`/projects/${id}`),
    create: (data: { name: string; description?: string }) =>
      apiFetch<Project>("/projects/", { method: "POST", body: JSON.stringify(data) }),
    update: (id: number, data: Partial<Project>) =>
      apiFetch<Project>(`/projects/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
    delete: (id: number) =>
      apiFetch(`/projects/${id}`, { method: "DELETE" }),
    startPromotion: (id: number, description: string) =>
      apiFetch(`/projects/${id}/start-promotion`, {
        method: "POST",
        body: JSON.stringify({ description }),
      }),
  },

  agents: {
    list: (projectId: number) => apiFetch<AgentConfig[]>(`/agents/${projectId}`),
    update: (projectId: number, agentType: string, data: Partial<AgentConfig>) =>
      apiFetch(`/agents/${projectId}/${agentType}`, { method: "PATCH", body: JSON.stringify(data) }),
    chat: (projectId: number, agentType: string, message: string) =>
      apiFetch<{ reply: string }>(`/agents/${projectId}/${agentType}/chat`, {
        method: "POST",
        body: JSON.stringify({ message }),
      }),
    logs: (projectId: number, agentType: string, limit = 50) =>
      apiFetch<AgentLog[]>(`/agents/${projectId}/${agentType}/logs?limit=${limit}`),
  },

  approvals: {
    list: (projectId: number, status = "pending") =>
      apiFetch<Approval[]>(`/approvals/${projectId}?status=${status}`),
    decide: (projectId: number, approvalId: number, decision: string, feedback?: string) =>
      apiFetch(`/approvals/${projectId}/${approvalId}/decide`, {
        method: "POST",
        body: JSON.stringify({ decision, feedback }),
      }),
  },

  content: {
    list: (projectId: number, status?: string, type?: string) => {
      const q = new URLSearchParams()
      if (status) q.set("status", status)
      if (type) q.set("content_type", type)
      return apiFetch<ContentItem[]>(`/content/${projectId}?${q}`)
    },
    get: (projectId: number, id: number) =>
      apiFetch<ContentItem>(`/content/${projectId}/${id}`),
    update: (projectId: number, id: number, data: Partial<ContentItem>) =>
      apiFetch(`/content/${projectId}/${id}`, { method: "PATCH", body: JSON.stringify(data) }),
  },

  publications: {
    list: (projectId: number, status?: string) =>
      apiFetch<Publication[]>(`/publications/${projectId}${status ? `?status=${status}` : ""}`),
    schedule: (projectId: number, data: ScheduleRequest) =>
      apiFetch(`/publications/${projectId}/schedule`, { method: "POST", body: JSON.stringify(data) }),
    cancel: (projectId: number, pubId: number) =>
      apiFetch(`/publications/${projectId}/${pubId}`, { method: "DELETE" }),
    queueStatus: (projectId: number) =>
      apiFetch<QueueStatus>(`/publications/${projectId}/queue/status`),
  },

  analytics: {
    dashboard: (projectId: number, days = 30) =>
      apiFetch<AnalyticsDashboard>(`/analytics/${projectId}/dashboard?days=${days}`),
    reports: (projectId: number) =>
      apiFetch<AnalyticsReport[]>(`/analytics/${projectId}/reports`),
  },

  platforms: {
    list: (projectId: number) => apiFetch<Platform[]>(`/platforms/${projectId}`),
    configure: (projectId: number, data: PlatformConfig) =>
      apiFetch(`/platforms/${projectId}/configure`, { method: "POST", body: JSON.stringify(data) }),
  },

  notifications: {
    testVK: () => apiFetch("/notifications/test", { method: "POST" }),
    validateVK: (data: { group_token: string; owner_user_id: string }) =>
      apiFetch("/notifications/vk/validate", { method: "POST", body: JSON.stringify(data) }),
  },
}

// ─── Типы ─────────────────────────────────────────────────
export interface Project {
  id: number; name: string; description: string | null
  status: string; settings: Record<string, unknown>; created_at: string
}
export interface AgentConfig {
  id: number; project_id: number; agent_type: string
  is_enabled: boolean; llm_provider: string; last_active_at: string | null
}
export interface AgentLog {
  id: number; level: string; action: string; details: unknown; created_at: string
}
export interface Approval {
  id: number; project_id: number; approval_type: string
  entity_id: number | null; entity_type: string | null; title: string | null
  message: string | null; data: unknown; status: string
  feedback_text: string | null; created_at: string
}
export interface ContentItem {
  id: number; project_id: number; content_type: string
  title: string | null; body_text: string | null
  media_urls: string[]; metadata: Record<string, unknown>
  status: string; created_by_agent: string | null; created_at: string
}
export interface Publication {
  id: number; content_id: number | null; platform: string
  status: string; scheduled_for: string; published_at: string | null
  platform_url: string | null; error_message: string | null
}
export interface QueueStatus { scheduled_count: number; days_ahead: number; buffer_ok: boolean }
export interface ScheduleRequest {
  content_id?: number; body_text?: string
  platforms: string[]; scheduled_for?: string
}
export interface AnalyticsDashboard {
  period_days: number
  totals: { views: number; likes: number; comments: number; shares: number; reach: number; avg_er: number }
  by_platform: Array<{ platform: string; views: number; likes: number; posts: number; er: number }>
  daily: Array<{ day: string; views: number; likes: number }>
}
export interface AnalyticsReport {
  id: number; period_type: string; period_start: string; period_end: string; status: string; created_at: string
}
export interface Platform {
  id: number; project_id: number; platform: string; is_enabled: boolean
  content_types: string[]; credentials_set: boolean; credentials_verified_at: string | null
}
export interface PlatformConfig {
  platform: string; is_enabled: boolean; content_types: string[]; credentials?: Record<string, string>
}
