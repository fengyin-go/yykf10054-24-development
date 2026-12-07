<template>
  <section class="page audit-page" data-testid="audit-workbench">
    <header class="page-head">
      <div>
        <h2>诊断审计 · 受控证据复核</h2>
        <p class="page-desc">
          诊断摘要与遮蔽症状可直接核对分类；原始现场说明是受控证据，须申请例外调阅并在模型复验时核销回执，
          回执仅对指定证据域生效。
        </p>
      </div>
      <div class="role-switch" role="group" aria-label="切换当前角色">
        <button
          v-for="option in ROLE_OPTIONS"
          :key="option.code"
          type="button"
          class="btn"
          :class="{ primary: session.role === option.code }"
          :data-testid="`role-${option.code}`"
          @click="switchRole(option.code)"
        >
          {{ option.userLabel }} · {{ option.code === 'engineer' ? '工程师' : '接手人' }}
        </button>
      </div>
    </header>

    <p class="role-banner" data-testid="role-banner">
      当前视角：<strong>{{ currentRoleLabel }}</strong>
      <span v-if="session.role === 'handover'">——仅可查看遮蔽症状，原现场说明受控不可见，也不能申请或核销例外回执。</span>
      <span v-else>——可申请例外调阅、核销可核销回执，并凭核销结果完成完整复验。</span>
    </p>

    <!-- 列表视图 -->
    <div v-if="!selectedAudit" class="audit-list-view">
      <div class="stat-row">
        <article class="stat-card"><span class="stat-label">审计事项</span><strong class="stat-value">{{ audits.length }}</strong></article>
        <article class="stat-card"><span class="stat-label">调阅回执</span><strong class="stat-value">{{ receipts.length }}</strong></article>
        <article class="stat-card"><span class="stat-label">调阅留痕</span><strong class="stat-value">{{ usage.length }}</strong></article>
      </div>

      <h3 class="section-title">审计事项（现场说明列对所有列表视图保持遮蔽）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>审计编号</th><th>诊断时间</th><th>模型版本</th><th>设备编号</th>
              <th>诊断摘要</th><th>遮蔽症状</th><th>负责人</th><th>状态</th><th>访问控制</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="row in audits" :key="String(row.id)" :data-testid="`audit-row-${row.id}`">
              <td>{{ row['审计编号'] }}</td>
              <td>{{ row['诊断时间'] }}</td>
              <td>{{ row['模型版本'] }}</td>
              <td>{{ row['设备编号'] }}</td>
              <td>{{ row['诊断摘要'] }}</td>
              <td>{{ row['遮蔽症状'] }}</td>
              <td>{{ row['负责人'] }}</td>
              <td>{{ row.status }}</td>
              <td class="muted-cell">{{ row['访问控制'] }}</td>
              <td class="row-actions">
                <button type="button" class="link" :data-testid="`open-audit-${row.id}`" @click="openAudit(row)">
                  查看事项
                </button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="section-title">调阅回执（已出具的调阅结果与接收角色）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>回执编号</th><th>审计编号</th><th>证据域</th><th>申请人</th><th>接收角色</th>
              <th>批准状态</th><th>核销状态</th><th>撤回时间</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="receipt in receipts" :key="String(receipt.id)" :data-testid="`receipt-row-${receipt.id}`">
              <td>{{ receipt['回执编号'] }}</td>
              <td>{{ receipt['审计编号'] }}</td>
              <td>{{ receipt['证据域'] }}</td>
              <td>{{ receipt['申请人'] }}</td>
              <td>{{ receipt['接收角色'] }}</td>
              <td>{{ receipt.status }}</td>
              <td>{{ receipt['核销状态'] }}</td>
              <td>{{ receipt['撤回时间'] || '—' }}</td>
              <td class="row-actions">
                <button
                  v-if="receipt.status === '待批准'"
                  type="button" class="link"
                  :data-testid="`approve-${receipt.id}`"
                  @click="onApprove(receipt.id)"
                >批准</button>
                <button
                  v-if="receipt.status !== '已撤回'"
                  type="button" class="link danger"
                  :data-testid="`withdraw-${receipt.id}`"
                  @click="onWithdraw(receipt.id)"
                >撤回例外</button>
                <button
                  v-if="receipt.status === '已批准' && receipt['核销状态'] === '待核销'"
                  type="button" class="link"
                  :data-testid="`redeem-${receipt.id}`"
                  @click="onRedeem(receipt.id)"
                >核销调阅</button>
              </td>
            </tr>
          </tbody>
        </table>
      </div>

      <h3 class="section-title">调阅留痕（接收角色与实际使用的材料）</h3>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>留痕编号</th><th>回执编号</th><th>审计编号</th><th>使用人</th><th>接收角色</th><th>使用材料</th><th>交付结果</th><th>使用时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="log in usage" :key="String(log.id)" :data-testid="`usage-row-${log.id}`">
              <td>{{ log['留痕编号'] }}</td>
              <td>{{ log['回执编号'] }}</td>
              <td>{{ log['审计编号'] }}</td>
              <td>{{ log['使用人'] }}</td>
              <td>{{ log['接收角色'] }}</td>
              <td>{{ log['使用材料'] }}</td>
              <td>{{ log['交付结果'] }}</td>
              <td>{{ log['使用时间'] }}</td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>

    <!-- 事项详情视图：复验任务与例外调阅 -->
    <div v-else class="audit-detail-view" data-testid="audit-detail">
      <button type="button" class="btn ghost" data-testid="back-to-list" @click="backToList">← 返回诊断审计列表</button>

      <article class="detail-card">
        <h3>{{ selectedAudit['审计编号'] }} · 受控证据复核</h3>
        <dl class="detail-grid">
          <div><dt>设备编号</dt><dd>{{ selectedAudit['设备编号'] }}</dd></div>
          <div><dt>模型版本</dt><dd>{{ selectedAudit['模型版本'] }}</dd></div>
          <div><dt>诊断时间</dt><dd>{{ selectedAudit['诊断时间'] }}</dd></div>
          <div><dt>当前状态</dt><dd>{{ selectedAudit.status }}</dd></div>
          <div class="full-span"><dt>诊断摘要</dt><dd>{{ selectedAudit['诊断摘要'] }}</dd></div>
          <div class="full-span"><dt>遮蔽症状（普通接手人核对分类用）</dt><dd>{{ selectedAudit['遮蔽症状'] }}</dd></div>
        </dl>
        <p class="evidence-notice" data-testid="evidence-notice">
          原现场说明为受控证据，当前响应不含原件。{{ selectedAudit['访问控制'] }}
          <template v-if="selectedAudit['遮蔽范围']">
            <br />被遮蔽的范围：{{ selectedAudit['遮蔽范围'] }}
          </template>
        </p>

        <form class="inline-form" @submit.prevent="onApply">
          <label class="create-field">
            <span>例外调阅申请（仅工程师可提交）</span>
            <input
              v-model="purpose"
              data-testid="exception-purpose"
              placeholder="说明本次复验为何需要原始现场说明"
            />
          </label>
          <button
            type="submit"
            class="btn primary"
            data-testid="submit-exception"
            :disabled="session.role !== 'engineer' || submitting"
          >申请例外调阅</button>
        </form>
      </article>

      <article v-for="task in tasksForAudit" :key="String(task.id)" class="detail-card" data-testid="review-task">
        <h3>模型复验任务 {{ task['任务编号'] }}</h3>
        <dl class="detail-grid">
          <div><dt>当前负责人</dt><dd>{{ task['当前负责人'] }}</dd></div>
          <div><dt>前任工程师</dt><dd>{{ task['前任工程师'] || '—' }}</dd></div>
          <div><dt>复验状态</dt><dd>{{ task['复验状态'] }}</dd></div>
          <div><dt>允许故障词</dt><dd>{{ task['允许故障词'] }}</dd></div>
          <div class="full-span"><dt>关联回执</dt><dd>{{ task['关联回执'] }}</dd></div>
          <div v-if="task['结论']" class="full-span"><dt>复验结论</dt><dd>{{ task['结论'] }}</dd></div>
        </dl>
        <p v-if="task['附注']" class="muted-cell">任务背景：{{ task['附注'] }}</p>

        <div class="receipt-status">
          <h4>访问证据（本笔审计涉及的回执）</h4>
          <ul>
            <li v-for="receipt in task['回执状态']" :key="receipt['回执编号']" :data-testid="`task-receipt-${receipt['回执编号']}`">
              {{ receipt['回执编号'] }}｜证据域 {{ receipt['证据域'] }}｜接收角色 {{ receipt['接收角色'] }}
              ｜批准 {{ receipt['状态'] }}｜{{ receipt['核销状态'] }}
              <template v-if="receipt['撤回时间']">｜撤回于 {{ receipt['撤回时间'] }}</template>
            </li>
          </ul>
          <p v-if="task['提示']" class="evidence-notice" data-testid="task-mask-hint">{{ task['提示'] }}</p>
          <ul v-if="task['遮蔽范围']" class="mask-list">
            <li v-for="scope in task['遮蔽范围']" :key="scope">被遮蔽范围：{{ scope }}</li>
          </ul>
        </div>

        <div class="action-row">
          <form class="inline-form" @submit.prevent="onHandoff(task.id)">
            <label class="create-field">
              <span>移交接手人（前任复验仍在执行）</span>
              <input v-model="handoffTarget" data-testid="handoff-target" placeholder="接手人姓名，如：接手人乙" />
            </label>
            <button type="submit" class="btn" data-testid="submit-handoff" :disabled="submitting">移交复验</button>
          </form>
        </div>

        <div class="action-row">
          <form class="inline-form" @submit.prevent="onRetry(task.id, '普通试算')">
            <label class="create-field">
              <span>普通试算（只允许故障词：{{ task['允许故障词'] }}）</span>
              <input v-model="trialText" data-testid="trial-input" placeholder="输入试算结论，越界词会被拦下" />
            </label>
            <button type="submit" class="btn" data-testid="plain-trial" :disabled="submitting">运行普通试算</button>
          </form>
          <button
            type="button"
            class="btn primary"
            data-testid="full-retry"
            :disabled="submitting"
            @click="onRetry(task.id, '完整复验')"
          >完整复验（核销回执后交付原件）</button>
        </div>

        <div v-if="lastTrial" class="result-card" data-testid="trial-result">
          <h4>最近一次试算/复验结果</h4>
          <dl class="detail-grid">
            <div><dt>模式</dt><dd>{{ lastTrial['试算模式'] }}</dd></div>
            <div v-if="lastTrial['回执编号']"><dt>核销回执</dt><dd>{{ lastTrial['回执编号'] }}</dd></div>
            <div v-if="lastTrial['越界词']" class="full-span"><dt>越界词</dt><dd>{{ lastTrial['越界词'].join('、') || '无' }}</dd></div>
            <div v-if="lastTrial['证据使用']" class="full-span"><dt>证据使用</dt><dd>{{ lastTrial['证据使用'] }}</dd></div>
            <div v-if="lastTrial['遮蔽范围提示']" class="full-span"><dt>遮蔽范围提示</dt><dd>{{ lastTrial['遮蔽范围提示'] }}</dd></div>
            <div v-if="lastTrial['隔离说明']" class="full-span"><dt>证据域隔离</dt><dd>{{ lastTrial['隔离说明'] }}</dd></div>
            <div v-if="lastTrial['交付材料']" class="full-span">
              <dt>核销后交付的原现场证据</dt>
              <dd class="raw-evidence" data-testid="raw-evidence">{{ lastTrial['交付材料'] }}</dd>
            </div>
          </dl>
        </div>
      </article>
    </div>

    <footer class="page-foot">
      <span v-if="message" :class="messageOk ? 'ok-text' : 'error-text'" data-testid="audit-message">{{ message }}</span>
    </footer>
  </section>
