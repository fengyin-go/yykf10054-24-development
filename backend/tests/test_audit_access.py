# 诊断审计：涉敏现场证据的例外调阅、回执核销、证据域隔离与角色遮蔽
import pytest

from app.store import store
from app.services.audit import AuditService, ROLE_ENGINEER, ROLE_HANDOVER


@pytest.fixture(autouse=True)
def clean_modules():
    """每个用例从一份干净的受控模块数据开始。"""
    from app import seed
    for name in ("access_receipt", "review_task", "access_usage"):
        rows = [dict(row) for row in seed.SEED_ROWS[name]]
        with store.edit(name):
            current = store.rows(name)
            current.clear()
            current.extend(rows)
    yield


ENGINEER = {"role": ROLE_ENGINEER, "user": "工程师甲"}
HANDOVER = {"role": ROLE_HANDOVER, "user": "接手人乙"}


class TestMaskingAndRoles:
    def test_list_hides_raw_scene_for_all_roles(self):
        service = AuditService()
        items, total = service.list_entries(role=ROLE_ENGINEER, user="工程师甲")
        assert total >= 2
        for row in items:
            assert "现场说明" not in row
            assert "G-3102" not in str(row)
            assert "G-3155" not in str(row)
            assert row["遮蔽症状"]

    def test_detail_masks_worker_id(self):
        service = AuditService()
        view = service.get_entry(12, role=ROLE_HANDOVER, user="接手人乙")
        rendered = str(view)
        assert "工号 ****" in rendered or "G-" not in rendered
        assert "现场说明" not in view
        assert "受控证据" in view["访问控制"]

    def test_engineer_sees_application_hint(self):
        view = AuditService().get_entry(12, role=ROLE_ENGINEER, user="工程师甲")
        assert "例外调阅" in view["访问控制"]


class TestExceptionApplication:
    def test_handover_cannot_apply(self):
        receipt, msg = AuditService().apply_exception(12, ROLE_HANDOVER, "接手人乙", "复验需要")
        assert receipt is None
        assert "无权申请" in msg

    def test_engineer_applies_and_approves(self):
        service = AuditService()
        receipt, msg = service.apply_exception(12, ROLE_ENGINEER, "工程师甲", "模型复验核对原件")
        assert receipt is not None and receipt["status"] == "待批准"
        approved, msg2 = service.approve_receipt(receipt["id"])
        assert approved["status"] == "已批准"
        assert approved["证据域"] == "AUDI-0012:现场说明"

    def test_duplicate_in_flight_application_rejected(self):
        service = AuditService()
        first, _ = service.apply_exception(12, ROLE_ENGINEER, "工程师丙", "用途A")
        second, msg = service.apply_exception(12, ROLE_ENGINEER, "工程师丙", "用途B")
        assert second is None and "在途" in msg


