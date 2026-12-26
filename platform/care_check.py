"""Run after rides-up. Creates synthetic ride history and a sample support case."""

from dispatch_check import driver_account, exercise, send
from rides_check import account, call


def main() -> None:
    rider = account()
    driver = call("/identity/login", 200, driver_account())["access"]
    try:
        exercise(driver, rider)
    finally:
        send(driver, None)
    rides = call("/trips", 200, token=rider)
    trip = next(row["trip_id"] for row in rides if row["status"] == "COMPLETED")
    other = next(row["trip_id"] for row in rides if row["status"] != "COMPLETED")
    path = f"/trips/{trip}/"
    review = {"stars": 4, "comment": "Good ride"}
    case = {"category": "FARE", "message": "Synthetic test: please check the fare."}
    for action, data in (("review", review), ("support", case)):
        call(path + action, 401, data)
        call(path + action, 404, data, driver)
        call(path + action, 404, data, account())
        call(f"/trips/{other}/{action}", 409, data, rider)
        call(path + action, 201, data, rider)
        call(path + action, 200, data, rider)
    for stars in (0, 6, True, "4"):
        call(path + "review", 400, {"stars": stars}, rider)
    call(path + "review", 409, {"stars": 1}, rider)
    call(path + "support", 400, {**case, "message": "  "}, rider)
    call(path + "support", 409, {**case, "message": "Changed"}, rider)
    saved = next(row for row in call("/trips", 200, token=rider) if row["trip_id"] == trip)
    if saved["review"] != review or saved["support"] != {**case, "reply": "", "resolved_at": None}:
        raise RuntimeError("Unexpected review or support record")
    print("Rider-only reviews and cases, input validation, replay and history passed.")


if __name__ == "__main__":
    main()
