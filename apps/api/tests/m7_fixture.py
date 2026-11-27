"""HTTPS release rehearsal entrypoint with the deterministic voice transport."""

import os

import uvicorn
from m5_fixture import app

from supportpilot.release import prepare

if __name__ == "__main__":
    assert not os.getenv("OPENAI_API_KEY")
    settings = prepare()
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=settings.port,
        proxy_headers=False,
        ssl_certfile="/app/test-tls/cert.pem",
        ssl_keyfile="/app/test-tls/key.pem",
        ws_max_size=8192,
        ws_max_queue=8,
        ws_per_message_deflate=False,
    )
