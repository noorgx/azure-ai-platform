"""Run an app with uvicorn on any OS.

Psycopg's async pool cannot run on the Proactor event loop that uvicorn uses on Windows,
so on Windows the server runs on a SelectorEventLoop. Linux and macOS (and the container) are unchanged.

Usage: python scripts/serve.py platform_ai.gateway:app 8040
"""

import asyncio
import sys

import uvicorn


def main() -> None:
    app, port = sys.argv[1], int(sys.argv[2])
    server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port))
    if sys.platform == "win32":
        asyncio.run(server.serve(), loop_factory=asyncio.SelectorEventLoop)
    else:
        asyncio.run(server.serve())


if __name__ == "__main__":
    main()