class TestRedeemAndIsolation:
    def _fresh_approved_receipt(self, applicant="工程师甲"):
        service = AuditService()
        receipt, _ = service.apply_exception(12, ROLE_ENGINEER, applicant, "复验")
        approved, _ = service.approve_receipt(receipt["id"])
        return service, approved

    def test_handover_cannot_redeem(self):
        service = AuditService()
        receipt = store.find("access_receipt", 2)  # 种子里已批准、待核销的 RCPT-0002
        result, msg = service.redeem_receipt(receipt["id"], ROLE_HANDOVER, "接手人乙")
        assert result is None and "无权核销" in msg

    def test_redeem_delivers_only_scoped_evidence(self):
        service, receipt = self._fresh_approved_receipt()
        result, msg = service.redeem_receipt(receipt["id"], ROLE_ENGINEER, "工程师甲")
        assert result is not None
        assert "G-3102" in result["交付材料"]           # 工程师核销后拿到原件工号
        assert "G-3155" not in result["交付材料"]       # 其他病例操作人工号不在内
        assert "AUDI-0011" in result["隔离说明"]        # 同设备其他病例显式声明未交付
        assert "AUDI-0013" in result["隔离说明"]        # 跨设备病例同样不在获准范围
        used = store.find("access_receipt", receipt["id"])
        assert used["核销状态"] == "已核销"

    def test_redeem_is_one_shot(self):
        service, receipt = self._fresh_approved_receipt()
        service.redeem_receipt(receipt["id"], ROLE_ENGINEER, "工程师甲")
        again, msg = service.redeem_receipt(receipt["id"], ROLE_ENGINEER, "工程师甲")
        assert again is None and "只能使用一次" in msg

    def test_withdrawn_receipt_cannot_redeem(self):
        service = AuditService()
        revoked = store.find("access_receipt", 1)  # 种子里已撤回的 RCPT-0001
        result, msg = service.redeem_receipt(revoked["id"], ROLE_ENGINEER, "工程师甲")
        assert result is None and "已撤回" in msg

    def test_receipt_scope_does_not_leak_other_case(self):
        # RCPT 只对 AUDI-0012 生效；拿同设备 AUDI-0013 复验时该回执不可用。
        service, receipt = self._fresh_approved_receipt()
        result, _ = service.redeem_receipt(receipt["id"], ROLE_ENGINEER, "工程师甲")
        assert result["审计编号"] == "AUDI-0012"
        other = service.get_entry(13, role=ROLE_ENGINEER, user="工程师甲")
        assert "现场说明" not in other  # 另一个病例的原件仍受控

    def test_usage_log_records_role_and_material(self):
        service, receipt = self._fresh_approved_receipt()
        service.redeem_receipt(receipt["id"], ROLE_ENGINEER, "工程师甲")
        engineer_view = service.list_usage(ROLE_ENGINEER)
        assert any(row["接收角色"] == ROLE_ENGINEER and "现场说明原件" in row["使用材料"]
                   for row in engineer_view)
        handover_view = service.list_usage(ROLE_HANDOVER)
        assert all("G-3102" not in str(row) for row in handover_view)  # 接手人视角工号遮蔽


class TestHandoffAndRetry:
    def test_handoff_keeps_predecessor_review_running(self):
        service = AuditService()
        task, msg = service.handoff_review(1, "接手人乙")
        assert task["当前负责人"] == "接手人乙"
        assert task["前任工程师"] == "工程师甲"
        assert "复验仍在执行" in task["附注"]

    def test_full_retry_blocked_when_only_revoked_receipt_exists(self):
        # 种子状态：RCPT-0001 已撤回，RCPT-0002 待核销 → 完整复验必须先核销
        service = AuditService()
        result, msg = service.retry_review(1, ROLE_ENGINEER, "接手人乙", "完整复验", None)
        assert result is None
        assert "拒绝交付原证据" in msg and "已撤回" in msg

    def test_plain_trial_runs_with_allowed_words_only(self):
        service = AuditService()
        result, msg = service.retry_review(
            1, ROLE_HANDOVER, "接手人乙", "普通试算", "绝缘电阻 异常温升")
        # 接手人本身不允许复验入口
        assert result is None and "普通试算" in msg

        result, msg = service.retry_review(
            1, ROLE_ENGINEER, "接手人乙", "普通试算", "绝缘电阻 异常温升")
        assert result is not None
        assert result["试算依据"]  # 依据遮蔽症状
        assert "越界词" in result and "异常温升" in result["越界词"]
        assert "绝缘电阻" not in result["越界词"]
        assert "未使用原始现场说明" in result["证据使用"]

    def test_full_retry_after_redeem_delivers_evidence_and_finishes(self):
        service = AuditService()
        # 接手人乙持有的 RCPT-0002 已批准待核销，核销后即可完整复验
        approved = store.find("access_receipt", 2)
        service.redeem_receipt(approved["id"], ROLE_ENGINEER, "接手人乙")
        result, msg = service.retry_review(
            1, ROLE_ENGINEER, "接手人乙", "完整复验", "绝缘老化确认")
        assert result is not None
        assert "G-3102" in result["交付材料"]
        task = store.find("review_task", 1)
        assert task["复验状态"] == "复验完成"

    def test_task_detail_shows_masked_scope_and_receipt_status(self):
        detail = AuditService().get_task(1, ROLE_HANDOVER)
        assert detail["遮蔽范围"]
        assert {row["回执编号"] for row in detail["回执状态"]} == {"RCPT-0001", "RCPT-0002"}
        revoked = next(row for row in detail["回执状态"] if row["回执编号"] == "RCPT-0001")
        assert revoked["状态"] == "已撤回"
        assert "接手人视角" in detail["提示"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
