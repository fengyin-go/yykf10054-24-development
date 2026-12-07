import { createRouter, createWebHistory } from 'vue-router'

import Overview from '@/views/Overview.vue'
import WorkbenchView from '@/views/WorkbenchView.vue'
import AuditWorkbench from '@/views/AuditWorkbench.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    { path: '/', name: 'overview', component: Overview },
    // 诊断审计涉及受控证据与例外调阅，使用独立工作台承载角色遮蔽与回执核销。
    { path: '/audit', name: 'audit', component: AuditWorkbench },
    { path: '/:moduleKey', name: 'module', component: WorkbenchView, props: true },
  ],
})

export default router
