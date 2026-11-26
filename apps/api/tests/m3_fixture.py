"""Credential-free M3 web fixture on its isolated local port."""

from datetime import date

from supportpilot import conversation
from supportpilot.main import app
from supportpilot.rag import retrieval, service

__all__ = ["app"]

conversation.LOCAL_HOSTS.add("127.0.0.1:19765")


def as_of():
    return date(2026, 11, 27)


retrieval.today = as_of
service.today = as_of
