import asyncio

from starlette.responses import JSONResponse

MAX_BODY = 4096
BODY_SECONDS = 5


class LimitAPIRequests:
    """Bound API mutation bodies before FastAPI's JSON parsing."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if (
            scope["type"] != "http"
            or scope["method"] != "POST"
            or not scope["path"].startswith("/api/")
        ):
            await self.app(scope, receive, send)
            return

        buffer = bytearray()
        try:
            async with asyncio.timeout(BODY_SECONDS):
                while True:
                    chunk = await receive()
                    if chunk["type"] == "http.disconnect":
                        return
                    body = chunk.get("body", b"")
                    if len(buffer) + len(body) > MAX_BODY:
                        await JSONResponse(
                            {"detail": "Request too large."},
                            status_code=413,
                            headers={"Cache-Control": "no-store"},
                        )(scope, receive, send)
                        return
                    buffer.extend(body)
                    if not chunk.get("more_body"):
                        break
        except TimeoutError:
            await JSONResponse(
                {"detail": "Request body timed out."},
                status_code=408,
                headers={"Cache-Control": "no-store"},
            )(scope, receive, send)
            return

        first = True

        async def replay():
            nonlocal first
            if first:
                first = False
                return {
                    "type": "http.request",
                    "body": bytes(buffer),
                    "more_body": False,
                }
            return await receive()

        await self.app(scope, replay, send)
