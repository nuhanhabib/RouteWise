"""Read and write the httpOnly cookie that carries the refresh token."""

from django.conf import settings
from django.http import HttpRequest
from rest_framework.response import Response


def _config() -> dict[str, object]:
    return settings.REFRESH_COOKIE


def read_refresh_cookie(request: HttpRequest) -> str | None:
    return request.COOKIES.get(str(_config()["name"]))


def set_refresh_cookie(response: Response, token: str) -> None:
    config = _config()
    max_age = int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds())
    response.set_cookie(
        key=str(config["name"]),
        value=token,
        max_age=max_age,
        path=str(config["path"]),
        secure=bool(config["secure"]),
        httponly=True,
        samesite=str(config["samesite"]),  # type: ignore[arg-type]
    )


def clear_refresh_cookie(response: Response) -> None:
    config = _config()
    response.delete_cookie(
        key=str(config["name"]),
        path=str(config["path"]),
        samesite=str(config["samesite"]),  # type: ignore[arg-type]
    )
