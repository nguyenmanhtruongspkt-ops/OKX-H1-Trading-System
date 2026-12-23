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
You are a senior Python engineer developing
a research-only OKX Futures backtesting system.

TARGET VERSION:
{target["id"]}

MODULE:
{target["module"]}

BUSINESS REQUIREMENTS:
{requirements}

REQUIRED PUBLIC FUNCTIONS:

1. round_price(price, tick_size)

2. validate_trade(side, entry, stop, target)

3. calculate_risk(entry, stop, quantity)

4. normalize_trade(
       side,
       entry,
       stop,
       target,
       tick_size
   )

5. calculate_contracts(
       entry,
       stop,
       capital,
       risk_fraction,
       contract_size,
       lot_size,
       min_size,
       leverage
   )

CONTRACT SIZING REQUIREMENTS:

- Use Decimal for all calculations.
- Support LONG and SHORT.
- Reject invalid directions.
- Reject invalid prices.
- Reject zero or negative tick sizes.
- Normalize Entry, Stop Loss and Take Profit.
- Preserve valid trade brackets.
- Recalculate risk after rounding.
- Round contract quantity down to lot size.
- Reject quantities below minimum order size.
- Reject positions exceeding risk budget.
- Reject positions exceeding available initial margin.
- Reject invalid leverage.

EXPECTED OUTPUT:

normalize_trade returns a dictionary:

{{
    "entry": Decimal,
    "stop": Decimal,
    "target": Decimal
}}

calculate_contracts returns a dictionary:

{{
    "contracts": Decimal,
    "risk_usdt": Decimal,
    "initial_margin": Decimal
}}

SECURITY REQUIREMENTS:

- No exchange order execution.
- No API keys.
- No network requests.
- No subprocess execution.
- No modifications to existing strategies.
- No modifications to acceptance tests.
- Deterministic calculations only.

Return complete Python source code.
Do not include Markdown.
"""

    if previous_error:

        prompt += f"""

PREVIOUS IMPLEMENTATION FAILED.

PYTEST OUTPUT:

{previous_error[-6000:]}

Fix the implementation.

Do not modify the tests.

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
                    "ACCEPTANCE_PASSED_INTEGRATION_PENDING"
                )

                report["release_approved"] = False

                report["integration_verified"] = False

                report["auto_merge_allowed"] = False

                save_report(report)

                print(
                    "Acceptance tests passed. "
                    "Integration review still required."
                )

                return 0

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
