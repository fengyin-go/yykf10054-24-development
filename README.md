# 故障诊断台

本地分类模型根据设备运行参数和历史检修记录判断故障类型，展示判断依据并将低置信度预测交给人工研判。

界面使用 Vue 3 + Vite + TypeScript，服务使用 FastAPI（Python）。
两边各自独立启动，前端 dev server 已关掉自动打开页面，启动后按终端打印的地址手工打开。

## 目录结构

```text
.
├── frontend/                 Vue 3 + Vite + TypeScript 前端
│   ├── src/views/WorkbenchView.vue|tsx  全部模块共享工作台
│   ├── src/data/modules.ts              18个业务模块配置
│   ├── src/api/              统一请求封装
│   └── vite.config.ts        dev server 配置（open: false）
├── backend/                  FastAPI（Python） 后端
│   ├── app/routers/resource.py  通用查询/导出/登记/动作接口
│   ├── app/services/<key>.py    每个模块独立领域逻辑
│   ├── app/services/base.py     共享服务骨架
│   └── app/store.py          内存数据仓库与示例数据
├── .gitignore
└── docker-compose.yml
```

## 启动

### 后端

```bash
cd backend
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
./run.sh
```

健康检查：`curl http://127.0.0.1:8000/api/health`

### 前端

```bash
cd frontend
npm ci
npm run dev
```

前端默认监听 `http://127.0.0.1:5173/`，dev server 不会自动打开浏览器，
需要自己访问。`/api` 由 vite 代理到后端 `http://127.0.0.1:8000`。

## 业务模块

| 模块 | 目录 | 业务对象 | 主要字段 |
| --- | --- | --- | --- |
| 设备台账 | `device` | 设备 | 设备编号、设备名称、设备类型 |
| 运行参数 | `parameter` | 参数 | 参数编号、参数名称、当前数值 |
| 诊断模型 | `model` | 模型 | 模型版本、训练日期、准确率值 |
| 诊断预测 | `prediction` | 预测 | 预测编号、设备编号、预测故障 |
| 人工研判 | `review` | 研判 | 研判编号、原预测项、研判意见 |
| 维修记录 | `repair_log` | 维修记录 | 记录编号、故障类型、报修时间 |
| 传感器校准 | `sensor` | 传感器 | 传感器编号、安装位置、校准日期 |
| 趋势分析 | `trend` | 趋势 | 趋势编号、参数编号、变化方向 |
| 振动监测 | `vibration` | 振动 | 监测编号、振动频率、振幅数值 |
| 温度热像 | `thermal` | 温度 | 热像编号、最高温度、异常区域 |
| 润滑油分析 | `lubrication` | 润滑油 | 油样编号、采样日期、粘度数值 |
| 部件关联 | `component` | 部件 | 部件编号、部件名称、适用设备 |
| 训练样本 | `training` | 样本 | 样本编号、故障现象、标注类型 |
| 纠错记录 | `feedback` | 纠错 | 纠错编号、错误预测、正确故障 |
| 停机记录 | `downtime` | 停机 | 停机编号、设备编号、停机时长 |
| 诊断规则 | `rule` | 规则 | 规则编号、规则条件、故障类型 |
| 告警策略 | `alarm` | 告警 | 策略编号、告警级别、通知方式 |
| 检修计划 | `plan` | 计划 | 计划编号、设备编号、计划日期 |
| 可靠性指标 | `mtbf` | 可靠性 | 指标编号、MTBF值、MTTR值 |
| 诊断审计 | `audit` | 审计 | 审计编号、诊断时间、模型版本 |
| 调阅回执 | `access_receipt` | 调阅回执 | 回执编号、审计编号、证据域、接收角色、核销状态 |
| 复验任务 | `review_task` | 复验任务 | 任务编号、审计编号、当前负责人、允许故障词 |
| 调阅留痕 | `access_usage` | 调阅留痕 | 留痕编号、回执编号、使用人、使用材料 |

## 诊断审计的受控证据访问

诊断审计的诊断摘要与遮蔽症状可直接核对分类，但**原始现场说明是受控证据**，
不进入普通列表/详情/导出响应，按下面的闭环管理：

- **角色**：请求头 `X-Access-Role`（`engineer` 工程师 / `handover` 接手人，缺省按接手人）
  与 `X-Access-User`（`A` 工程师甲 / `B` 接手人乙，代号在后端映射中文名）。
  HTTP 头只允许 latin-1，故角色与用户均走 ASCII 代号。
- **例外申请**：只有工程师能 `POST /api/audit-access/audits/{id}/exception`，
  接手人调用返回 403，只能看遮蔽症状。
- **回执核销**：批准后的回执须在模型复验时
  `POST /api/audit-access/receipts/{id}/redeem` 核销，核销成功才按回执指定的
  **证据域**（`审计编号:现场说明`）交付原件；回执一次性，撤回或重复核销均拒绝。
- **证据域隔离**：回执只对指定证据域生效，同设备号码下其他病例的操作人信息
  不会随回执交付，交付响应显式列出未交付的病例范围。
- **留痕可查**：每次核销在 `access_usage` 留痕，`GET /api/audit-access/usage`
  可查清每笔材料的接收角色与实际使用材料；接手人视角仍对工号做遮蔽。
- **普通试算**：无有效已核销回执时完整复验被拒，但普通试算仍可运行，
  且只允许任务配置的故障词，越界词会被标记，全过程不接触原件。
- **移交**：`POST /api/audit-access/tasks/{id}/handoff` 移交给接手人后，
  前任工程师的复验仍标记为执行中；原例外批准可随时撤回，撤回后即刻停止生效。

前端 `/audit` 使用独立的 `AuditWorkbench.vue`，顶部可切换工程师甲/接手人乙视角，
角色选择持久化在 `localStorage`。

## 约定

- 全部模块共享`frontend/src/views/WorkbenchView.vue|tsx`和一套资源路由。
- 各模块的校验和状态流转位于对应的服务文件中。
- 列表接口统一返回 `{ items, total, page, size }`，动作接口统一返回 `{ ok, message }`。
- 状态流转只允许在 `app/services` 里改，路由层不做业务判断。
