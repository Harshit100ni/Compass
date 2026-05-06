import asyncio
import json
from types import SimpleNamespace

import pytest
from fastapi import HTTPException
from fastapi.exceptions import RequestValidationError

from app.api.exception_handlers import (
    http_exception_handler,
    unhandled_exception_handler,
    validation_exception_handler,
)


def _mock_request(request_id: str | None = "req-test"):
    return SimpleNamespace(
        state=SimpleNamespace(request_id=request_id) if request_id else SimpleNamespace(),
        url=SimpleNamespace(path="/v1/test"),
        method="POST",
    )


def _decode(response) -> dict:
    return json.loads(response.body)


def test_unhandled_exception_returns_internal_error_envelope():
    response = asyncio.run(
        unhandled_exception_handler(_mock_request("req-1"), RuntimeError("agent failed"))
    )
    assert response.status_code == 500
    assert _decode(response) == {
        "error": {
            "code": "internal_error",
            "message": "internal server error",
            "request_id": "req-1",
        }
    }


@pytest.mark.parametrize(
    ("exc_cls", "exc_msg"),
    [
        (RuntimeError, "weaviate connection refused"),
        (ValueError, "openai rate limited"),
        (Exception, "anything from the graph"),
    ],
)
def test_unhandled_exception_handler_catches_any_exception_type(exc_cls, exc_msg):
    response = asyncio.run(unhandled_exception_handler(_mock_request("req-x"), exc_cls(exc_msg)))
    assert response.status_code == 500
    body = _decode(response)
    assert body["error"]["code"] == "internal_error"
    assert body["error"]["message"] == "internal server error"
    assert body["error"]["request_id"] == "req-x"


def test_http_exception_maps_status_to_code_and_preserves_detail():
    response = asyncio.run(
        http_exception_handler(
            _mock_request("req-2"),
            HTTPException(status_code=404, detail="not found here"),
        )
    )
    assert response.status_code == 404
    body = _decode(response)
    assert body["error"]["code"] == "not_found"
    assert body["error"]["message"] == "not found here"
    assert body["error"]["request_id"] == "req-2"


def test_http_exception_unknown_status_falls_back_to_http_error():
    response = asyncio.run(
        http_exception_handler(
            _mock_request("req-3"), HTTPException(status_code=418, detail="teapot")
        )
    )
    assert response.status_code == 418
    body = _decode(response)
    assert body["error"]["code"] == "http_error"


def test_validation_exception_envelope():
    errors = [{"loc": ("body", "session_id"), "msg": "Field required", "type": "missing"}]
    response = asyncio.run(
        validation_exception_handler(_mock_request("req-4"), RequestValidationError(errors))
    )
    assert response.status_code == 422
    body = _decode(response)
    assert body["error"]["code"] == "validation_error"
    assert "session_id" in body["error"]["message"]
    assert "Field required" in body["error"]["message"]
    assert body["error"]["request_id"] == "req-4"


def test_envelope_request_id_is_null_when_middleware_did_not_run():
    response = asyncio.run(unhandled_exception_handler(_mock_request(None), RuntimeError("boom")))
    body = _decode(response)
    assert body["error"]["request_id"] is None
