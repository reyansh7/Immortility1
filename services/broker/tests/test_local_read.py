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


def one(files: dict[str, str], *keys: str) -> tuple[LocalReadRequest, list[str]]:
    path = next(iter(files))
    q = task(selected=[path], fields=[{"source": path, "keys": list(keys)}], compare=False)
    return q, resolve_fields(q, files)


def test_value_cannot_forge_another_rendered_line() -> None:
    # JSON escapes are plain ASCII on disk, so the read digest still matches.
    for escape in ("\\u2028", "\\u2029", "\\u0085", "\\u202e", "\\u007f", "\\u2066"):
        q, values = one({"a.json": '{"k":"x' + escape + 'b.txt#/k = 9"}'}, "k")
        text, status = render(q, values)
        assert status == "complete"
        assert len(text.splitlines()) == 1
        assert all(ch.isprintable() for ch in text)
    q, values = one({"a.json": '{"k":"café"}'}, "k")
    assert render(q, values)[0] == 'a.json#/k = "café"'


def test_number_literal_is_not_silently_rounded() -> None:
    for literal in ("1.50", "0.1000000000000000000001", "1E2", "-0.0", "12345678901234567890"):
        q, values = one({"a.json": '{"k":' + literal + "}"}, "k")
        assert values == [literal]


def test_withheld_difference_is_stated() -> None:
    q = task()
    text, status = render(q, ["12", "ABSENT"])
    assert status == "partial"
    assert text.splitlines()[-1] == "difference = UNKNOWN"


def test_negative_zero_keeps_its_spelling() -> None:
    q, values = one({"a.json": '{"k":-0}'}, "k")
    assert values == ["-0"]


def test_quoted_json_strings_are_not_subtracted() -> None:
    files = {"a.json": '{"n":"007"}', "b.json": '{"n":"3"}'}
    q = task(
        selected=list(files),
        fields=[{"source": path, "keys": ["n"]} for path in files],
        compare=True,
    )
    text, status = render(q, resolve_fields(q, files))
    assert status == "partial" and text.endswith("difference = UNKNOWN")


def test_the_prompt_never_prints_a_field_as_a_path() -> None:
    q = task(
        selected=["a/file.json", "b/file.txt"],
        fields=[
            {"source": "file.json", "keys": ["service", "workers"]},
            {"source": "file.txt", "keys": ["workers"]},
        ],
    )
    content = q.as_task().content
    for path in q.selected:
        assert f"{path}#" not in content
    assert 'file "a/file.json", key "service/workers"' in content
    assert 'file "b/file.txt", key "workers"' in content
    assert "file, then #/, then the key" in content
