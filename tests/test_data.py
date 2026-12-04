import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from toolfit.data import DataError, load_catalog
from toolfit.service import recommend_toolbox


SNAPSHOT = "playmcp-snapshot.json"
META = "snapshot-meta.json"
TAGS = "catalog_tags.json"
QUESTIONS = "questions.json"
PERSONAS = "personas.json"
DELETE = object()


def read_data(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_data(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


def mutate_data(directory, filename, keys, value):
    path = directory / filename
    document = read_data(path)
    parent = document
    for key in keys[:-1]:
        parent = parent[key]
    if value is DELETE:
        del parent[keys[-1]]
    else:
        parent[keys[-1]] = value
    write_data(path, document)

    if filename == SNAPSHOT:
        sha256 = hashlib.sha256(path.read_bytes()).hexdigest()
        for related, field in [(META, "sha256"), (TAGS, "snapshot_sha256")]:
            metadata = read_data(directory / related)
            metadata[field] = sha256
            write_data(directory / related, metadata)


@pytest.mark.parametrize(("filename", "keys", "value", "field"), [
    (META, ("sha256",), "0" * 64, ".sha256"),
    (META, ("fetched_at",), "2026-12-04", ".fetched_at"),
    (META, ("saved",), 50, ".saved"),
    (SNAPSHOT, (1, "id"), "21", "[1].id"),
    (SNAPSHOT, (0, "status"), "REJECTED", "[0].status"),
    (SNAPSHOT, (0, "monthlyToolCallCount"), "-1", "[0].monthlyToolCallCount"),
    (SNAPSHOT, (0, "totalToolCallCount"), 10, "[0].totalToolCallCount"),
    (SNAPSHOT, (0, "authConfigSummary", "type"), "BASIC", "[0].authConfigSummary.type"),
    (SNAPSHOT, (0, "starterMessages", 0), 2, "[0].starterMessages[0]"),
    (SNAPSHOT, (0, "formattedTools", 0, "parameters", 0, "required"), 1, "[0].formattedTools[0].parameters[0].required"),
    (SNAPSHOT, (0, "teamProfile", "name"), None, "[0].teamProfile.name"),
    (TAGS, ("version",), True, ".version"),
    (TAGS, ("snapshot_sha256",), "0" * 64, ".snapshot_sha256"),
    (TAGS, ("tags", 0), DELETE, ".tags"),
    (TAGS, ("tags", 0, "id"), "Job Search", ".tags[0].id"),
    (TAGS, ("tags", 0, "id"), "study", ".tags[1].id"),
    (TAGS, ("tags", 0, "label"), "Job Search", ".tags[0].label"),
    (TAGS, ("servers", 0), DELETE, ".servers"),
    (TAGS, ("servers", 0, "id"), "1000", ".servers[0].id"),
    (TAGS, ("servers", 0, "id"), "10", ".servers[1].id"),
    (TAGS, ("servers", 0, "fit"), 4, ".servers[0].fit"),
    (TAGS, ("servers", 0, "tags"), [], ".servers[0].tags"),
    (TAGS, ("servers", 11, "tags"), ["study"], ".servers[11].tags"),
    (TAGS, ("servers", 0, "tags", 1), "unknown", ".servers[0].tags[1]"),
    (TAGS, ("servers", 0, "tags", 1), "job_search", ".servers[0].tags[1]"),
    (TAGS, ("servers", 0, "note"), "가" * 61, ".servers[0].note"),
    (TAGS, ("servers", 0, "note"), "첫 문장입니다. 둘째 문장입니다.", ".servers[0].note"),
    (TAGS, ("servers", 11, "note"), "관련 없어도 내용이 있는 문장입니다.", ".servers[11].note"),
    (TAGS, ("servers", 0, "excluded_reason"), "trial only", ".servers[0].excluded_reason"),
    (TAGS, ("servers", 0, "try_saying"), None, ".servers[0].try_saying"),
    (TAGS, ("servers", 0, "try_saying"), ["공고를 찾아줘."], ".servers[0].try_saying"),
    (TAGS, ("servers", 0, "try_saying"), ["가", "나", "다"], ".servers[0].try_saying"),
    (TAGS, ("servers", 0, "try_saying", 0), 1, ".servers[0].try_saying[0]"),
    (TAGS, ("servers", 0, "try_saying", 0), "가" * 51, ".servers[0].try_saying[0]"),
    (TAGS, ("servers", 0, "try_saying", 0), "Show me open jobs.", ".servers[0].try_saying[0]"),
    (TAGS, ("servers", 0, "try_saying", 0), "채용을 검색해 줘. 과제 자료도 검색해 줘.", ".servers[0].try_saying[0]"),
    (TAGS, ("servers", 0, "fit"), 1, ".servers[0].try_saying"),
    (TAGS, ("servers", 10, "try_saying"), ["공고를 찾아줘.", "과제 자료를 찾아줘."], ".servers[10].try_saying"),
    (QUESTIONS, ("version",), 2, ".version"),
    (QUESTIONS, ("questions", 0), DELETE, ".questions"),
    (QUESTIONS, ("questions", 0, "id"), "q2", ".questions[1].id"),
    (QUESTIONS, ("questions", 0, "type"), "none", ".questions[0].type"),
    (QUESTIONS, ("questions", 0, "max_select"), 2, ".questions[0].max_select"),
    (QUESTIONS, ("questions", 1, "max_select"), 4, ".questions[1].max_select"),
    (QUESTIONS, ("questions", 0, "choices", 0), DELETE, ".questions[0].choices"),
    (QUESTIONS, ("questions", 0, "choices", 0, "id"), "q2a", ".questions[1].choices[0].id"),
    (QUESTIONS, ("questions", 0, "choices", 0, "weights"), {"missing": 2}, ".questions[0].choices[0].weights.missing"),
    (QUESTIONS, ("questions", 0, "choices", 0, "weights", "study"), 0, ".questions[0].choices[0].weights.study"),
    (QUESTIONS, ("questions", 2, "choices", 0, "weights", "travel"), DELETE, ".questions[].choices[].weights"),
    (QUESTIONS, ("questions", 3, "choices", 0, "flags", "allow_login"), 1, ".questions[3].choices[0].flags.allow_login"),
    (QUESTIONS, ("questions", 3, "choices", 0, "flags"), {"unsupported": False}, ".questions[3].choices[0].flags"),
    (QUESTIONS, ("questions", 1, "choices", 0, "flags"), {"allow_login": True}, ".questions[1].choices[0].flags.allow_login"),
    (QUESTIONS, ("questions", 0, "choices", 0, "flags"), {"allow_login": True}, ".questions[3].choices[0].flags.allow_login"),
    (PERSONAS, ("personas", 0), DELETE, ".personas"),
    (PERSONAS, ("personas", 0, "answers", "q1"), ["invalid"], ".personas[0].answers"),
    (PERSONAS, ("personas", 0, "expect_in_top6"), [], ".personas[0].expect_in_top6"),
    (PERSONAS, ("personas", 0, "expect_in_top6", 0), "21", ".personas[0].expect_in_top6[0]"),
    (PERSONAS, ("personas", 0, "expect_in_top6", 0), [], ".personas[0].expect_in_top6[0]"),
    (PERSONAS, ("personas", 0, "expect_in_top6", 0, 0), "777", ".personas[0].expect_in_top6[0][0]"),
    (PERSONAS, ("personas", 0, "expect_tags_top3", 0), "missing", ".personas[0].expect_tags_top3[0]"),
    (PERSONAS, ("personas", 0, "expect_tags_top3", 1), "language", ".personas[0].expect_in_top6"),
])
def test_startup_validation_rejects_one_broken_rule(fixture_dir, tmp_path, filename, keys, value, field):
    shutil.copytree(fixture_dir, tmp_path, dirs_exist_ok=True)
    mutate_data(tmp_path, filename, keys, value)
    with pytest.raises(DataError, match=re.escape(filename + field)):
        load_catalog(tmp_path)


@pytest.mark.parametrize(("field", "value"), [("fit", -1), ("try_saying", ["공고를 찾아줘."])])
def test_command_fails_before_listening_on_invalid_data(fixture_dir, tmp_path, field, value):
    shutil.copytree(fixture_dir, tmp_path, dirs_exist_ok=True)
    mutate_data(tmp_path, TAGS, ("servers", 0, field), value)
    result = subprocess.run(
        [sys.executable, "-m", "toolfit"], env={**os.environ, "DATA_DIR": str(tmp_path)},
        capture_output=True, text=True, timeout=5,
    )
    assert result.returncode == 1
    assert f"데이터 검증 실패: catalog_tags.json.servers[0].{field}" in result.stderr


def test_missing_data_reports_filename(tmp_path):
    with pytest.raises(DataError, match=r"playmcp-snapshot\.json: 파일을 읽을 수 없습니다"):
        load_catalog(tmp_path)


def assert_persona_expectations(catalog):
    for persona in catalog.personas:
        result = recommend_toolbox(catalog, answers=persona.answers)
        actual_servers = [tool["id"] for tool in result["toolbox"]]
        actual_tags = [tag["id"] for tag in result["top_tags"]]
        for group in persona.expect_in_top6:
            assert set(group).intersection(actual_servers), (persona.id, group, actual_servers)
        assert set(persona.expect_tags_top3) <= set(actual_tags), (persona.id, persona.expect_tags_top3, actual_tags)


def test_fixture_personas(catalog):
    assert_persona_expectations(catalog)


def test_fixture_persona_group_accepts_an_alternative_and_requires_every_group(catalog):
    persona = catalog.personas[0]
    tools = recommend_toolbox(catalog, answers=persona.answers)["toolbox"]
    assert "9" not in {tool["id"] for tool in tools}
    assert_persona_expectations(replace(catalog, personas=(persona,)))

    missing_alternative = replace(persona, expect_in_top6=(("9",), ("30",)))
    with pytest.raises(AssertionError, match="p1"):
        assert_persona_expectations(replace(catalog, personas=(missing_alternative,)))


def test_real_personas_when_present():
    data_dir = Path(__file__).resolve().parents[1] / "data"
    if not (data_dir / PERSONAS).is_file():
        pytest.skip("실제 personas.json이 아직 없습니다.")
    assert_persona_expectations(load_catalog(data_dir))
