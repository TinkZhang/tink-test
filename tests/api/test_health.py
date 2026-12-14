from __future__ import annotations

import pytest
from pytest_bdd import given, scenario, then, when

from api import TinkApi

TEST_LOG_DATE = "2099-01-15"


@scenario("api/health.feature", "Update exercise settings, log exercise and diet failure, and clean up")
def test_health_settings_exercise_and_diet_crud() -> None:
    pass


@pytest.fixture
def cleanup_health(tink_api: TinkApi):
    state: dict = {"restore_settings": None, "exercise_dates": [], "diet_dates": []}
    yield state
    for d in reversed(state["exercise_dates"]):
        tink_api.delete(f"/health/exercise/logs/{d}")
    for d in reversed(state["diet_dates"]):
        tink_api.delete(f"/health/diet/logs/{d}")
    if state["restore_settings"] is not None:
        tink_api.put("/health/exercise/settings", state["restore_settings"])


@given("the Tink dev health API is reachable")
def dev_health_api_is_reachable(tink_api: TinkApi, cleanup_health: dict) -> None:
    response = tink_api.get("/health/summary")
    tink_api.assert_status(response, 200)
    payload = tink_api.json(response)
    settings = payload.get("settings") or {}
    cleanup_health["restore_settings"] = {
        "weekdays": settings.get("weekdays", [1, 3, 5]),
        "phase": settings.get("phase", "adaptation"),
    }


@when("I update health exercise settings to weekdays 1,3,5 and phase progression")
def update_exercise_settings(tink_api: TinkApi) -> None:
    response = tink_api.put(
        "/health/exercise/settings",
        {"weekdays": [1, 3, 5], "phase": "progression"},
    )
    tink_api.assert_status(response, 200)


@then("the health summary reflects weekdays 1,3,5 and phase progression")
def verify_exercise_settings(tink_api: TinkApi) -> None:
    response = tink_api.get("/health/summary")
    tink_api.assert_status(response, 200)
    settings = tink_api.json(response)["settings"]
    assert settings["weekdays"] == [1, 3, 5]
    assert settings["phase"] == "progression"


@when("I mark an exercise log completed for a test date")
def upsert_exercise_log(tink_api: TinkApi, cleanup_health: dict) -> None:
    response = tink_api.put(
        f"/health/exercise/logs/{TEST_LOG_DATE}",
        {"phase": "progression", "rounds": 4},
    )
    tink_api.assert_status(response, 200)
    cleanup_health["exercise_dates"].append(TEST_LOG_DATE)


@then("the health summary includes that exercise log")
def summary_includes_exercise_log(tink_api: TinkApi) -> None:
    response = tink_api.get("/health/summary", params={"year": 2099})
    tink_api.assert_status(response, 200)
    logs = tink_api.json(response)["exercise_logs"]
    assert any(row["date"] == TEST_LOG_DATE and row["rounds"] == 4 for row in logs)


@when("I delete the test exercise log")
def delete_exercise_log(tink_api: TinkApi, cleanup_health: dict) -> None:
    response = tink_api.delete(f"/health/exercise/logs/{TEST_LOG_DATE}")
    tink_api.assert_status(response, 204)
    if TEST_LOG_DATE in cleanup_health["exercise_dates"]:
        cleanup_health["exercise_dates"].remove(TEST_LOG_DATE)


@then("the health summary no longer includes that exercise log")
def summary_excludes_exercise_log(tink_api: TinkApi) -> None:
    response = tink_api.get("/health/summary", params={"year": 2099})
    tink_api.assert_status(response, 200)
    logs = tink_api.json(response)["exercise_logs"]
    assert all(row["date"] != TEST_LOG_DATE for row in logs)


@when("I mark an unhealthy diet failure for a test date")
def upsert_diet_log(tink_api: TinkApi, cleanup_health: dict) -> None:
    response = tink_api.put(
        f"/health/diet/logs/{TEST_LOG_DATE}",
        {"tags": ["饮料", "夜宵"]},
    )
    tink_api.assert_status(response, 200)
    cleanup_health["diet_dates"].append(TEST_LOG_DATE)


@then("the health summary includes that unhealthy diet log")
def summary_includes_diet_log(tink_api: TinkApi) -> None:
    response = tink_api.get("/health/summary", params={"year": 2099})
    tink_api.assert_status(response, 200)
    logs = tink_api.json(response)["diet_logs"]
    assert any(row["date"] == TEST_LOG_DATE and row["status"] == "failed" for row in logs)


@when("I delete the test unhealthy diet log")
def delete_diet_log(tink_api: TinkApi, cleanup_health: dict) -> None:
    response = tink_api.delete(f"/health/diet/logs/{TEST_LOG_DATE}")
    tink_api.assert_status(response, 204)
    if TEST_LOG_DATE in cleanup_health["diet_dates"]:
        cleanup_health["diet_dates"].remove(TEST_LOG_DATE)


@then("the health summary no longer includes that unhealthy diet log")
def summary_excludes_diet_log(tink_api: TinkApi) -> None:
    response = tink_api.get("/health/summary", params={"year": 2099})
    tink_api.assert_status(response, 200)
    logs = tink_api.json(response)["diet_logs"]
    assert all(row["date"] != TEST_LOG_DATE for row in logs)
