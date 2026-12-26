"""Local WebSocket gateway. Authenticate in the first frame to keep tokens out of URLs."""

import asyncio
import base64
import os
import time
from uuid import UUID

import jwt
from redis.asyncio import Redis
from redis.exceptions import RedisError
from websockets.asyncio.server import ServerConnection, serve
from websockets.exceptions import ConnectionClosed

key = base64.b64decode(os.environ["JWT_PUBLIC"])


async def handle(socket: ServerConnection) -> None:
    try:
        token = await asyncio.wait_for(socket.recv(), timeout=5)
        claims = jwt.decode(
            token,
            key,
            algorithms=["RS256"],
            issuer="identity",
            audience="trips",
            options={"require": ["sub", "exp", "iat"]},
        )
        account = UUID(claims["sub"])
    except (jwt.InvalidTokenError, ValueError, TimeoutError):
        await socket.close(4401, "Sign in again")
        return
    except ConnectionClosed:
        return
    try:
        async with Redis(host="redis", decode_responses=True) as client, client.pubsub() as sub:
            await sub.subscribe(f"rides:{account}")
            while socket.close_code is None:
                remaining = claims["exp"] - time.time()
                if remaining <= 0:
                    await socket.close(4401, "Access expired")
                    return
                event = await sub.get_message(timeout=min(1, remaining))
                if event and event["type"] in {"subscribe", "message"}:
                    await socket.send("ready" if event["type"] == "subscribe" else "refresh")
    except ConnectionClosed:
        return
    except RedisError:
        await socket.close(1013, "Retry later")


async def main() -> None:
    async with serve(handle, "0.0.0.0", 8000, max_size=4096, compression=None) as server:  # noqa: S104
        await server.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