</template>

<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'

import {
  applyException,
  approveReceipt,
  getTask,
  handoffTask,
  listAudits,
  listReceipts,
  listTasks,
  listUsage,
  redeemReceipt,
  retryReview,
  withdrawReceipt,
  type ReceiptRow,
  type ReviewTaskRow,
  type TrialResult,
  type UsageRow,
} from '@/api/audit-service'
import { ROLE_OPTIONS, session, setRole, roleLabel } from '@/data/session'
import type { EntryRow } from '@/data/types'

const audits = ref<EntryRow[]>([])
const receipts = ref<ReceiptRow[]>([])
const usage = ref<UsageRow[]>([])
const tasks = ref<ReviewTaskRow[]>([])
const selectedAudit = ref<EntryRow | null>(null)
const taskDetails = ref<Record<number, ReviewTaskRow>>({})

const purpose = ref('')
const handoffTarget = ref('接手人乙')
const trialText = ref('绝缘电阻')
const lastTrial = ref<TrialResult | null>(null)
const message = ref('')
const messageOk = ref(true)
const submitting = ref(false)

const currentRoleLabel = computed(() => roleLabel())
const tasksForAudit = computed(() =>
  selectedAudit.value
    ? tasks.value.filter((task) => task['审计编号'] === selectedAudit.value!['审计编号'])
    : [],
)

