import { request } from './client'
import { roleHeaders } from '@/data/session'
import type { ActionResult, EntryRow, PageResult } from '@/data/types'

export type ReceiptRow = EntryRow & {
  回执编号: string
  审计编号: string
  证据域: string
  设备编号: string
  申请人: string
  接收角色: string
  用途说明: string
  材料范围: string
  核销状态: string
  核销时间: string
  撤回时间: string
}

export type UsageRow = EntryRow & {
  留痕编号: string
  回执编号: string
  审计编号: string
  证据域: string
  使用人: string
  接收角色: string
  使用材料: string
  交付结果: string
  使用时间: string
}

export type ReviewTaskRow = EntryRow & {
  任务编号: string
  审计编号: string
  设备编号: string
  当前负责人: string
  前任工程师: string
  复验状态: string
  允许故障词: string
  关联回执: string
  结论: string
  回执状态?: { 回执编号: string; 状态: string; 核销状态: string; 证据域: string; 接收角色: string; 撤回时间: string }[]
  遮蔽范围?: string[]
  提示?: string
}

export type TrialResult = {
  试算模式: string
  允许故障词?: string[]
  试算输入?: string
  越界词?: string[]
  试算依据?: string
  证据使用?: string
  遮蔽范围提示?: string
  回执编号?: string
  证据域?: string
  交付材料?: string
  复验结论?: string
  隔离说明?: string
}

async function readAction(response: Response): Promise<ActionResult & { entry?: Record<string, unknown> | null }> {
  const payload = await response.json()
  if (!response.ok) return { ok: false, message: payload.message ?? '操作被拒绝' }
  return payload
}

/** 诊断审计列表/详情：后端按当前角色做遮蔽，原件不会出现在响应里。 */
export async function listAudits(filters: Record<string, string> = {}): Promise<PageResult> {
  const query = new URLSearchParams(filters)
  query.set('size', '200')
  const response = await request(`/api/audit?${query}`, { headers: roleHeaders() })
  if (!response.ok) throw new Error('诊断审计数据读取失败')
  return await response.json()
}

export async function listReceipts(auditNo?: string): Promise<ReceiptRow[]> {
  const query = auditNo ? `?audit_no=${encodeURIComponent(auditNo)}` : ''
  const response = await request(`/api/audit-access/receipts${query}`, { headers: roleHeaders() })
  if (!response.ok) throw new Error('调阅回执读取失败')
  return (await response.json()).items
}

export async function listUsage(): Promise<UsageRow[]> {
  const response = await request('/api/audit-access/usage', { headers: roleHeaders() })
  if (!response.ok) throw new Error('调阅留痕读取失败')
  return (await response.json()).items
}

export async function listTasks(): Promise<ReviewTaskRow[]> {
  const response = await request('/api/audit-access/tasks', { headers: roleHeaders() })
  if (!response.ok) throw new Error('复验任务读取失败')
  return (await response.json()).items
}

export async function getTask(taskId: number): Promise<ReviewTaskRow> {
  const response = await request(`/api/audit-access/tasks/${taskId}`, { headers: roleHeaders() })
  if (!response.ok) throw new Error('复验申请详情读取失败')
  return await response.json()
}

export async function applyException(auditId: number, purpose: string): Promise<ActionResult> {
  const response = await request(`/api/audit-access/audits/${auditId}/exception`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...roleHeaders() },
    body: JSON.stringify({ purpose }),
  })
  return readAction(response)
}

export async function approveReceipt(receiptId: number): Promise<ActionResult> {
  const response = await request(`/api/audit-access/receipts/${receiptId}/approve`, {
    method: 'POST',
    headers: roleHeaders(),
  })
  return readAction(response)
}

export async function withdrawReceipt(receiptId: number): Promise<ActionResult> {
  const response = await request(`/api/audit-access/receipts/${receiptId}/withdraw`, {
    method: 'POST',
    headers: roleHeaders(),
  })
  return readAction(response)
}

export async function redeemReceipt(receiptId: number): Promise<ActionResult> {
  const response = await request(`/api/audit-access/receipts/${receiptId}/redeem`, {
    method: 'POST',
    headers: roleHeaders(),
  })
  return readAction(response)
}

export async function handoffTask(taskId: number, toUser: string): Promise<ActionResult> {
  const response = await request(`/api/audit-access/tasks/${taskId}/handoff`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...roleHeaders() },
    body: JSON.stringify({ to_user: toUser }),
  })
  return readAction(response)
}

export async function retryReview(
  taskId: number,
  mode: '普通试算' | '完整复验',
  conclusion: string,
): Promise<ActionResult> {
  const response = await request(`/api/audit-access/tasks/${taskId}/retry`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...roleHeaders() },
    body: JSON.stringify({ mode, conclusion }),
  })
  return readAction(response)
}
