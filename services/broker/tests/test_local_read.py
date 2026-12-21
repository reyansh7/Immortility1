from typing import Any
import hashlib
import pytest
from pydantic import ValidationError
from immortility_broker.local_read import LocalReadRequest, resolve_fields, render, observe_text
from immortility_broker.contracts import BrokerError


def task(**kwargs: Any) -> LocalReadRequest:
    return LocalReadRequest.model_validate(
        dict(
            session_id="s",
            request_id="r",
            cloud_consent=False,
            selected=["a/file.json", "b/file.txt"],
            fields=[
                {"source": "file.json", "keys": ["service", "workers"]},
                {"source": "file.txt", "keys": ["workers"]},
            ],
            compare=True,
        )
        | kwargs
    )


def test_real_contract() -> None:
    q = task()
    assert q.paths() == ["a/file.json", "b/file.txt"]
    assert q.as_task().cloud_consent is False
    assert q.as_task().allowed_capabilities == ["project.read.v1"]
    with pytest.raises(ValidationError):
        task(cloud_consent=True)
    with pytest.raises(ValidationError):
        task(expected="secret")
    for selected in ([], ["a/file.json", "b/file.json"]):
        with pytest.raises(BrokerError, match="read_clarify"):
            task(selected=selected).paths()


def test_fields() -> None:
    q = task()
    files = {
        "a/file.json": '{"service.workers":8,"service":{"workers":12}}',
        "b/file.txt": "workers=4",
    }
    values = resolve_fields(q, files)
    assert render(q, values) == (
        'a/file.json#/service/workers = 12\nb/file.txt#/workers = "4"\ndifference = 8',
        "complete",
    )
    for raw in [
        '{"service":{"workers":4,"workers":12}}',
        '{"service":[12]}',
        '{"service": NaN}',
        "{",
        '{"service":1e500}',
    ]:
        assert render(q, resolve_fields(q, files | {"a/file.json": raw}))[1] == "partial"
    assert "ABSENT" in render(q, resolve_fields(q, files | {"a/file.json": "{}"}))[0]
    assert (
        "UNKNOWN"
        in render(q, resolve_fields(q, files | {"b/file.txt": "workers=4\nworkers=12"}))[0]
    )


def test_coverage() -> None:
    text = "a=4\nb=7"
    row = dict(
        text=text,
        sha256=hashlib.sha256(b"a=4\r\nb=7\r\n").hexdigest(),
        truncated=False,
        start_line=1,
        end_line=2,
    )
    assert observe_text(row) == text
    changes: list[dict[str, Any]] = [
        dict(start_line=2),
        dict(end_line=1),
        dict(truncated=True),
        dict(text="a=4\nb=5"),
    ]
    for change in changes:
        assert observe_text(row | change) is None
