"""Application services: orchestration that is not an HTTP concern.

A *service* here is a reusable, transport-agnostic operation. It may use the
profile pipeline, but it must not know about FastAPI, requests or responses.
That keeps the same logic usable from the API, a CLI script or the WhatsApp
facade without a second implementation.
"""
