"use client"
import { useState } from "react"
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query"
import { api, type Platform } from "../../../lib/api"
import { useProjectId } from "../layout"

const PLATFORMS = ["vk", "telegram", "youtube", "rutube", "instagram", "dzen"]
const ALL_CONTENT_TYPES: Record<string, string[]> = {
  vk:        ["post", "video", "carousel", "story"],
  telegram:  ["post", "video"],
  youtube:   ["video", "short"],
  rutube:    ["video"],
  instagram: ["post", "reel", "story", "carousel"],
  dzen:      ["article"],
}
const PLATFORM_NAMES: Record<string, string> = {
  vk: "ВКонтакте", telegram: "Telegram", youtube: "YouTube",
  rutube: "RuTube", instagram: "Instagram", dzen: "Яндекс.Дзен",
}
const TYPE_NAMES: Record<string, string> = {
  post: "Посты", video: "Видео", carousel: "Карусели", story: "Истории",
  short: "Shorts", reel: "Reels", article: "Статьи",
}

export default function PlatformsPage() {
  const projectId = useProjectId()
  const qc = useQueryClient()
  const [configuring, setConfiguring] = useState<string | null>(null)

  const { data: platforms = [] } = useQuery({
    queryKey: ["platforms", projectId],
    queryFn: () => api.platforms.list(projectId),
  })

  const configure = useMutation({
    mutationFn: (data: Parameters<typeof api.platforms.configure>[1]) =>
      api.platforms.configure(projectId, data),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["platforms"] }),
  })

  const platformMap = Object.fromEntries(platforms.map((p: Platform) => [p.platform, p]))

  return (
    <div className="max-w-3xl space-y-5">
      <div>
        <h1 className="text-lg font-semibold text-gray-100">Платформы</h1>
        <p className="text-sm text-gray-500">Подключи платформы и выбери типы контента для каждой</p>
      </div>

      <div className="space-y-3">
        {PLATFORMS.map(platform => {
          const p = platformMap[platform]
          const isEnabled = p?.is_enabled ?? false
          const contentTypes = p?.content_types ?? []

          return (
            <div key={platform} className="card space-y-3">
              <div className="flex items-center gap-3">
                <div className="w-9 h-9 bg-gray-800 rounded-lg flex items-center justify-center text-sm font-bold text-gray-400">
                  {platform[0].toUpperCase()}
                </div>
                <div className="flex-1">
                  <p className="text-sm font-medium text-gray-200">{PLATFORM_NAMES[platform]}</p>
                  {p?.credentials_verified_at && (
                    <p className="text-xs text-green-500">✓ Ключи верифицированы</p>
                  )}
                  {!p?.credentials_set && (
                    <p className="text-xs text-gray-600">Ключи не настроены</p>
                  )}
                </div>
                {/* Тогл вкл/выкл */}
                <button
                  onClick={() => configure.mutate({ platform, is_enabled: !isEnabled, content_types: contentTypes })}
                  className={`relative w-9 h-5 rounded-full transition-colors ${isEnabled ? "bg-brand-500" : "bg-gray-700"}`}
                >
                  <span className={`absolute top-0.5 w-4 h-4 bg-white rounded-full shadow transition-transform ${isEnabled ? "translate-x-4" : "translate-x-0.5"}`} />
                </button>
              </div>

              {/* Типы контента */}
              {isEnabled && (
                <div>
                  <p className="text-xs text-gray-500 mb-2">Типы контента:</p>
                  <div className="flex flex-wrap gap-1.5">
                    {(ALL_CONTENT_TYPES[platform] ?? []).map(ct => {
                      const active = contentTypes.includes(ct)
                      return (
                        <button
                          key={ct}
                          onClick={() => {
                            const updated = active ? contentTypes.filter(t => t !== ct) : [...contentTypes, ct]
                            configure.mutate({ platform, is_enabled: isEnabled, content_types: updated })
                          }}
                          className={`text-xs px-2.5 py-1 rounded-lg border transition-colors ${
                            active
                              ? "border-brand-500/50 bg-brand-500/15 text-brand-300"
                              : "border-gray-700 text-gray-600 hover:text-gray-400"
                          }`}
                        >
                          {TYPE_NAMES[ct] ?? ct}
                        </button>
                      )
                    })}
                  </div>
                </div>
              )}

              {/* Настроить ключи */}
              {isEnabled && (
                <button
                  onClick={() => setConfiguring(configuring === platform ? null : platform)}
                  className="text-xs text-brand-400 hover:text-brand-300"
                >
                  {configuring === platform ? "Скрыть" : "Настроить ключи →"}
                </button>
              )}

              {configuring === platform && <CredentialsForm platform={platform} projectId={projectId} onDone={() => { setConfiguring(null); qc.invalidateQueries({ queryKey: ["platforms"] }) }} />}
            </div>
          )
        })}
      </div>
    </div>
  )
}

