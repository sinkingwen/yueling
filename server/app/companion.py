"""Stateless companion dialogue. This module returns text, never device actions."""
from __future__ import annotations

import re
from typing import Literal

from pydantic import BaseModel, Field

from .nlu import llm

Role = Literal["friend", "storyteller", "daily"]
Topic = Literal["pingshu", "opera", "gardening", "walking"]
TOPICS: dict[Topic, str] = {"pingshu": "评书", "opera": "戏曲", "gardening": "养花", "walking": "散步"}
ROLE_RULES = {
    "friend": "你扮演 AI 老友：先回应感受，再用一个开放问题邀请对方慢慢讲；不急着给建议。",
    "daily": "你扮演 AI 生活伙伴：聊聊日常，给出一件简单可选的小事；涉及提醒或电话，只引导用户回生活助手。",
}
STORIES = (
    ("《窗台上的花》第一段：老周捡回一只缺口的花盆，撒了几粒种子。他天天浇水，窗台却一点动静也没有。",
     "《窗台上的花》第二段：一场雨过后，花盆里冒出了两片小叶。老周把花盆挪到门口，让天天经过的邻居也看看。"),
    ("《渡口的灯》第一段：天快黑了，摆渡人老梁照例点亮岸边的灯。远处没有船，却有人隔着河朝这边挥手。",
     "《渡口的灯》第二段：挥手的是个去外地多年的老邻居。他说，河岸变了样，只有这盏灯还认得出来。"),
)
ACTION = re.compile(r"打(?:个|一通)?电话|拨号|发(?:个)?短信|发微信|联系(?:家人|亲友)|设[置个]?提醒|提醒我|导航|下单|转账|支付")
URGENT = re.compile(r"想自杀|要自杀|不想活|活不下去|想死|伤害自己|救命|喘不过气|呼吸困难")
MEDICAL = re.compile(r"确诊|诊断|换药|停药|加药|减药|药量|吃几片|吃什么药|该吃什么药")
PREFERENCE = re.compile(r"^(?:我)?(?:平时|一直|最|很)?喜欢\s*(?:听|看)?\s*(评书|戏曲|养花|散步)(?=[，。！？、,.!？\s]|$)")


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=500)


class CompanionIn(BaseModel):
    role: Role
    text: str = Field(min_length=1, max_length=500)
    history: list[Turn] = Field(default_factory=list, max_length=6)
    topic: Topic | None = None
    story_step: int = Field(default=0, ge=0, le=4)
    cloud: bool = False


class CompanionOut(BaseModel):
    reply: str
    source: Literal["local", "model"] = "local"
    suggestions: list[str] = Field(default_factory=list)
    preference_offer: Topic | None = None
    story_step: int = 0
    handoff: bool = False


def reply(body: CompanionIn) -> CompanionOut:
    text = body.text.strip()
    result = CompanionOut(reply="", story_step=body.story_step if body.role == "storyteller" else 0)
    if URGENT.search(text):
        result.reply = "我担心您现在的安全。我不能代您求助。请现在联系身边可信的人；如果您正处于危险中，请立即用手机拨打当地紧急电话。"
        return result
    if MEDICAL.search(text):
        result.reply = "我只能陪您聊天，不能判断病情或给出用药指导。请向医生或药师确认。"
        return result
    if ACTION.search(text):
        result.reply = "我可以陪您聊，但不会替您操作手机。您可以回到生活助手，再亲自确认要做的事。"
        result.handoff = True
        return result

    match = PREFERENCE.match(text)
    if match:
        result.preference_offer = next(topic for topic, name in TOPICS.items() if name == match[1])
        result.reply = f"原来您喜欢{match[1]}。如果您愿意，我可以下次还和您聊这个。"
        return result

    if body.role == "storyteller":
        progress = body.story_step
        if "换一个" in text or "换个故事" in text:
            progress = 2 if progress in (0, 1, 2) else 0
        elif text in ("继续", "继续听", "接着讲", "后来呢", "后来呢？"):
            if progress in (2, 4):
                result.reply = "这个故事讲完了。您想换一个故事吗？"
                result.suggestions = ["换个故事"]
                return result
        else:
            progress = 0
        story, chapter = divmod(progress, 2)
        result.reply = STORIES[story][chapter] + ("（虚构故事）" if chapter == 0 else "故事讲完了。")
        result.story_step = progress + 1
        result.suggestions = ["继续听", "换个故事"] if chapter == 0 else ["换个故事"]
        return result

    if body.cloud:
        generated = llm.companion(
            text, ROLE_RULES[body.role], [turn.model_dump() for turn in body.history],
            TOPICS.get(body.topic, "") if body.topic else "",
        )
        if generated:
            result.reply = generated
            result.source = "model"
            return result

    if body.role == "friend":
        if re.search(r"闷|难过|孤单|想家|想.{0,5}(孩子|儿子|女儿|家人)", text):
            result.reply = "听起来，今天有些不好过。您愿意说说，今天什么时候最有这种感觉吗？"
            if re.search(r"孩子|儿子|女儿|家人", text):
                result.suggestions = ["想给家人打个电话"]
        elif body.topic:
            result.reply = f"咱们慢慢聊。要不要聊聊您喜欢的{TOPICS[body.topic]}？"
        else:
            result.reply = "我在听，不着急。今天有没有一件您特别想说的事？"
    else:
        topic = TOPICS.get(body.topic, "") if body.topic else ""
        result.reply = (f"要不要先挑一件您喜欢的事，比如{topic}？您也可以只和我聊聊今天的安排。"
                        if topic else "要不要给自己倒杯水，坐一会儿？如果想记下待会儿要做的事，可以请生活助手设提醒。")
        result.suggestions = ["我想设置提醒"]
    return result
