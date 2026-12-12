"""Tool thứ hai: tính mốc đổi thẻ căn cước theo năm sinh (Điều 21 Luật Căn cước 2023).

Quy tắc (cũng có trong knowledge/faq.md, mục "Đến tuổi nào thì phải đổi thẻ căn cước?"):

- Phải đổi thẻ khi đủ 14, 25, 40 và 60 tuổi.
- Thẻ cấp/đổi/cấp lại trong vòng 2 năm trước một mốc thì dùng được đến mốc kế tiếp.
- Thẻ cấp khi đã từ đủ 58 tuổi trở lên có giá trị không thời hạn.

Kết quả phụ thuộc năm hiện tại (truyền ``today`` để test), nên đây là dữ liệu thay đổi theo
thời gian mà LLM không tự tính đúng được. Tính theo năm: "năm đủ X tuổi" là năm sinh + X.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

CHECK_CARD_RENEWAL = "check_card_renewal"

MILESTONES = (14, 25, 40, 60)
GRACE_YEARS = 2
INDEFINITE_FROM_AGE = 58
MIN_BIRTH_YEAR = 1900


def _next_milestone(age: int) -> int | None:
    return next((m for m in MILESTONES if m > age), None)


def check_card_renewal(
    birth_year: int | None = None,
    issue_year: int | None = None,
    today: dt.date | None = None,
    age: int | None = None,
) -> dict[str, Any]:
    """Mốc đổi thẻ tiếp theo. Luôn có ``ok``; ``ok=False`` kèm ``reason`` khi đầu vào sai.

    Người dùng hay nói tuổi thay vì năm sinh: truyền ``age`` thì năm sinh = năm nay − tuổi.
    """
    this_year = (today or dt.date.today()).year
    if birth_year is None:
        if age is None or not 0 <= age <= 130:
            return {"ok": False, "reason": "cần birth_year hoặc age (0..130)"}
        birth_year = this_year - age
    if not MIN_BIRTH_YEAR <= birth_year <= this_year:
        return {"ok": False, "reason": f"birth_year phải nằm trong [{MIN_BIRTH_YEAR}, {this_year}]"}
    if issue_year is not None and not birth_year <= issue_year <= this_year:
        return {"ok": False, "reason": f"issue_year phải nằm trong [{birth_year}, {this_year}]"}

    age_now = this_year - birth_year
    result: dict[str, Any] = {
        "ok": True,
        "current_year": this_year,
        "birth_year": birth_year,
        "age_this_year": age_now,
        "issue_year": issue_year,
    }

    if issue_year is None:
        # Không biết năm cấp: báo mốc kế tiếp theo tuổi hiện tại, nhắc quy tắc 2 năm.
        if age_now < MILESTONES[0]:
            result.update(
                indefinite=False,
                mandatory=False,
                next_age=MILESTONES[0],
                next_year=birth_year + MILESTONES[0],
                note="Dưới 14 tuổi chưa bắt buộc làm thẻ; đủ 14 tuổi phải làm hoặc đổi thẻ.",
            )
            return result
        nxt = _next_milestone(age_now)
        if nxt is None:
            result.update(
                indefinite=True,
                next_age=None,
                next_year=None,
                note="Đã qua mốc 60 tuổi: thẻ đổi ở mốc 60 tuổi có giá trị không thời hạn.",
            )
            return result
        result.update(
            indefinite=False,
            mandatory=True,
            next_age=nxt,
            next_year=birth_year + nxt,
            note="Nếu thẻ hiện tại được cấp trong vòng 2 năm trước mốc này thì dùng được "
            "đến mốc kế tiếp; cho biết năm cấp thẻ để tính chính xác.",
        )
        return result

    age_at_issue = issue_year - birth_year
    if age_at_issue >= INDEFINITE_FROM_AGE:
        result.update(
            indefinite=True,
            next_age=None,
            next_year=None,
            note="Thẻ cấp khi đã từ đủ 58 tuổi có giá trị không thời hạn.",
        )
        return result

    nxt = _next_milestone(age_at_issue)
    grace = nxt is not None and nxt - age_at_issue <= GRACE_YEARS
    if grace:
        nxt = _next_milestone(nxt)
    if nxt is None:
        result.update(indefinite=True, next_age=None, next_year=None, note="Thẻ không thời hạn.")
        return result
    next_year = birth_year + nxt
    result.update(
        indefinite=False,
        mandatory=True,
        next_age=nxt,
        next_year=next_year,
        grace_applied=grace,
        overdue=next_year < this_year,
        note=(
            "Thẻ cấp trong vòng 2 năm trước mốc tuổi nên dùng được đến mốc kế tiếp."
            if grace
            else "Đổi thẻ vào năm đủ tuổi ghi ở next_age."
        ),
    )
    return result


def renewal_tool_schema():
    from pipecat.adapters.llm.schemas.function_schema import FunctionSchema

    return FunctionSchema(
        name=CHECK_CARD_RENEWAL,
        description=(
            "Tính năm người dùng phải đổi thẻ căn cước tiếp theo, dựa trên năm sinh và (nếu có) "
            "năm được cấp thẻ hiện tại. Dùng khi người dùng nói năm sinh hoặc tuổi của mình và "
            "hỏi khi nào phải đổi thẻ, thẻ còn hạn không."
        ),
        properties={
            "birth_year": {"type": "integer", "description": "Năm sinh, ví dụ 1999."},
            "age": {
                "type": "integer",
                "description": "Tuổi hiện tại, chỉ dùng khi người dùng nói tuổi thay vì năm sinh. "
                "Không tự đổi tuổi ra năm sinh.",
            },
            "issue_year": {
                "type": "integer",
                "description": "Năm được cấp thẻ hiện tại, nếu người dùng nói. Bỏ trống nếu "
                "không biết.",
            },
        },
        required=[],
    )


def make_renewal_handler(today: dt.date | None = None, on_result=None):
    from loguru import logger

    async def handler(params) -> None:
        args = params.arguments or {}
        def as_int(name: str) -> int | None:
            raw = args.get(name)
            return int(raw) if raw not in (None, "") else None

        try:
            birth_year, issue_year, age = as_int("birth_year"), as_int("issue_year"), as_int("age")
        except (TypeError, ValueError):
            result = {"ok": False, "reason": "birth_year/issue_year/age phải là số"}
        else:
            result = check_card_renewal(birth_year, issue_year, today=today, age=age)
        logger.info("tool={} args={} result={}", CHECK_CARD_RENEWAL, args, result)
        if on_result is not None:
            on_result({"event": "tool_result", "name": CHECK_CARD_RENEWAL, **result})
        await params.result_callback(result)

    return handler
