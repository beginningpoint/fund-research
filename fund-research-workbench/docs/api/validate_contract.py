"""Validate current contract references and synthetic examples; does not contact a backend."""
import json
import re
from pathlib import Path

import yaml
from jsonschema import FormatChecker

try:
    from jsonschema import Draft202012Validator as SchemaValidator
    SCHEMA_MODE = "2020-12"
except ImportError:
    # This draft only uses keywords supported by Draft 7 as well.
    from jsonschema import Draft7Validator as SchemaValidator
    SCHEMA_MODE = "Draft 7 compatible subset (legacy jsonschema)"

ROOT = Path(__file__).resolve().parent
doc = yaml.safe_load((ROOT / "openapi.yaml").read_text(encoding="utf-8"))
samples = json.loads((ROOT / "examples.json").read_text(encoding="utf-8"))


def lookup(reference):
    assert reference.startswith("#/"), f"Unexpected external reference: {reference}"
    value = doc
    for key in reference[2:].split("/"):
        value = value[key.replace("~1", "/").replace("~0", "~")]
    return value


def expand(value):
    if isinstance(value, list):
        return [expand(item) for item in value]
    if isinstance(value, dict):
        if "$ref" in value:
            return expand({**lookup(value["$ref"]), **{k: v for k, v in value.items() if k != "$ref"}})
        return {key: expand(item) for key, item in value.items()}
    return value


def validate(schema, example):
    expanded = expand(schema)
    SchemaValidator.check_schema(expanded)
    SchemaValidator(expanded, format_checker=FormatChecker()).validate(example)


assert doc["openapi"] == "3.1.0"
assert doc["x-confirmation-status"] == "requirements-confirmed"
assert doc['info']['version'] == samples['contract_version'] == '0.3.0'
assert doc['x-implementation-status'] == 'not-verified'
assert samples["synthetic_examples"] is True
expand(doc)  # Resolve every reference, including reusable responses.
for schema in doc["components"]["schemas"].values():
    SchemaValidator.check_schema(expand(schema))

ids = set()
success_count = request_count = error_count = 0
for path, methods in doc["paths"].items():
    for method, operation in methods.items():
        op_id = operation["operationId"]
        assert op_id not in ids, f"Duplicate operationId: {op_id}"
        ids.add(op_id)
        assert operation["x-confirmation-status"] == "requirements-confirmed"
        parameters = operation.get("parameters", [])
        assert len({(p["in"], p["name"]) for p in parameters}) == len(parameters)
        placeholders = set(re.findall(r"\{([^{}]+)\}", path))
        path_params = {p["name"] for p in parameters if p["in"] == "path"}
        assert placeholders == path_params, f"Path parameters do not match: {path}"
        assert all(p.get("required") for p in parameters if p["in"] == "path")
        for code, response in operation["responses"].items():
            response = expand(response)
            for media in response.get("content", {}).values():
                examples = [media["example"]] if "example" in media else []
                examples += [e["value"] for e in media.get("examples", {}).values()]
                for example in examples:
                    validate(media["schema"], example)
                    if code.startswith("2"):
                        success_count += 1
                    else:
                        error_count += 1
        for media in operation.get("requestBody", {}).get("content", {}).values():
            examples = [media['example']] if 'example' in media else []
            examples += [e['value'] for e in media.get('examples', {}).values()]
            for example in examples:
                validate(media["schema"], example)
                request_count += 1

assert len(samples["operations"]) == len(ids)
for sample in samples["operations"]:
    assert sample["path"].startswith("/api/v1/")
    path = sample["path"][len("/api/v1"):]
    op = doc["paths"][path][sample["method"].lower()]
    assert sample["operation_id"] == op["operationId"]
    media = op["responses"][str(sample["success_status"])]["content"]["application/json"]
    assert sample["response"] == media["examples"]["synthetic"]["value"]
    validate(media["schema"], sample["response"])
    if sample["request_body"] is not None:
        body_media = op["requestBody"]["content"]["application/json"]
        primary = body_media.get('example')
        if primary is None:
            primary = body_media['examples']['entry']['value']
        assert sample["request_body"] == primary
        validate(body_media["schema"], sample["request_body"])

# Critical conditional cases from the unified document. Normalize before schema checks.
application_validator = SchemaValidator(expand(doc['components']['schemas']['ApplicationRequest']))
case_count = 0
sentinel = object()
for kind in ['entry', 'exit']:
    for value in [sentinel, None, '', ' \n\t', ' 示例尽调 ', 'x' * 10001, 1, True, [], {}]:
        body = {'fund_id': 'sample-fund-001', 'request_type': kind, 'reason': '有效理由'}
        if value is not sentinel:
            normalized = value.strip() if isinstance(value, str) else value
            if kind == 'exit' and normalized == '':
                normalized = None
            body['due_diligence'] = normalized
        empty = value is sentinel or value is None or (isinstance(value, str) and not value.strip())
        expected = kind == 'exit' if empty else isinstance(value, str) and len(value.strip()) <= 10000
        assert application_validator.is_valid(body) == expected, (kind, str(value)[:20])
        case_count += 1
decision_validator = SchemaValidator(expand(doc['components']['schemas']['DecisionRequest']))
assert not decision_validator.is_valid({'decision': 'rejected', 'comment': '  '})
assert decision_validator.is_valid({'decision': 'approved', 'comment': ''})
assert not application_validator.is_valid({'fund_id': 'f', 'request_type': 'exit', 'reason': '有效', 'role': 'admin'})
import hashlib
assert hashlib.sha256((ROOT.parent / '统一确认文档.md').read_bytes()).hexdigest() == doc['x-requirements-document']['sha256']

print(f"PASS: {len(ids)} operations, {len(doc['components']['schemas'])} schemas, "
      f"{success_count} success / {request_count} request / {error_count} error examples; "
      f"references, path parameters and example-file consistency verified ({SCHEMA_MODE}). "
      f"{case_count} normalized application cases and conditional rejection rules verified. "
      "Not a full OpenAPI linter or backend integration test.")