function CredentialsForm({ platform, projectId, onDone }: { platform: string; projectId: number; onDone: () => void }) {
  const [fields, setFields] = useState<Record<string, string>>({})
  const [result, setResult] = useState<null | { ok: boolean; msg: string }>(null)
  const [loading, setLoading] = useState(false)

  const fieldDefs: Record<string, Array<{ key: string; label: string; placeholder: string }>> = {
    vk: [
      { key: "group_token", label: "Токен группы", placeholder: "vk1.a...." },
      { key: "user_token",  label: "Токен пользователя (опционально)", placeholder: "vk1.a...." },
    ],
    telegram: [
      { key: "bot_token",   label: "Bot Token",     placeholder: "123456:ABC..." },
      { key: "channel_id",  label: "Channel ID",    placeholder: "@mychannel или -1001..." },
    ],
    youtube: [
      { key: "client_id",     label: "OAuth Client ID",     placeholder: "" },
      { key: "client_secret", label: "OAuth Client Secret", placeholder: "" },
      { key: "refresh_token", label: "Refresh Token",       placeholder: "" },
    ],
    instagram: [
      { key: "access_token", label: "Long-lived Access Token", placeholder: "" },
      { key: "account_id",   label: "Instagram Account ID",   placeholder: "17841..." },
    ],
    rutube: [
      { key: "access_token", label: "Access Token", placeholder: "" },
    ],
    dzen: [
      { key: "channel_id",   label: "ID канала Дзен", placeholder: "" },
      { key: "oauth_token",  label: "OAuth токен",    placeholder: "" },
    ],
  }

  const defs = fieldDefs[platform] ?? []

  async function save() {
    setLoading(true)
    setResult(null)
    try {
      await api.platforms.configure(projectId, {
        platform, is_enabled: true, content_types: [],
        credentials: fields,
      })
      setResult({ ok: true, msg: "Ключи сохранены и верифицированы" })
      setTimeout(onDone, 1000)
    } catch (e: any) {
      setResult({ ok: false, msg: e.message })
    } finally {
      setLoading(false)
    }
  }

  return (
    <div className="bg-gray-800 rounded-lg p-3 space-y-3 border border-gray-700">
      {defs.map(({ key, label, placeholder }) => (
        <div key={key}>
          <label className="block text-xs text-gray-400 mb-1">{label}</label>
          <input className="input text-xs font-mono" placeholder={placeholder} value={fields[key] ?? ""} onChange={e => setFields(f => ({ ...f, [key]: e.target.value }))} />
        </div>
      ))}
      {result && (
        <p className={`text-xs px-2 py-1.5 rounded ${result.ok ? "text-green-400 bg-green-900/20" : "text-red-400 bg-red-900/20"}`}>
          {result.msg}
        </p>
      )}
      <button className="btn-primary text-xs w-full" onClick={save} disabled={loading}>
        {loading ? "Проверяю и сохраняю..." : "Сохранить"}
      </button>
    </div>
  )
}
