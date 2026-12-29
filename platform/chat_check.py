"""Check live chat isolation, replay and message cleanup during reassignment."""

from uuid import uuid4

from dispatch_check import POINT, ROUTE, db, driver_account, send
from offers_check import wait_offer
from rides_check import account, call


def main() -> None:
    rider = account()
    first, second = [call("/identity/login", 200, driver_account())["access"] for _ in range(2)]
    try:
        send(first, POINT)
        key = call("/trips", 202, ROUTE, rider, uuid4().hex)["trip_id"]
        path = f"/trips/{key}/"
        chat = path + "messages"
        wait_offer(first, key)
        call(chat, 401)
        call(chat, 404, token=first)
        old = call(path + "accept", 200, {}, first)["chat_match"]
        call(chat, 404, token=second, match=old)
        call(chat, 400, {"text": " "}, first, uuid4().hex, old)
        call(chat, 400, {"text": "X" * 501}, rider, uuid4().hex, old)
        request_id = uuid4().hex
        body = {"text": "Waiting near the gate"}
        saved = call(chat, 201, body, rider, request_id, old)
        if saved != call(chat, 200, body, rider, request_id, old):
            raise RuntimeError("Duplicate send")
        call(chat, 409, {"text": "Changed"}, rider, request_id, old)
        received = call(chat, 200, token=first, match=old)
        if received != [{**saved, "mine": False}]:
            raise RuntimeError("Unexpected driver conversation")
        send(second, POINT)
        send(first, None)
        wait_offer(second, key)
        new = call(path + "accept", 200, {}, second)["chat_match"]
        call(chat, 404, token=first, match=old)
        call(chat, 409, body, rider, uuid4().hex, old)
        if call(chat, 200, token=second, match=new):
            raise RuntimeError("Earlier conversation exposed")
        call(chat, 201, {"text": "New pickup"}, second, uuid4().hex, new)
        call(path + "cancel", 200, {}, rider)
        call(chat, 404, token=rider, match=new)
        with db("trips") as conn:
            if conn.execute("SELECT 1 FROM trips_tripmessage WHERE trip_id=%s", (key,)).fetchone():
                raise RuntimeError("Messages remained after cancellation")
        print("Chat authorization, replay, reassignment, stale draft and cleanup passed.")
    finally:
        send(first, None)
        send(second, None)


if __name__ == "__main__":
    main()