function notify(text: string, ok = true) {
  message.value = text
  messageOk.value = ok
}

async function loadAll() {
  try {
    const [auditPage, receiptRows, usageRows, taskRows] = await Promise.all([
      listAudits(),
      listReceipts(),
      listUsage(),
      listTasks(),
    ])
    audits.value = auditPage.items
    receipts.value = receiptRows
    usage.value = usageRows
    tasks.value = taskRows
  } catch (error) {
    notify(error instanceof Error ? error.message : '审计数据读取失败', false)
  }
}

async function refreshTaskDetail(taskId: number) {
  const detail = await getTask(taskId)
  taskDetails.value[taskId] = detail
  const index = tasks.value.findIndex((task) => task.id === taskId)
  if (index >= 0) tasks.value[index] = detail
}

function switchRole(code: 'engineer' | 'handover') {
  setRole(code)
  selectedAudit.value = null
  lastTrial.value = null
  notify(`已切换为${currentRoleLabel.value}`)
  void loadAll()
}

async function openAudit(row: EntryRow) {
  selectedAudit.value = row
  message.value = ''
  await loadAll()
  for (const task of tasksForAudit.value) {
    await refreshTaskDetail(task.id)
  }
}

function backToList() {
  selectedAudit.value = null
  lastTrial.value = null
  void loadAll()
}

