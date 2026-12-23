import os
import json
import sys
import subprocess
import urllib.request
import urllib.error
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]

SPEC_PATH = ROOT / "oda/version_spec.json"

REPORT_PATH = ROOT / "oda_report.json"

MODEL = os.getenv(
    "GEMINI_MODEL",
    "gemini-3.5-flash-lite"
)

API_KEY = os.getenv("GEMINI_API_KEY")

API_BASE = (
    "https://generativelanguage.googleapis.com"
    "/v1beta/models/"
)

MAX_OUTPUT_TOKENS = 8192


def load_spec():
    with open(SPEC_PATH, encoding="utf-8") as file:
        return json.load(file)


def get_target(spec):
    target_id = spec["current_target"]

    for version in spec["versions"]:
        if version["id"] == target_id:
            return version

    raise ValueError("Target version not found")


def call_gemini(prompt):

    if not API_KEY:
        raise RuntimeError(
            "GEMINI_API_KEY is missing"
        )

    url = (
        API_BASE
        + MODEL
        + ":generateContent"
    )

    payload = {
        "contents": [
            {
                "role": "user",
                "parts": [
                    {
                        "text": prompt
                    }
                ]
            }
        ],
        "generationConfig": {
            "temperature": 0.1,
            "maxOutputTokens": MAX_OUTPUT_TOKENS
        }
    }

    request = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "x-goog-api-key": API_KEY,
            "Content-Type": "application/json"
        },
        method="POST"
    )

    try:
        with urllib.request.urlopen(
            request,
            timeout=90
        ) as response:

            data = json.loads(
                response.read().decode("utf-8")
            )

    except urllib.error.HTTPError as error:
        raise RuntimeError(
            f"Gemini HTTP error: {error.code}"
        ) from None

    except urllib.error.URLError:
        raise RuntimeError(
            "Gemini connection failed"
        ) from None

    try:
        parts = data["candidates"][0]["content"]["parts"]

        return "".join(
            part.get("text", "")
            for part in parts
        )

    except (KeyError, IndexError, TypeError):
        raise RuntimeError(
            "Unexpected Gemini response"
        ) from None


def extract_code(response):

    text = response.strip()

    if text.startswith("```"):
        lines = text.splitlines()

        if lines[0].startswith("```"):
            lines = lines[1:]

        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]

        text = "\n".join(lines)

    return text


def validate_code(code):

    import ast

    ast.parse(code)

    forbidden_imports = {
        "subprocess",
        "socket",
        "requests",
        "urllib",
        "os"
    }

    tree = ast.parse(code)

    for node in ast.walk(tree):

        if isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.split(".")[0]

                if root in forbidden_imports:
                    raise ValueError(
                        "Forbidden import"
                    )

        if isinstance(node, ast.ImportFrom):
            root = (
                node.module or ""
            ).split(".")[0]

            if root in forbidden_imports:
                raise ValueError(
                    "Forbidden import"
                )

    return True


def save_candidate(code, target):

    path = ROOT / target["module"]

    path.parent.mkdir(
        parents=True,
        exist_ok=True
    )

    validate_code(code)

    path.write_text(
        code,
        encoding="utf-8"
    )

    return path


def run_tests(target):

    command = [
        sys.executable,
        "-m",
        "pytest",
        "-q",
        target["acceptance_test"]
    ]

    result = subprocess.run(
        command,
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=120
    )

    output = (
        result.stdout
        + "\n"
        + result.stderr
    )

    return (
        result.returncode == 0,
        output
    )


def build_prompt(target, previous_error=None):

    requirements = "\n".join(
        "- " + item
        for item in target["requirements"]
    )

    prompt = f"""
You are a senior Python engineer.

Develop module:

{target["module"]}

Version:

{target["id"]}

Requirements:

{requirements}

Required public functions:

round_price(price, tick_size)

validate_trade(side, entry, stop, target)

calculate_risk(entry, stop, quantity)

Rules:

1. Return Python source code only.
2. Do not include Markdown.
3. Do not modify tests.
4. Do not create network requests.
5. Do not place trading orders.
6. Use Decimal.
7. Reject invalid inputs.
8. Keep implementation deterministic.
"""

    if previous_error:

        prompt += f"""

The previous implementation failed.

Error:

{previous_error[-6000:]}

Fix the implementation.

Return the complete corrected Python module.
"""

    return prompt


def save_report(report):

    REPORT_PATH.write_text(
        json.dumps(
            report,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )


def main():

    spec = load_spec()

    target = get_target(spec)

    max_attempts = min(
        int(spec.get("max_attempts", 3)),
        3
    )

    report = {
        "agent_version": "1.0",
        "target_version": target["id"],
        "model": MODEL,
        "status": "RUNNING",
        "attempts": []
    }

    previous_error = None

    for attempt in range(
        1,
        max_attempts + 1
    ):

        print(
            f"ODA attempt {attempt}/{max_attempts}"
        )

        prompt = build_prompt(
            target,
            previous_error
        )

        try:

            response = call_gemini(prompt)

            code = extract_code(response)

            save_candidate(
                code,
                target
            )

            passed, output = run_tests(target)

            report["attempts"].append({
                "attempt": attempt,
                "passed": passed,
                "test_output": output[-6000:]
            })

            if passed:

                report["status"] = (
                    "TESTS_PASSED_REVIEW_REQUIRED"
                )

                save_report(report)

                print(
                    "ODA candidate passed acceptance tests"
                )

                return 0

            previous_error = output

        except Exception as error:

            previous_error = (
                f"{type(error).__name__}: {error}"
            )

            report["attempts"].append({
                "attempt": attempt,
                "passed": False,
                "error": previous_error
            })

    report["status"] = "FAILED"

    save_report(report)

    print(
        "ODA stopped after maximum attempts"
    )

    return 1


if __name__ == "__main__":
    sys.exit(main())
