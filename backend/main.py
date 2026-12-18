"""Compatibility ASGI entry point; application routes live under backend.api."""

from backend.api.app import app, handle_unhandled_exception

__all__ = ["app", "handle_unhandled_exception"]
