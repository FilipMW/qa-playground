"""Generate Pydantic models from the OpenAPI spec.

    uv run python scripts/codegen.py            # schemas/*.openapi.json -> src/qa/models/*.py
    uv run python scripts/codegen.py --fetch    # first download the spec from the running API

The specs are committed, so a spec change shows up in code review and CI doesn't need the
API running to generate models. The generated models are gitignored.
"""
import argparse
import json
import subprocess
import sys
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))
from qa.utils.config import get_settings  # noqa: E402

SCHEMAS = ROOT / "schemas"
MODELS = ROOT / "src" / "qa" / "models"


def apis() -> dict[str, str]:
    """name -> URL of the spec. The name is used for both the schema file and the models module."""
    return {"conduit": get_settings().conduit_spec_url}


def fetch() -> None:
    for name, spec_url in apis().items():
        spec = httpx.get(spec_url, timeout=10).raise_for_status().json()
        path = SCHEMAS / f"{name}.openapi.json"
        path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf-8")
        print(f"fetched {path.relative_to(ROOT)}")


def generate() -> None:
    for name in apis():
        source = SCHEMAS / f"{name}.openapi.json"
        target = MODELS / f"{name}.py"
        subprocess.run(
            [
                "datamodel-codegen",
                "--input", str(source),
                "--input-file-type", "openapi",
                "--output", str(target),
                "--output-model-type", "pydantic_v2.BaseModel",
                "--target-python-version", "3.13",
                # Unknown fields fail validation, so a response that drifts from the spec fails the test.
                "--extra-fields", "forbid",
                "--enum-field-as-literal", "all",
                "--use-standard-collections",
                "--use-union-operator",
                "--use-schema-description",
                "--disable-timestamp",
                "--formatters", "builtin",
                # Python names in snake_case (tag_list), with the API's camelCase (tagList) as alias.
                "--snake-case-field",
                "--allow-population-by-field-name",  # build models with either name: tag_list= or tagList=
            ],
            check=True,
        )
        print(f"generated {target.relative_to(ROOT)}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--fetch", action="store_true", help="download the spec from the running API first")
    args = parser.parse_args()
    if args.fetch:
        fetch()
    generate()
