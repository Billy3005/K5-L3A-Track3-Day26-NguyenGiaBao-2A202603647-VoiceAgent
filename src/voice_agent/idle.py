"""Xử lý người dùng im lặng (bài nâng cao D).

Sau ``USER_IDLE_SECS`` giây im lặng kể từ khi bot nói xong, Pipecat phát sự kiện
``on_user_turn_idle``. Lần đầu bot hỏi "Bạn còn câu hỏi nào không?", lần thứ hai liên tiếp thì
chào và kết thúc phiên. Người dùng nói bất cứ điều gì thì đếm lại từ đầu.
Logic thuần Python để test offline; ``bot.py`` chỉ nối nó vào sự kiện của Pipecat.
"""

from __future__ import annotations

from dataclasses import dataclass

IDLE_PROMPT = {
    "vi": "Bạn còn câu hỏi nào về thẻ căn cước không?",
    "en": "Do you have any other questions?",
}
IDLE_GOODBYE = {
    "vi": "Mình chưa nghe thấy bạn nói gì. Cảm ơn bạn đã gọi, chào bạn nhé.",
    "en": "I haven't heard from you. Thanks for calling, goodbye.",
}


@dataclass(frozen=True)
class IdleAction:
    say: str
    end_call: bool


class IdlePolicy:
    def __init__(self, language: str = "vi", max_prompts: int = 1):
        self.language = language if language in IDLE_PROMPT else "en"
        self.max_prompts = max_prompts
        self.count = 0

    def on_idle(self) -> IdleAction:
        """Gọi mỗi lần hết thời gian chờ: nhắc ``max_prompts`` lần, sau đó chào và kết thúc."""
        self.count += 1
        if self.count <= self.max_prompts:
            return IdleAction(IDLE_PROMPT[self.language], end_call=False)
        return IdleAction(IDLE_GOODBYE[self.language], end_call=True)

    def on_user_activity(self) -> None:
        self.count = 0
