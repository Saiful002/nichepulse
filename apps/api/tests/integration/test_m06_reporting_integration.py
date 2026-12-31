"""End-to-end integration tests for SignalIntel Milestone 06 Reporting & Delivery Engine."""

from __future__ import annotations

import uuid
from pathlib import Path

from fastapi.testclient import TestClient

from app.core.config import get_settings
from app.db.base import Base
from app.db.session import get_engine, get_session_factory
from app.schemas.reporting import ExecutiveKeyFindingAI, ReportExecutiveSummaryOutput
from app.services import reporting_service
from app.services.email_service import get_email_service
from app.services.gemini_service import GeminiCallResult
from app.services.report_storage_service import create_signed_download_token
from tests.integration.test_m05_intelligence_integration import _setup_workspace_with_m04_data


class FakeM06GeminiService:
    def generate_structured(
        self, *, operation: str, schema: type, **kwargs: object
    ) -> GeminiCallResult:
        assert schema is ReportExecutiveSummaryOutput
        return GeminiCallResult(
            text="{}",
            parsed=ReportExecutiveSummaryOutput(
                headline="Weekly Competitive Intelligence Summary",
                overview="Monitored competitor activity shows active serum pricing competition.",
                key_findings=[
                    ExecutiveKeyFindingAI(
                        title="Serum Price Reduction Observed",
                        summary="A monitored competitor reduced serum pricing by 20%.",
                        supporting_insight_ids=["non-existent-hallucinated-id"],
                        importance="high",
                    )
                ],
                business_implications=["Benchmark own serum bundle value."],
                recommended_actions=["Review US serum pricing tiers."],
                limitations=["Based solely on monitored competitors."],
            ),
            input_tokens=150,
            output_tokens=110,
        )


def test_m06_full_reporting_pipeline_versioning_delivery_and_isolation(
    client: TestClient, monkeypatch, tmp_path: Path
) -> None:
    Base.metadata.create_all(bind=get_engine())
    settings = get_settings()
    monkeypatch.setattr(settings, "report_storage_root", str(tmp_path))
    monkeypatch.setattr(settings, "report_email_enabled", True)
    monkeypatch.setattr(
        "app.services.reporting_service.enqueue_report_job", lambda s, jid, oid: True
    )

    org_a, market_a, comp_a, csrf_a = _setup_workspace_with_m04_data(
        client, "m06-owner-a@example.com", "Reports Alpha"
    )
    headers_a = {"X-Organization-ID": org_a, "X-CSRF-Token": csrf_a}

    # 1. Add verified recipient & custom template
    rec_res = client.post(
        "/api/v1/reports/recipients",
        json={"email": "exec-alpha@example.com", "full_name": "Alpha Exec", "is_primary": True},
        headers=headers_a,
    )
    assert rec_res.status_code == 201
    recipient_id = rec_res.json()["recipient"]["id"]

    tpl_res = client.post(
        "/api/v1/reports/templates",
        json={"template_name": "Board Brief", "template_type": "custom", "description": "Weekly"},
        headers=headers_a,
    )
    assert tpl_res.status_code == 201
    tpl_id = tpl_res.json()["template"]["id"]
    upd_tpl = client.patch(
        f"/api/v1/reports/templates/{tpl_id}",
        json={"description": "Updated Board Brief"},
        headers=headers_a,
    )
    assert upd_tpl.status_code == 200
    assert upd_tpl.json()["template"]["version"] == 2

    # 2. Create report (202 Accepted) and execute job synchronously
    create_res = client.post(
        "/api/v1/reports",
        json={
            "report_title": "Weekly Alpha Skincare Brief",
            "report_type": "weekly_market",
            "market_id": market_a,
            "template_id": tpl_id,
            "competitor_ids": [comp_a],
            "period": {"preset": "previous_7_days"},
            "deliver_to_recipient_ids": [recipient_id],
        },
        headers=headers_a,
    )
    assert create_res.status_code == 202
    report_id = create_res.json()["report"]["id"]
    job_id = create_res.json()["job"]["id"]

    email_svc = get_email_service(settings)
    before_emails = len(email_svc.outbox)
    db = get_session_factory()()
    try:
        completed_job = reporting_service.execute_report_generation_job(
            db,
            job_id=uuid.UUID(job_id),
            settings=settings,
            gemini=FakeM06GeminiService(),
            email_service=email_svc,
        )
        assert completed_job.status == "completed"
    finally:
        db.close()

    assert len(email_svc.outbox) == before_emails + 1
    assert email_svc.outbox[-1].to_email == "exec-alpha@example.com"
    assert len(email_svc.outbox[-1].attachment_names) == 1

    # 3. Verify Preview HTML, Authenticated PDF Download & Signed Download Token
    prev_res = client.get(f"/api/v1/reports/{report_id}/preview", headers=headers_a)
    assert prev_res.status_code == 200
    assert "Weekly Alpha Skincare Brief" in prev_res.text

    dl_res = client.get(f"/api/v1/reports/{report_id}/download", headers=headers_a)
    assert dl_res.status_code == 200
    assert dl_res.headers["content-type"] == "application/pdf"
    assert dl_res.content.startswith(b"%PDF-")

    signed_token, _ = create_signed_download_token(
        settings=settings, organization_id=uuid.UUID(org_a), report_id=uuid.UUID(report_id)
    )
    signed_res = client.get(f"/api/v1/reports/{report_id}/signed-download?token={signed_token}")
    assert signed_res.status_code == 200
    assert signed_res.content.startswith(b"%PDF-")

    # 4. Regenerate report -> creates v2 while preserving v1
    regen_res = client.post(
        f"/api/v1/reports/{report_id}/regenerate",
        json={"reason": "Fresh data regeneration"},
        headers=headers_a,
    )
    assert regen_res.status_code == 202
    assert regen_res.json()["report"]["version_number"] == 2
    vers = client.get(f"/api/v1/reports/{report_id}/versions", headers=headers_a).json()["versions"]
    assert len(vers) == 2

    # 5. Schedules & Analytics
    sch_res = client.post(
        "/api/v1/reports/schedules",
        json={
            "schedule_name": "Monday Market Pulse",
            "report_type": "weekly_market",
            "schedule_frequency": "weekly",
            "timezone": "America/New_York",
            "recipient_ids": [recipient_id],
        },
        headers=headers_a,
    )
    assert sch_res.status_code == 201
    sched_id = sch_res.json()["schedule"]["id"]
    assert (
        client.post(f"/api/v1/reports/schedules/{sched_id}/pause", headers=headers_a).status_code
        == 200
    )
    assert (
        client.post(f"/api/v1/reports/schedules/{sched_id}/resume", headers=headers_a).status_code
        == 200
    )

    assert client.get("/api/v1/reports/deliveries", headers=headers_a).status_code == 200
    assert client.get("/api/v1/reports/analytics/overview", headers=headers_a).status_code == 200
    assert client.get("/api/v1/reports/analytics/delivery", headers=headers_a).status_code == 200
    assert client.get("/api/v1/reports/analytics/schedules", headers=headers_a).status_code == 200

    # 6. Cross-tenant isolation (Org B cannot read, preview, or download Org A's report)
    client.cookies.clear()
    org_b, _, _, csrf_b = _setup_workspace_with_m04_data(
        client, "m06-owner-b@example.com", "Reports Beta"
    )
    headers_b = {"X-Organization-ID": org_b, "X-CSRF-Token": csrf_b}
    assert client.get(f"/api/v1/reports/{report_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/reports/{report_id}/preview", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/reports/{report_id}/download", headers=headers_b).status_code == 404
