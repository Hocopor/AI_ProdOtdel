"use client"
import Link from "next/link"
import { usePathname } from "next/navigation"
import { useAuth } from "../app/providers"
import { useQuery } from "@tanstack/react-query"
import { api } from "../lib/api"
import { clsx } from "clsx"

const NAV = [
  { href: "/dashboard",                   icon: "⬡",  label: "Главная" },
  { href: "/dashboard/approvals",         icon: "🔔", label: "Утверждения", badge: true },
  { href: "/dashboard/projects",          icon: "📁", label: "Проекты" },
  { href: "/dashboard/agents",            icon: "🤖", label: "Агенты" },
  { href: "/dashboard/strategies",        icon: "🎯", label: "Стратегии" },
  { href: "/dashboard/content-plans",     icon: "📅", label: "Контент-планы" },
  { href: "/dashboard/content",           icon: "📝", label: "Контент" },
  { href: "/dashboard/sora",              icon: "🎬", label: "Sora (Визуал)" },
  { href: "/dashboard/publish",           icon: "📤", label: "Публикации" },
  { href: "/dashboard/community",         icon: "💬", label: "Комьюнити" },
  { href: "/dashboard/support",           icon: "🎧", label: "Поддержка" },
  { href: "/dashboard/analytics",         icon: "📊", label: "Аналитика" },
  { href: "/dashboard/platforms",         icon: "🔌", label: "Платформы" },
  { href: "/dashboard/settings",          icon: "⚙️", label: "Настройки" },
]

export default function Sidebar({ projectId }: { projectId?: number }) {
  const pathname = usePathname()
  const { logout } = useAuth()

  const { data: pending } = useQuery({
    queryKey: ["approvals-count", projectId],
    queryFn: () => projectId ? api.approvals.list(projectId, "pending") : Promise.resolve([]),
    enabled: !!projectId,
    refetchInterval: 30_000,
  })

  return (
    <aside className="w-[220px] min-h-screen bg-gray-900 border-r border-gray-800 flex flex-col">
      {/* Заголовок */}
      <div className="px-4 py-4 border-b border-gray-800">
        <div className="flex items-center gap-2">
          <span className="text-xl">📣</span>
          <span className="font-semibold text-sm text-gray-100">Отдел продвижения</span>
        </div>
      </div>

      {/* Навигация */}
      <nav className="flex-1 py-3 px-2 space-y-0.5 overflow-y-auto">
        {NAV.map(({ href, icon, label, badge }) => {
          const active = pathname === href || (href !== "/dashboard" && pathname.startsWith(href))
          const count = badge ? (pending?.length ?? 0) : 0
          return (
            <Link
              key={href}
              href={href}
              className={clsx(
                "flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm transition-colors",
                active
                  ? "bg-brand-500/20 text-brand-400 font-medium"
                  : "text-gray-400 hover:text-gray-100 hover:bg-gray-800"
              )}
            >
              <span className="text-base w-4 shrink-0">{icon}</span>
              <span className="flex-1">{label}</span>
              {count > 0 && (
                <span className="text-xs bg-amber-500 text-white rounded-full px-1.5 py-0.5 min-w-[18px] text-center">
                  {count}
                </span>
              )}
            </Link>
          )
        })}
      </nav>

      {/* Выход */}
      <div className="p-3 border-t border-gray-800">
        <button onClick={logout} className="btn-ghost w-full text-left text-xs text-gray-600 hover:text-gray-400">
          Выйти
        </button>
      </div>
    </aside>
  )
}
