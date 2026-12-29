"""Independent ASGI entry point for the bot operator API."""

from fastapi import FastAPI

from .api import router

app = FastAPI(title="Bot management", docs_url=None, redoc_url=None, openapi_url=None)
app.include_router(router)
