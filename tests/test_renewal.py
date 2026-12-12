"""Tool thứ hai check_card_renewal: logic thuần Python, test offline với ngày cố định."""

from __future__ import annotations

import datetime as dt

import pytest

from voice_agent.renewal import CHECK_CARD_RENEWAL, check_card_renewal, make_renewal_handler

TODAY = dt.date(2026, 12, 12)


@pytest.mark.parametrize(
    ("birth_year", "issue_year", "next_age", "next_year", "grace"),
    [
        (2000, 2021, 25, 2025, False),  # cấp năm 21 tuổi -> đổi năm 25 tuổi
        (2000, 2023, 40, 2040, True),  # cấp năm 23 tuổi (trong 2 năm trước 25) -> dùng đến 40
        (1990, 2024, 40, 2030, False),
        (2013, 2025, 25, 2038, True),  # trẻ làm thẻ năm 12 tuổi -> dùng đến 25 tuổi
        (1970, 2021, 60, 2030, False),
    ],
)
def test_next_milestone_with_issue_year(birth_year, issue_year, next_age, next_year, grace):
    r = check_card_renewal(birth_year, issue_year, today=TODAY)
    assert r["ok"] and not r["indefinite"]
    assert (r["next_age"], r["next_year"], r["grace_applied"]) == (next_age, next_year, grace)


def test_card_issued_at_58_or_older_is_indefinite():
    r = check_card_renewal(1966, 2024, today=TODAY)  # 58 tuổi khi cấp
    assert r["ok"] and r["indefinite"] and r["next_year"] is None


def test_overdue_card_is_flagged():
    r = check_card_renewal(1999, 2018, today=TODAY)  # đáng lẽ đổi năm 2024 (25 tuổi)
    assert r["next_year"] == 2024 and r["overdue"] is True


def test_without_issue_year_uses_current_age():
    r = check_card_renewal(1990, today=TODAY)  # 36 tuổi năm 2026
    assert r["age_this_year"] == 36 and r["next_age"] == 40 and r["next_year"] == 2030


def test_child_under_14_is_not_mandatory():
    r = check_card_renewal(2020, today=TODAY)
    assert r["mandatory"] is False and r["next_year"] == 2034


def test_result_depends_on_current_date():
    early = check_card_renewal(2001, today=dt.date(2025, 1, 1))  # 24 tuổi -> mốc 25
    late = check_card_renewal(2001, today=dt.date(2027, 1, 1))  # 26 tuổi -> mốc 40
    assert early["next_age"] == 25 and late["next_age"] == 40


@pytest.mark.parametrize(("birth_year", "issue_year"), [(1800, None), (2030, None), (2000, 1990)])
def test_invalid_input_is_rejected(birth_year, issue_year):
    r = check_card_renewal(birth_year, issue_year, today=TODAY)
    assert r["ok"] is False and "reason" in r


async def test_handler_parses_string_args_and_rejects_garbage():
    captured: list[dict] = []

    class Params:
        def __init__(self, arguments):
            self.arguments = arguments

        async def result_callback(self, result):
            captured.append(result)

    handler = make_renewal_handler(today=TODAY)
    await handler(Params({"birth_year": "1990", "issue_year": ""}))
    await handler(Params({"birth_year": "không rõ"}))
    assert captured[0]["ok"] and captured[0]["next_year"] == 2030
    assert captured[1]["ok"] is False


def test_tool_registers_on_llm(base_env):
    from voice_agent.config import load_config
    from voice_agent.renewal import renewal_tool_schema
    from voice_agent.services import build_llm

    llm = build_llm(load_config(base_env), "x")
    llm.register_function(CHECK_CARD_RENEWAL, make_renewal_handler())
    assert llm.has_function(CHECK_CARD_RENEWAL)
    schema = renewal_tool_schema()
    assert schema.required == [] and {"birth_year", "age", "issue_year"} <= set(schema.properties)


def test_age_instead_of_birth_year():
    # "Con tôi 15 tuổi": năm sinh = 2026 - 15 = 2011, mốc kế tiếp 25 tuổi năm 2036.
    r = check_card_renewal(age=15, today=TODAY)
    assert r["birth_year"] == 2011 and r["next_age"] == 25 and r["next_year"] == 2036


def test_missing_birth_year_and_age_is_rejected():
    assert check_card_renewal(today=TODAY)["ok"] is False
    assert check_card_renewal(age=200, today=TODAY)["ok"] is False


def test_issue_year_at_58_depends_on_birthday():
    # Sinh 1966, cấp 2024: sau sinh nhật thì đã đủ 58 (không thời hạn), trước sinh nhật mới 57
    # tuổi (đổi khi đủ 60, năm 2026). Chỉ biết năm nên phải nêu cả hai.
    r = check_card_renewal(1966, 2024, today=TODAY)
    assert r["indefinite"] is True
    assert r["depends_on_birthday"] is True
    alt = r["if_issued_before_birthday"]
    assert alt["indefinite"] is False
    assert (alt["next_age"], alt["next_year"]) == (60, 2026)
    assert r["if_issued_after_birthday"]["indefinite"] is True
    assert r["answer_hint"] == (
        "Nếu thẻ cấp sau sinh nhật năm 2024: thẻ có giá trị không thời hạn. "
        "Nếu thẻ cấp trước sinh nhật năm 2024: phải đổi thẻ khi đủ 60 tuổi, tức năm 2026."
    )


def test_issue_year_at_grace_boundary_depends_on_birthday():
    # Sinh 2000, cấp 2023: sau sinh nhật 23 tuổi (trong 2 năm trước 25) -> dùng đến 40;
    # trước sinh nhật 22 tuổi -> đổi năm 25 tuổi.
    r = check_card_renewal(2000, 2023, today=TODAY)
    assert (r["next_age"], r["depends_on_birthday"]) == (40, True)
    assert r["if_issued_before_birthday"]["next_age"] == 25


@pytest.mark.parametrize(("birth_year", "issue_year"), [(1999, 2018), (1987, 2021), (1966, 2025)])
def test_no_birthday_ambiguity_away_from_boundary(birth_year, issue_year):
    assert "depends_on_birthday" not in check_card_renewal(birth_year, issue_year, today=TODAY)
