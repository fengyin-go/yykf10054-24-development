"""诊断审计领域服务。

诊断审计列表只开放诊断摘要与遮蔽症状；涉敏的原始现场说明是受控证据，
工程师必须先申请例外调阅、拿到批准回执并在复验时核销回执，模型复验才可以
使用这笔获准的材料。回执只对指定证据域生效，同设备其他病例的操作人信息
不会随回执交付；每一次实际调阅都在 access_usage 中留痕，可查清接收角色
与实际使用的材料。
"""
from __future__ import annotations

import re
from datetime import datetime
from typing import Any

from app.store import store
from app.services.base import BaseModuleService

ROLE_ENGINEER = "工程师"
ROLE_HANDOVER = "接手人"
ROLES = (ROLE_ENGINEER, ROLE_HANDOVER)
# HTTP 头只允许 latin-1，角色与操作人以 ASCII 代号传输，中文展示名在此映射。
ROLE_CODES = {"engineer": ROLE_ENGINEER, "handover": ROLE_HANDOVER}
USER_CODES = {"A": "工程师甲", "B": "接手人乙"}

RECEIPT_MODULE = "access_receipt"
TASK_MODULE = "review_task"
USAGE_MODULE = "access_usage"

# 现场说明里的涉敏标识：巡检/操作人工号。非工程师角色拿到的任何文本都要过遮蔽。
_SENSITIVE_PATTERNS = (
    re.compile(r"工号\s*[A-Za-z0-9]+-[A-Za-z0-9]+"),
    re.compile(r"工号\s*[A-Za-z0-9]+"),
)
_MASK = "工号 ****"

RECEIPT_STATUSES = ("待批准", "已批准", "已撤回")
TASK_STATUSES = ("待复验", "复验中", "复验完成")


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def mask_sensitive(text: Any) -> Any:
    """把文本中的工号标识替换成遮蔽词，非文本原样返回。"""
    if not isinstance(text, str):
        return text
    masked = text
    for pattern in _SENSITIVE_PATTERNS:
        masked = pattern.sub(_MASK, masked)
    return masked


