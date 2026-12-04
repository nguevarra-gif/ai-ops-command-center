from __future__ import annotations

import re
from pathlib import Path

from services.bootstrapper import MANIFEST, read_template_bytes

ROOT = Path(__file__).resolve().parents[1]


def extract_section6(spec: str) -> dict[str, str]:
    matches = list(re.finditer(r"^### File (\d+): `([^`]+)`", spec, re.M))
    fence = re.compile(r"```[^\n]*\n(.*?)```", re.S)
    extracted: dict[str, str] = {}
    for index, match in enumerate(matches):
        start = match.end()
        end = matches[index + 1].start() if index + 1 < len(matches) else len(spec)
        body = fence.search(spec[start:end])
        assert body is not None, match.group(2)
        extracted[match.group(2)] = body.group(1)
    return extracted


def test_every_section6_template_is_byte_identical():
    extracted = extract_section6((ROOT / "SPEC.md").read_text(encoding="utf-8"))
    assert len(extracted) == 10
    assert len(MANIFEST) == 10
    mapped = {item["spec_path"]: item["template"] for item in MANIFEST}
    assert set(mapped) == set(extracted)
    for spec_path, template_name in mapped.items():
        assert read_template_bytes(template_name) == extracted[spec_path].encode("utf-8")