async function runStep(action: () => Promise<{ ok: boolean; message: string; entry?: Record<string, unknown> | null }>,
                       successText?: string) {
  submitting.value = true
  try {
    const result = await action()
    if (!result.ok) {
      notify(result.message, false)
      return result
    }
    notify(successText ?? result.message, true)
    await loadAll()
    if (selectedAudit.value) {
      for (const task of tasksForAudit.value) {
        await refreshTaskDetail(task.id)
      }
    }
    return result
  } finally {
    submitting.value = false
  }
}

function onApply() {
  if (!selectedAudit.value) return
  void runStep(async () => {
    const result = await applyException(Number(selectedAudit.value!.id), purpose.value)
    if (result.ok) purpose.value = ''
    return result
  })
}

function onApprove(receiptId: number) {
  void runStep(() => approveReceipt(receiptId))
}

function onWithdraw(receiptId: number) {
  void runStep(() => withdrawReceipt(receiptId))
}

function onRedeem(receiptId: number) {
  void runStep(() => redeemReceipt(receiptId))
}

function onHandoff(taskId: number) {
  void runStep(() => handoffTask(taskId, handoffTarget.value))
}

async function onRetry(taskId: number, mode: '普通试算' | '完整复验') {
  const result = await runStep(() => retryReview(taskId, mode, trialText.value))
  if (result.ok && result.entry) {
    lastTrial.value = result.entry as unknown as TrialResult
  }
}

onMounted(loadAll)
</script>

<style scoped>
.role-switch { display: flex; gap: 8px; }
.role-banner {
  background: #eef4ef;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 10px 14px;
  font-size: 13px;
}
.section-title { font-size: 16px; margin: 22px 0 10px; }
.muted-cell { color: var(--muted); font-size: 12px; }
.detail-card {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 12px;
  padding: 18px;
  margin: 14px 0;
}
.detail-grid { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px 18px; margin: 12px 0; }
.detail-grid .full-span { grid-column: 1 / -1; }
.detail-grid dt { font-size: 12px; color: var(--muted); }
.detail-grid dd { margin: 2px 0 0; font-size: 14px; }
.evidence-notice {
  background: #fbf3e6;
  border: 1px solid #e3cfa6;
  border-radius: 8px;
  padding: 10px 12px;
  font-size: 13px;
}
.inline-form { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; margin: 12px 0; }
.inline-form .create-field { flex: 1 1 260px; margin-bottom: 0; }
.action-row { border-top: 1px dashed var(--border); padding-top: 12px; margin-top: 12px; }
.receipt-status h4 { margin: 8px 0; }
.mask-list { color: #b42318; font-size: 13px; padding-left: 18px; }
.raw-evidence {
  background: #101828;
  color: #e5e7eb;
  border-radius: 8px;
  padding: 10px 12px;
  font-family: 'IBM Plex Mono', monospace;
  font-size: 12px;
}
.result-card { background: #f6f8fb; border-radius: 10px; padding: 12px 14px; margin-top: 12px; }
.link.danger { color: #b42318; }
.ok-text { color: #175849; }
</style>
