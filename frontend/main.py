"""Entry point: `python -m frontend.main`."""

import os
from pathlib import Path

import flet as ft
import uvicorn
from dotenv import load_dotenv

from frontend.api import ContactsApi
from frontend.contacts_page import ContactsPage

ASSETS = Path(__file__).resolve().parent / "assets"
HOST = "127.0.0.1"
PORT = 8550


def serve() -> None:
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    api = ContactsApi(os.environ["API_BASE_URL"])

    async def session(page: ft.Page) -> None:
        await ContactsPage(page, api).start()

    app = ft.run(session, assets_dir=str(ASSETS), export_asgi_app=True, no_cdn=True)
    uvicorn.run(app, host=HOST, port=PORT)


if __name__ == "__main__":
    serve()
