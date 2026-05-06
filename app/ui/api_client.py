import os
from typing import Any

import httpx

DEFAULT_BASE_URL = "http://localhost:8000"
DEFAULT_TIMEOUT_SECONDS = 60.0


class CompassError(Exception):
    def __init__(
        self,
        *,
        code: str,
        message: str,
        request_id: str | None,
        status_code: int,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.request_id = request_id
        self.status_code = status_code


class CompassClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
    ) -> None:
        resolved = base_url or os.getenv("COMPASS_API_URL", DEFAULT_BASE_URL)
        self._base_url = resolved.rstrip("/")
        self._client = httpx.Client(base_url=self._base_url, timeout=timeout)

    @property
    def base_url(self) -> str:
        return self._base_url

    def ready(self) -> dict[str, str]:
        response = self._client.get("/ready")
        response.raise_for_status()
        return response.json()

    def chat(self, session_id: str, message: str) -> dict[str, Any]:
        response = self._client.post(
            "/v1/chat",
            json={"session_id": session_id, "message": message},
        )
        if response.is_error:
            raise self._envelope_error(response)
        return response.json()

    def upload(self, files: list[tuple[str, bytes]]) -> dict[str, Any]:
        multipart = [("files", (name, content, "text/markdown")) for name, content in files]
        response = self._client.post("/v1/upload", files=multipart)
        if response.is_error:
            raise self._envelope_error(response)
        return response.json()

    def close(self) -> None:
        self._client.close()

    def _envelope_error(self, response: httpx.Response) -> CompassError:
        try:
            payload = response.json()
            err = payload.get("error", {}) if isinstance(payload, dict) else {}
        except Exception:
            err = {}
        return CompassError(
            code=err.get("code") or "http_error",
            message=err.get("message") or response.text or f"HTTP {response.status_code}",
            request_id=err.get("request_id"),
            status_code=response.status_code,
        )
