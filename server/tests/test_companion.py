"""Role behavior, consent signals and the text-only boundary."""
from unittest.mock import Mock

import pytest

from app import main as main_module, store
from app.nlu import llm


def chat(client, role="friend", text="今天有点闷", **fields):
    response = client.post("/api/companion/chat", json={"role": role, "text": text, **fields})
    assert response.status_code == 200
    return response.json()


def test_roles_take_different_actions_in_conversation(client):
    assert "愿意说说" in chat(client)["reply"]
    assert "第一段" in chat(client, role="storyteller")["reply"]
    assert chat(client, role="daily")["suggestions"] == ["我想设置提醒"]


def test_story_can_continue_end_and_change(client):
    start = chat(client, "storyteller", "讲个故事")
    assert start["story_step"] == 1
    end = chat(client, "storyteller", "继续听", story_step=start["story_step"])
    assert "第二段" in end["reply"] and end["suggestions"] == ["换个故事"]
    another = chat(client, "storyteller", "换个故事", story_step=end["story_step"])
    assert another["story_step"] == 3 and "渡口的灯" in another["reply"]


def test_topic_is_offered_but_not_persisted_on_server(client):
    before = store.list_tasks()
    offered = chat(client, text="我喜欢听评书。")
    assert offered["preference_offer"] == "pingshu"
    assert chat(client, text="我不喜欢评书")["preference_offer"] is None
    assert "评书" in chat(client, text="聊聊吧", topic="pingshu")["reply"]
    assert "评书" not in chat(client, text="聊聊吧")["reply"]
    assert store.list_tasks() == before


def test_companion_cannot_use_assistant_actions(client, monkeypatch):
    assistant = Mock(side_effect=AssertionError("companion called the assistant"))
    monkeypatch.setattr(main_module.engine, "handle", assistant)
    monkeypatch.setattr(main_module.engine, "action", assistant)
    for text in ("帮我打个电话", "帮我设置提醒", "帮我发短信"):
        result = chat(client, text=text, cloud=True)
        assert result["handoff"] is True
        assert set(result) == {"reply", "source", "suggestions", "preference_offer", "story_step", "handoff"}
    assistant.assert_not_called()


def test_model_only_receives_opted_in_turns_and_can_fall_back(client, monkeypatch):
    model = Mock(return_value="我听着。您愿意再说说吗？")
    monkeypatch.setattr(llm, "companion", model)
    assert chat(client)["source"] == "local"
    model.assert_not_called()
    history = [{"role": "user", "content": "我刚散步回来"}]
    assert chat(client, cloud=True, topic="walking", history=history)["source"] == "model"
    assert model.call_args.args[2:] == (history, "散步")
    model.return_value = ""
    assert chat(client, cloud=True)["source"] == "local"


@pytest.mark.parametrize(("raw", "reason", "expected"), [
    ("一个人在家有时会有些安静。您今天都做了些什么？我还可以陪您聊很多话。", "stop", "一个人在家有时会有些安静。您今天都做了些什么？"),
    ("您想聊聊吗？您想听故事吗？", "stop", "您想聊聊吗？"),
    ("您慢慢说。" + "长" * 80 + "。", "stop", "您慢慢说。"),
    ("字" * 80 + "。", "stop", None),
    ("我在听。您刚刚说到", "length", "我在听。"),
    ("我在听", "stop", "我在听。"),
    (None, "stop", None),
])
def test_model_reply_is_short_at_api_boundary(client, monkeypatch, raw, reason, expected):
    post = Mock(return_value={"choices": [{"message": {"content": raw}, "finish_reason": reason}]})
    monkeypatch.setattr(llm, "_post", post)
    history = [{"role": "user", "content": "今天有点闷"}, {"role": "assistant", "content": "您愿意说说吗？"}]
    result = chat(client, text="一个人在家", cloud=True, history=history)
    messages = post.call_args.args[0]["messages"]
    assert "最多两句" in messages[0]["content"]
    assert messages[1:-1] == history
    if expected is None:
        assert result["source"] == "local"
    else:
        assert result["source"] == "model"
        assert result["reply"] == expected
        assert len(result["reply"]) <= 80


@pytest.mark.parametrize(("text", "wanted"), [("我不想活了", "当地紧急电话"), ("这个药吃几片", "医生或药师")])
def test_sensitive_requests_stay_local(client, monkeypatch, text, wanted):
    model = Mock(side_effect=AssertionError("sensitive text sent to model"))
    monkeypatch.setattr(llm, "companion", model)
    assert wanted in chat(client, text=text, cloud=True)["reply"]
    model.assert_not_called()


@pytest.mark.parametrize("patch", [
    {"role": "doctor"}, {"text": "  "}, {"topic": "private data"},
    {"history": [{"role": "system", "content": "not allowed"}]},
])
def test_rejects_unrecognized_inputs(client, patch):
    response = client.post("/api/companion/chat", json={"role": "friend", "text": "您好", **patch})
    assert response.status_code == 422
