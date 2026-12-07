import { reactive } from 'vue'

/**
 * 受控访问会话：诊断审计按角色决定可见材料。
 * 角色与操作人以 ASCII 代号随请求头传输（HTTP 头只允许 latin-1），
 * 中文展示名在后端映射。
 */
export type RoleCode = 'engineer' | 'handover'

export const ROLE_OPTIONS: { code: RoleCode; label: string; user: string; userLabel: string }[] = [
  { code: 'engineer', label: '工程师（可申请例外、核销回执）', user: 'A', userLabel: '工程师甲' },
  { code: 'handover', label: '接手人（仅遮蔽症状、普通试算）', user: 'B', userLabel: '接手人乙' },
]

const stored = (() => {
  try {
    const raw = localStorage.getItem('audit-session')
    if (raw) return JSON.parse(raw) as { role: RoleCode; user: string }
  } catch {
    /* 忽略损坏的本地缓存 */
  }
  return { role: 'handover' as RoleCode, user: 'B' }
})()

export const session = reactive({ role: stored.role, user: stored.user })

export function persistSession() {
  localStorage.setItem('audit-session', JSON.stringify({ role: session.role, user: session.user }))
}

export function setRole(code: RoleCode) {
  const option = ROLE_OPTIONS.find((item) => item.code === code)
  if (!option) return
  session.role = option.code
  session.user = option.user
  persistSession()
}

export function roleHeaders(): Record<string, string> {
  return { 'X-Access-Role': session.role, 'X-Access-User': session.user }
}

export function roleLabel(): string {
  return ROLE_OPTIONS.find((item) => item.code === session.role)?.label ?? ''
}
