"""Who is acting, and whether a write request may be trusted."""

from urllib.parse import urlsplit

from flask import abort, request

from zeitgeister.models import ADMIN_USER_ID


def current_user_id() -> int:
    return ADMIN_USER_ID


def reject_cross_site() -> None:
    origin = request.headers.get("Origin")
    if origin is not None and urlsplit(origin).netloc.lower() != request.host.lower():
        abort(403)
    if request.headers.get("Sec-Fetch-Site") == "cross-site":
        abort(403)
