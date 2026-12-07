"""匿名用户测试记录的校验与汇总。"""
from __future__ import annotations


def _record(participant: str, task: str, outcome: str, **values):
    return {
        "participant_id": participant,
        "age_band": "65-74",
        "modality": "voice",
        "task_id": task,
        "task_label": f"任务{task}",
        "outcome": outcome,
        "duration_seconds": 60,
        "error_count": 0,
        "prompt_count": 0,
        "voice_attempted": True,
        "voice_first_try": True,
        "ease_score": 4,
        "consent": True,
        **values,
    }


def test_usability_analyze_reports_completion_time_voice_and_groups(client):
    response = client.post("/api/usability/analyze", json={
        "name": "第一轮形成性测试",
        "records": [
            _record("P01", "reminder", "independent", duration_seconds=40,
                    parameter_check_required=True, parameter_repeated_correctly=True),
            _record("P01", "weather", "assisted", duration_seconds=80,
                    parameter_check_required=True, parameter_repeated_correctly=False),
            _record("P02", "reminder", "failed", modality="touch", voice_attempted=False,
                    voice_first_try=None, ease_score=3, error_count=2, duration_seconds=100,
                    unauthorized_external_action=True),
            _record("P02", "weather", "independent", modality="touch", voice_attempted=False,
                    voice_first_try=None, ease_score=3, duration_seconds=60),
        ],
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["study"]["stored"] is False
    assert data["summary"]["participants"] == 2
    assert data["summary"]["attempts"] == 4
    assert data["summary"]["independent_completion_rate"] == 0.5
    assert data["summary"]["total_completion_rate"] == 0.75
    assert data["summary"]["median_duration_seconds"] == 70.0
    assert data["summary"]["voice_first_try_rate"] == 1.0
    assert data["summary"]["parameter_repeat_accuracy"] == 0.5
    assert data["summary"]["unauthorized_external_actions"] == 1
    assert data["summary"]["mean_ease_score"] == 3.5
    assert data["tasks"]["reminder"]["total_completion_rate"] == 0.5
    assert data["modalities"]["touch"]["participants"] == 1
    assert "少于5人" in "".join(data["warnings"])
    assert "# 悦龄用户可用性测试汇总" in data["report_markdown"]


def test_usability_rejects_personal_identifier_missing_consent_and_duplicates(client):
    personal = _record("张阿姨", "reminder", "independent")
    response = client.post("/api/usability/analyze", json={"records": [personal]})
    assert response.status_code == 422
    assert "匿名编号" in response.json()["detail"]

    no_consent = _record("P01", "reminder", "independent", consent=False)
    response = client.post("/api/usability/analyze", json={"records": [no_consent]})
    assert response.status_code == 422
    assert "知情同意" in response.json()["detail"]

    duplicate = _record("P01", "reminder", "independent")
    response = client.post("/api/usability/analyze", json={"records": [duplicate, duplicate]})
    assert response.status_code == 422
    assert "重复" in response.json()["detail"]