class AuditService(BaseModuleService):
    MODULE = "audit"
    ENTITY = "审计"
    OPERATION_TERM = "审计确认"
    ACTION_HOLD = None
    LIST_FIELDS = [
        "审计编号", "诊断时间", "模型版本", "设备编号", "诊断摘要",
        "遮蔽症状", "现场说明", "负责人", "附注",
    ]
    REQUIRED_FIELDS = ["审计编号", "诊断时间", "模型版本"]
    STATUS_ORDER = ["草稿", "待确认", "已确认", "已撤回"]
    ACTION_RULES = {"审计确认": "已确认", "提交确认": "待确认", "撤回记录": "已撤回"}
    NEGATIVE_ACTIONS = ["撤回记录"]

    # ------------------------------------------------------------------ 角色与遮蔽
    @staticmethod
    def normalize_role(role: str | None) -> str:
        if role in ROLES:
            return role
        return ROLE_CODES.get((role or "").strip().lower(), ROLE_HANDOVER)

    @staticmethod
    def normalize_user(user: str | None) -> str:
        if not user:
            return "当前用户"
        code = user.strip()
        return USER_CODES.get(code, code) or "当前用户"

    def _public_audit(self, row: dict[str, Any], role: str) -> dict[str, Any]:
        """列表/详情对外视图：任何角色都拿不到原始现场说明，只给遮蔽症状。"""
        view = {key: mask_sensitive(value) for key, value in row.items() if key != "现场说明"}
        # 兼容历史数据：旧版审计没有遮蔽症状时，用诊断摘要兜底，保证列表仍有可核对的分类词。
        if not view.get("遮蔽症状"):
            view["遮蔽症状"] = view.get("诊断摘要", "")
        if role == ROLE_ENGINEER:
            view["访问控制"] = "可申请例外调阅并在复验时核销回执，核销后按回执证据域调阅原始现场说明"
        else:
            view["访问控制"] = "原始现场说明为受控证据，当前角色仅可查看遮蔽症状核对分类"
            view["遮蔽范围"] = "现场说明原件（含巡检/操作人工号、原始巡检记录）已遮蔽"
        return view

    def list_entries(self, *, filters=None, keyword=None, status=None,
                     page=1, size=20, role=None, user=None):
        role = self.normalize_role(role)
        rows, total = super().list_entries(
            filters=filters, keyword=keyword, status=status, page=page, size=size)
        return [self._public_audit(row, role) for row in rows], total

    def get_entry(self, entry_id: int, role=None, user=None):
        role = self.normalize_role(role)
        row = super().get_entry(entry_id)
        if row is None:
            return None
        return self._public_audit(row, role)

    # ------------------------------------------------------------------ 例外申请
    def apply_exception(self, audit_id: int, role: str | None, user: str | None,
                        purpose: str) -> tuple[dict[str, Any] | None, str]:
        role = self.normalize_role(role)
        user = self.normalize_user(user)
        if role != ROLE_ENGINEER:
            return None, "普通接手人无权申请例外调阅，仅可查看遮蔽症状核对分类"
        audit = store.find(self.MODULE, audit_id)
        if audit is None:
            return None, f"{self.ENTITY} {audit_id} 不存在或已归档"
        if not purpose.strip():
            return None, "请填写例外调阅用途说明"
        with store.edit(RECEIPT_MODULE):
            rows = store.rows(RECEIPT_MODULE)
            in_flight = next((
                row for row in rows
                if row["审计编号"] == audit["审计编号"]
                and row["申请人"] == user
                and row["status"] in ("待批准", "已批准")
            ), None)
            if in_flight is not None:
                return None, f"已有在途调阅申请 {in_flight['回执编号']}，请勿重复申请"
            receipt = {
                "id": max((int(row.get("id", 0)) for row in rows), default=0) + 1,
                "status": "待批准",
                "pending": True,
                "abnormal": False,
                "回执编号": f"RCPT-{max((int(row.get('id', 0)) for row in rows), default=0) + 1:04d}",
                "审计编号": audit["审计编号"],
                "证据域": f"{audit['审计编号']}:现场说明",
                "设备编号": audit.get("设备编号", ""),
                "申请人": user,
                "接收角色": ROLE_ENGINEER,
                "批准人": "",
                "用途说明": purpose.strip(),
                "材料范围": f"仅 {audit['审计编号']} 现场说明原件，不含同设备其他病例操作人信息",
                "核销状态": "待核销",
                "核销时间": "",
                "撤回时间": "",
            }
            rows.append(receipt)
            return receipt, "例外调阅申请已提交，等待审计主管批准"

    def approve_receipt(self, receipt_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit(RECEIPT_MODULE):
            receipt = store.find(RECEIPT_MODULE, receipt_id)
            if receipt is None:
                return None, f"调阅回执 {receipt_id} 不存在"
            if receipt["status"] != "待批准":
                return None, f"回执当前为{receipt['status']}，不能批准"
            receipt["status"] = "已批准"
            receipt["pending"] = True
            receipt["批准人"] = "审计主管"
            return receipt, f"回执 {receipt['回执编号']} 已批准，仅限指定证据域使用"

    def withdraw_receipt(self, receipt_id: int) -> tuple[dict[str, Any] | None, str]:
        with store.edit(RECEIPT_MODULE):
            receipt = store.find(RECEIPT_MODULE, receipt_id)
            if receipt is None:
                return None, f"调阅回执 {receipt_id} 不存在"
            if receipt["status"] == "已撤回":
                return None, "回执已撤回，无需重复操作"
            receipt["status"] = "已撤回"
            receipt["pending"] = False
            receipt["abnormal"] = True
            receipt["撤回时间"] = _now()
            return receipt, f"回执 {receipt['回执编号']} 的例外批准已撤回，即刻停止生效"

    def list_receipts(self, audit_no: str | None = None) -> list[dict[str, Any]]:
        rows = store.rows(RECEIPT_MODULE)
        if audit_no:
            rows = [row for row in rows if row["审计编号"] == audit_no]
        return [{key: mask_sensitive(value) for key, value in row.items()} for row in rows]

    # ------------------------------------------------------------------ 核销与交付
    def redeem_receipt(self, receipt_id: int, role: str | None,
                       user: str | None) -> tuple[dict[str, Any] | None, str]:
        """核销可核销回执：只有工程师 + 已批准 + 待核销 + 证据域匹配才交付原件。"""
        role = self.normalize_role(role)
        user = self.normalize_user(user)
        if role != ROLE_ENGINEER:
            return None, "普通接手人无权核销回执调阅原始证据，可继续使用遮蔽症状做普通试算"
        with store.edit(RECEIPT_MODULE):
            receipt = store.find(RECEIPT_MODULE, receipt_id)
            if receipt is None:
                return None, f"调阅回执 {receipt_id} 不存在"
            if receipt["status"] == "已撤回":
                return None, f"回执 {receipt['回执编号']} 的例外批准已撤回，不能核销调阅"
            if receipt["status"] != "已批准":
                return None, f"回执 {receipt['回执编号']} 当前为{receipt['status']}，尚不可核销"
            if receipt["核销状态"] == "已核销":
                return None, f"回执 {receipt['回执编号']} 已核销，获准材料只能使用一次"
            audit = next(
                (row for row in store.rows(self.MODULE)
                 if row["审计编号"] == receipt["审计编号"]),
                None,
            )
            if audit is None:
                return None, "回执指向的审计事项不存在，拒绝交付"
            expected_domain = f"{audit['审计编号']}:现场说明"
            if receipt["证据域"] != expected_domain:
                return None, "回执证据域与复验事项不匹配，拒绝交付原证据"
            receipt["核销状态"] = "已核销"
            receipt["核销时间"] = _now()
            receipt_snapshot = dict(receipt)
            raw_evidence = audit.get("现场说明", "")
            audit_no = audit["审计编号"]
            device_no = audit.get("设备编号", "")

        # 调阅留痕与回执分属不同模块，按顺序各自开事务，避免跨模块嵌套写入。
        with store.edit(USAGE_MODULE):
            usage_rows = store.rows(USAGE_MODULE)
            usage = {
                "id": max((int(row.get("id", 0)) for row in usage_rows), default=0) + 1,
                "status": "已留痕",
                "pending": False,
                "abnormal": False,
                "留痕编号": f"USE-{max((int(row.get('id', 0)) for row in usage_rows), default=0) + 1:04d}",
                "回执编号": receipt_snapshot["回执编号"],
                "审计编号": audit_no,
                "证据域": expected_domain,
                "使用人": user,
                "接收角色": ROLE_ENGINEER,
                "使用材料": f"{audit_no} 现场说明原件（含工号巡检记录）",
                "交付结果": "已交付原件",
                "使用时间": _now(),
            }
            usage_rows.append(usage)

        same_device_others = [
            row["审计编号"] for row in store.rows(self.MODULE)
            if row.get("设备编号") == device_no and row["审计编号"] != audit_no
        ]
        other_cases = [
            row["审计编号"] for row in store.rows(self.MODULE)
            if row["审计编号"] != audit_no
        ]
        return {
            "回执编号": receipt_snapshot["回执编号"],
            "审计编号": audit_no,
            "证据域": expected_domain,
            "交付材料": raw_evidence,
            "接收角色": ROLE_ENGINEER,
            "使用人": user,
            "隔离说明": (
                f"本回执仅对 {expected_domain} 生效。同设备 {device_no} 的其他病例"
                f"（{'、'.join(same_device_others) or '无'}）操作人信息不在获准范围内；"
                f"其余病例（{'、'.join(other_cases)}）的现场说明与操作人信息均未交付"
            ),
        }, f"回执 {receipt_snapshot['回执编号']} 已核销，原始现场说明按证据域交付"

    def list_usage(self, role: str | None) -> list[dict[str, Any]]:
        role = self.normalize_role(role)
        rows = store.rows(USAGE_MODULE)
        if role == ROLE_ENGINEER:
            return [dict(row) for row in rows]
        # 接手人能查调阅结果（接收角色、用了什么材料），但材料里的工号仍须遮蔽。
        return [{key: mask_sensitive(value) for key, value in row.items()} for row in rows]

    # ------------------------------------------------------------------ 复验任务
    def list_tasks(self) -> list[dict[str, Any]]:
        return [dict(row) for row in store.rows(TASK_MODULE)]

    def get_task(self, task_id: int, role: str | None) -> dict[str, Any] | None:
        role = self.normalize_role(role)
        task = store.find(TASK_MODULE, task_id)
        if task is None:
            return None
        view = dict(task)
        receipts = [
            row for row in store.rows(RECEIPT_MODULE)
            if row["审计编号"] == task["审计编号"]
        ]
        view["回执状态"] = [
            {
                "回执编号": row["回执编号"],
                "状态": row["status"],
                "核销状态": row["核销状态"],
                "证据域": row["证据域"],
                "接收角色": row["接收角色"],
                "撤回时间": row["撤回时间"],
            }
            for row in receipts
        ]
        view["遮蔽范围"] = [
            "现场说明原件中的巡检/操作人工号",
            "同设备其他病例的操作人信息",
        ]
        if role != ROLE_ENGINEER:
            view["提示"] = "当前为接手人视角：仅展示遮蔽症状与允许故障词，原现场说明受控不可见"
        return view

    def handoff_review(self, task_id: int, to_user: str) -> tuple[dict[str, Any] | None, str]:
        to_user = (to_user or "").strip()
        if not to_user:
            return None, "请填写接手人"
        with store.edit(TASK_MODULE):
            task = store.find(TASK_MODULE, task_id)
            if task is None:
                return None, f"复验任务 {task_id} 不存在"
            previous = task["当前负责人"]
            task["前任工程师"] = previous
            task["当前负责人"] = to_user
            task["复验状态"] = "复验中"
            task["status"] = "复验中"
            task["pending"] = True
            task["移交时间"] = _now()
            task["附注"] = (
                f"{_now()} 由 {previous} 移交给 {to_user}；前任复验仍在执行。"
                + task.get("附注", "")
            )
            return dict(task), f"复验任务已移交 {to_user}，前任工程师的复验仍在执行"

    def _effective_redeemed_receipt(self, audit_no: str) -> dict[str, Any] | None:
        return next((
            row for row in store.rows(RECEIPT_MODULE)
            if row["审计编号"] == audit_no
            and row["status"] == "已批准"
            and row["核销状态"] == "已核销"
        ), None)

    def retry_review(self, task_id: int, role: str | None, user: str | None,
                     mode: str, conclusion: str | None) -> tuple[dict[str, Any] | None, str]:
        role = self.normalize_role(role)
        user = self.normalize_user(user)
        if role != ROLE_ENGINEER:
            return None, "普通接手人只能运行遮蔽词普通试算，完整复验请由工程师核销回执后执行"
        task = store.find(TASK_MODULE, task_id)
        if task is None:
            return None, f"复验任务 {task_id} 不存在"
        allowed_words = [word for word in task.get("允许故障词", "").split("|") if word]
        audit = next(
            (row for row in store.rows(self.MODULE) if row["审计编号"] == task["审计编号"]),
            None,
        )
        if audit is None:
            return None, "复验事项缺失，拒绝试算"

        if mode == "普通试算":
            text = (conclusion or "").strip()
            illegal = [word for word in re.findall(r"[一-龥A-Za-z0-9]+", text)
                       if word not in allowed_words] if text else []
            with store.edit(TASK_MODULE):
                live_task = store.find(TASK_MODULE, task_id)
                live_task["附注"] = f"{_now()} {user} 完成一次普通试算（仅允许故障词）。" + live_task.get("附注", "")
            return {
                "试算模式": "普通试算",
                "允许故障词": allowed_words,
                "试算输入": text,
                "越界词": illegal,
                "试算依据": audit.get("遮蔽症状", ""),
                "证据使用": "未使用原始现场说明，受控证据未交付",
                "遮蔽范围提示": "现场说明原件（含工号、原始巡检记录）保持遮蔽",
            }, "普通试算已完成，仅使用被允许的故障词"

        if mode != "完整复验":
            return None, "复验模式只支持 普通试算 或 完整复验"

        receipt = self._effective_redeemed_receipt(task["审计编号"])
        if receipt is None:
            revoked = [
                row["回执编号"] for row in store.rows(RECEIPT_MODULE)
                if row["审计编号"] == task["审计编号"] and row["status"] == "已撤回"
            ]
            reason = (
                f"原例外批准已撤回（{ '、'.join(revoked) }），无有效已核销回执"
                if revoked else "缺少已核销的调阅回执"
            )
            return None, f"拒绝交付原证据：{reason}，请先申请并核销可核销回执；普通试算仍可运行"

        with store.edit(TASK_MODULE):
            live_task = store.find(TASK_MODULE, task_id)
            live_task["复验状态"] = "复验完成"
            live_task["status"] = "复验完成"
            live_task["pending"] = False
            live_task["结论"] = (conclusion or "").strip() or f"依据 {receipt['回执编号']} 调阅的现场说明完成复验"
            live_task["附注"] = (
                f"{_now()} {user} 凭 {receipt['回执编号']} 核销结果完成完整复验。"
                + live_task.get("附注", "")
            )
            snapshot = dict(live_task)
        return {
            "试算模式": "完整复验",
            "回执编号": receipt["回执编号"],
            "证据域": receipt["证据域"],
            "交付材料": audit.get("现场说明", ""),
            "复验结论": snapshot["结论"],
            "遮蔽范围提示": "本次交付仅限回执证据域，同设备其他病例操作人信息未交付",
        }, f"已核销回执 {receipt['回执编号']}，原始现场证据交付，复验完成"
