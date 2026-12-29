"""Entry point: `python -m frontend.main`."""

import asyncio
import os
from contextlib import suppress
from pathlib import Path

import flet as ft
import uvicorn
from dotenv import load_dotenv

from frontend.api import ContactsApi
from frontend.contacts_page import ContactsPage

ASSETS = Path(__file__).resolve().parent / "assets"
HOST = "127.0.0.1"
PORT = 8550


async def serve() -> None:
    api = ContactsApi(os.environ["API_BASE_URL"])

    async def session(page: ft.Page) -> None:
        await ContactsPage(page, api).start()

    app = ft.run(session, assets_dir=str(ASSETS), export_asgi_app=True, no_cdn=True)
    try:
        await uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT)).serve()
    finally:
        await api.close()


if __name__ == "__main__":
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    # Ctrl+C is how the server is stopped.
    with suppress(KeyboardInterrupt):
        asyncio.run(serve())
