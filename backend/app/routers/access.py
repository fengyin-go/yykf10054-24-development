"""诊断审计的受控访问接口。

涉敏现场证据不走通用资源路由：申请例外、批准/撤回回执、核销调阅、移交复验
都在这里显式建模，确保每一步都有角色校验和留痕。路由在通用资源路由之前注册。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from app.schemas import (
    ActionResult,
    ExceptionApplyPayload,
    HandoffPayload,
    RetryReviewPayload,
)
from app.services.audit import AuditService

router = APIRouter(prefix="/api/audit-access", tags=["诊断审计受控访问"])


def _audit_service() -> AuditService:
    return AuditService()


def _caller(request: Request) -> tuple[str | None, str | None]:
    return request.headers.get("X-Access-Role"), request.headers.get("X-Access-User")


def _respond(result: tuple[dict[str, Any] | None, str]) -> ActionResult | JSONResponse:
    entry, message = result
    if entry is None:
        # 权限/状态类拒绝用 403，前端仍可从 message 读到可读原因。
        return JSONResponse(status_code=403, content={"ok": False, "message": message})
    return ActionResult(ok=True, message=message, entry=entry)


@router.get("/receipts")
def list_receipts(request: Request, audit_no: str | None = None) -> dict[str, Any]:
    """已出具的调阅结果：回执清单（含接收角色、证据域、核销与撤回状态）。"""
    service = _audit_service()
    return {"items": service.list_receipts(audit_no)}


@router.get("/usage")
def list_usage(request: Request) -> dict[str, Any]:
    """调阅留痕：查清每笔材料的接收角色与实际使用的材料。"""
    role, _ = _caller(request)
    service = _audit_service()
    return {"items": service.list_usage(role)}


@router.get("/tasks")
def list_tasks() -> dict[str, Any]:
    return {"items": _audit_service().list_tasks()}


@router.get("/tasks/{task_id}")
def get_task(task_id: int, request: Request) -> Any:
    service = _audit_service()
    role, _ = _caller(request)
    task = service.get_task(task_id, role)
    if task is None:
        return JSONResponse(status_code=404, content={"ok": False, "message": "复验任务不存在"})
    return task


@router.post("/audits/{audit_id}/exception", response_model=ActionResult)
def apply_exception(audit_id: int, payload: ExceptionApplyPayload, request: Request) -> Any:
    role, user = _caller(request)
    return _respond(
        _audit_service().apply_exception(audit_id, role, user, payload.purpose))


@router.post("/receipts/{receipt_id}/approve", response_model=ActionResult)
def approve_receipt(receipt_id: int) -> Any:
    return _respond(_audit_service().approve_receipt(receipt_id))


@router.post("/receipts/{receipt_id}/withdraw", response_model=ActionResult)
def withdraw_receipt(receipt_id: int) -> Any:
    return _respond(_audit_service().withdraw_receipt(receipt_id))


@router.post("/receipts/{receipt_id}/redeem", response_model=ActionResult)
def redeem_receipt(receipt_id: int, request: Request) -> Any:
    role, user = _caller(request)
    return _respond(_audit_service().redeem_receipt(receipt_id, role, user))


@router.post("/tasks/{task_id}/handoff", response_model=ActionResult)
def handoff_task(task_id: int, payload: HandoffPayload) -> Any:
    return _respond(_audit_service().handoff_review(task_id, payload.to_user))


@router.post("/tasks/{task_id}/retry", response_model=ActionResult)
def retry_review(task_id: int, payload: RetryReviewPayload, request: Request) -> Any:
    role, user = _caller(request)
    return _respond(
        _audit_service().retry_review(task_id, role, user, payload.mode, payload.conclusion))
