"""正式语料评测接口与指标计算。"""
from __future__ import annotations


def test_evaluation_reports_accuracy_confusion_and_slot_f1(client):
    response = client.post("/api/evaluation/run", json={
        "name": "独立测试小样本",
        "dataset_type": "independent",
        "cases": [
            {
                "id": "case_001", "group": "通讯", "text": "给妈妈打个电话",
                "expected_intent": "call", "expected_risk": "confirm",
                "expected_missing": [], "expected_slots": {"contact.name": "妈妈"},
            },
            {
                "id": "case_002", "group": "口语", "text": "今天心情不错",
                "expected_intent": "greeting", "expected_risk": "auto",
                "expected_missing": [],
            },
        ],
    })
    assert response.status_code == 200, response.text
    data = response.json()
    assert data["dataset"]["stored"] is False
    assert data["summary"]["cases"] == 2
    assert data["summary"]["intent_accuracy"] == 0.5
    assert data["summary"]["slot_f1"] == 1.0
    assert data["summary"]["confusions"] == [
        {"expected": "greeting", "actual": "unknown", "count": 1}
    ]
    assert data["cases"][0]["passed"] is True
    assert data["cases"][1]["failed_checks"] == ["intent"]
    assert "少于100条" in "".join(data["warnings"])
    assert "# 悦龄意图与槽位评测报告" in data["report_markdown"]


def test_evaluation_rejects_duplicate_ids_and_unknown_intent(client):
    duplicate = {
        "id": "same", "group": "测试", "text": "你好", "expected_intent": "greeting"
    }
    response = client.post("/api/evaluation/run", json={
        "cases": [duplicate, {**duplicate, "text": "您好"}],
    })
    assert response.status_code == 422
    assert "id 重复" in response.json()["detail"]

    response = client.post("/api/evaluation/run", json={
        "cases": [{"id": "x", "group": "测试", "text": "你好", "expected_intent": "made_up"}],
    })
    assert response.status_code == 422
    assert "未知意图" in response.json()["detail"]


def test_seed_corpus_endpoint_is_explicitly_regression_only(client):
    response = client.get("/api/evaluation/seed")
    assert response.status_code == 200
    data = response.json()
    assert data["dataset_type"] == "seed"
    assert len(data["cases"]) == 48
    assert data["cases"][0]["id"]
