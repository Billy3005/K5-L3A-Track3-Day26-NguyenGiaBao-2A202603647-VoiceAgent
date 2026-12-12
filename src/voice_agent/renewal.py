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
import re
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

    # Chỉ biết năm nên tuổi lúc cấp là (issue_year - birth_year) nếu cấp sau sinh nhật, hoặc kém
    # 1 nếu cấp trước sinh nhật. Hai khả năng có thể cho kết quả khác nhau ở ranh giới.
    after = _from_issue_age(issue_year - birth_year, birth_year, this_year)
    before = _from_issue_age(issue_year - birth_year - 1, birth_year, this_year)
    result.update(after)
    if (before["indefinite"], before["next_age"]) != (after["indefinite"], after["next_age"]):
        result["depends_on_birthday"] = True
        result["if_issued_after_birthday"] = after
        result["if_issued_before_birthday"] = before
        result["answer_hint"] = (
            f"Nếu thẻ cấp sau sinh nhật năm {issue_year}: {_describe(after)}. "
            f"Nếu thẻ cấp trước sinh nhật năm {issue_year}: {_describe(before)}."
        )
        result["note"] = "Chỉ biết năm nên chưa chắc chắn: đọc đúng answer_hint, cả hai trường hợp."
    return result


def _describe(r: dict[str, Any]) -> str:
    if r["indefinite"]:
        return "thẻ có giá trị không thời hạn"
    return f"phải đổi thẻ khi đủ {r['next_age']} tuổi, tức năm {r['next_year']}"


def _from_issue_age(age_at_issue: int, birth_year: int, this_year: int) -> dict[str, Any]:
    if age_at_issue >= INDEFINITE_FROM_AGE:
        return {
            "indefinite": True,
            "next_age": None,
            "next_year": None,
            "note": "Thẻ cấp khi đã từ đủ 58 tuổi có giá trị không thời hạn.",
        }
    nxt = _next_milestone(age_at_issue)
    grace = nxt is not None and nxt - age_at_issue <= GRACE_YEARS
    if grace:
        nxt = _next_milestone(nxt)
    if nxt is None:
        return {"indefinite": True, "next_age": None, "next_year": None,
                "note": "Thẻ không thời hạn."}
    next_year = birth_year + nxt
    return {
        "indefinite": False,
        "mandatory": True,
        "next_age": nxt,
        "next_year": next_year,
        "grace_applied": grace,
        "overdue": next_year < this_year,
        "note": (
            "Thẻ cấp trong vòng 2 năm trước mốc tuổi nên dùng được đến mốc kế tiếp."
            if grace
            else "Đổi thẻ vào năm đủ tuổi ghi ở next_age."
        ),
    }


_BIRTH = re.compile(r"sinh năm (\d{4})")
_ISSUE = (
    re.compile(r"(?:cấp|làm|đổi)(?: thẻ)?(?: vào)? năm (\d{4})"),
    re.compile(r"năm (\d{4}),? (?:vừa |mới |đã )?(?:được )?(?:làm|cấp|đổi)"),
)
_AGE = re.compile(r"(\d{1,3}) tuổi")
_INTENT = re.compile(r"đổi thẻ|hết hạn|còn hạn|dùng đến|dùng tới")


def extract_renewal_args(text: str) -> dict[str, int] | None:
    """Lấy birth_year / age / issue_year từ câu STT nếu đó là câu hỏi đổi thẻ có kèm số.

    STT ghi số bằng chữ số ("sinh năm 1999", "38 tuổi"). Chỉ trả về khi câu có ý hỏi đổi thẻ /
    hạn thẻ và có năm sinh hoặc tuổi; còn lại trả None để LLM tự quyết.
    """
    low = text.lower()
    if not _INTENT.search(low):
        return None
    args: dict[str, int] = {}
    if m := _BIRTH.search(low):
        args["birth_year"] = int(m.group(1))
    elif m := _AGE.search(low):
        args["age"] = int(m.group(1))
    else:
        return None
    for pattern in _ISSUE:
        if m := pattern.search(low):
            args["issue_year"] = int(m.group(1))
            break
    return args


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
