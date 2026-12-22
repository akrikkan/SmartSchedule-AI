
import os
import sys
import time
import re
from pathlib import Path
from datetime import datetime

from dotenv import load_dotenv
from google import genai
from google.genai import types


# ============================================================
# 1. CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env", override=True)

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")

SCHOOL_ID = "kankeyanodai_al_aqsha"
TEST_DATE = "2026-12-02"

API_TIMEOUT = 120_000
MAX_FUNCTION_ROUNDS = 3

# Retry only temporary server errors.
RETRYABLE_STATUS_CODES = {500, 502, 503, 504}
RETRY_DELAYS = [2, 5, 10]


# ============================================================
# 2. MOCK TIMETABLE DATA
# ============================================================

MOCK_TIMETABLE = {
    "school_id": SCHOOL_ID,
    "date": TEST_DATE,
    "status": "success",
    "total_teachers": 18,
    "total_lessons": 42,
    "scheduled_classes": 7,
    "free_periods": 6,
    "is_mock_data": True,
}


# ============================================================
# 3. MOCK BACKEND FUNCTION
# ============================================================

def get_timetable_summary(school_id: str, date: str) -> dict:

    print("\n[BACKEND] Executing get_timetable_summary().")

    if not isinstance(school_id, str) or not school_id.strip():
        raise ValueError("Invalid school ID.")

    if not isinstance(date, str):
        raise ValueError("Invalid date.")

    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must use YYYY-MM-DD format.")

    if school_id != SCHOOL_ID:
        raise ValueError("School not found.")

    if date != TEST_DATE:
        raise ValueError("No mock timetable available for this date.")

    print("[BACKEND] School ID:", school_id)
    print("[BACKEND] Date:", date)

    print("[BACKEND] Returning simulated timetable data.")

    return MOCK_TIMETABLE.copy()


# ============================================================
# 4. GEMINI FUNCTION DECLARATION
# ============================================================

function_declaration = types.FunctionDeclaration(
    name="get_timetable_summary",
    description=(
        "Retrieve a read-only timetable summary for a school "
        "on a specified date. Use conversation history to "
        "identify the school and date when already provided."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "school_id": types.Schema(
                type=types.Type.STRING,
                description="The school identifier.",
            ),
            "date": types.Schema(
                type=types.Type.STRING,
                description="Date in YYYY-MM-DD format.",
            ),
        },
        required=["school_id", "date"],
    ),
)

tool = types.Tool(
    function_declarations=[function_declaration]
)


# ============================================================
# 5. RETRY HELPER
# ============================================================

def get_error_status(error):

    status = getattr(error, "code", None)

    if status is None:
        status = getattr(error, "status_code", None)

    return status


def generate_with_retry(client, conversation, config):

    for attempt in range(len(RETRY_DELAYS) + 1):

        try:

            return client.models.generate_content(
                model=MODEL,
                contents=conversation,
                config=config,
            )

        except Exception as error:

            status_code = get_error_status(error)

            # Do not retry quota exhaustion or other client errors.
            if status_code not in RETRYABLE_STATUS_CODES:
                raise

            if attempt >= len(RETRY_DELAYS):
                print("\n[RETRY] Maximum retry attempts reached.")
                raise

            delay = RETRY_DELAYS[attempt]

            print(
                f"\n[RETRY] Gemini temporarily unavailable."
                f"\n[RETRY] HTTP status: {status_code}"
                f"\n[RETRY] Attempt {attempt + 1}/4"
                f"\n[RETRY] Waiting {delay} seconds..."
            )

            time.sleep(delay)

    raise RuntimeError("Gemini request failed after retries.")


# ============================================================
# 6. EXECUTE BACKEND FUNCTION
# ============================================================

def execute_function(function_call):

    function_name = function_call.name
    arguments = function_call.args or {}

    print("\n[FUNCTION CALL]")
    print("Function:", function_name)
    print("Arguments:", arguments)

    if function_name != "get_timetable_summary":
        raise ValueError(
            f"Unsupported function: {function_name}"
        )

    if not isinstance(arguments, dict):
        raise ValueError("Function arguments must be an object.")

    school_id = arguments.get("school_id")
    date = arguments.get("date")

    if not isinstance(school_id, str):
        raise ValueError("school_id must be a string.")

    if not isinstance(date, str):
        raise ValueError("date must be a string.")

    return get_timetable_summary(
        school_id=school_id,
        date=date,
    )


# ============================================================
# 7. SEND MESSAGE WITH CONVERSATION HISTORY
# ============================================================

def send_message(client, conversation, user_message):

    print("\n" + "-" * 65)
    print("USER:")
    print(user_message)

    conversation.append(
        types.Content(
            role="user",
            parts=[
                types.Part.from_text(text=user_message)
            ],
        )
    )

    # Allow multiple function-calling rounds.
    for round_number in range(MAX_FUNCTION_ROUNDS):

        config = types.GenerateContentConfig(
            temperature=0,
            max_output_tokens=512,
            tools=[tool],
            tool_config=types.ToolConfig(
                function_calling_config=(
                    types.FunctionCallingConfig(
                        mode="AUTO"
                    )
                )
            ),
        )

        response = generate_with_retry(
            client,
            conversation,
            config,
        )

        if not response.candidates:
            raise RuntimeError(
                "Gemini returned no response candidates."
            )

        # Preserve Gemini's response in conversation history.
        model_content = response.candidates[0].content

        if model_content is None:
            raise RuntimeError(
                "Gemini returned an empty response content."
            )

        conversation.append(model_content)

        function_calls = response.function_calls or []

        # ----------------------------------------------------
        # No function call: final conversational answer
        # ----------------------------------------------------

        if not function_calls:

            answer = (response.text or "").strip()

            if not answer:
                raise RuntimeError(
                    "Gemini returned an empty final response."
                )

            print("\nGEMINI:")
            print(answer)

            return answer

        # ----------------------------------------------------
        # Execute selected functions
        # ----------------------------------------------------

        print(
            f"\n[GEMINI] Function calling round "
            f"{round_number + 1}"
        )

        function_response_parts = []

        for function_call in function_calls:

            result = execute_function(function_call)

            function_response_parts.append(
                types.Part.from_function_response(
                    name=function_call.name,
                    response={
                        "result": result
                    },
                )
            )

        # Return execution results to Gemini.
        conversation.append(
            types.Content(
                role="user",
                parts=function_response_parts,
            )
        )

    raise RuntimeError(
        "Maximum function-calling rounds reached."
    )


# ============================================================
# 8. RESPONSE VALIDATION
# ============================================================

def validate_answer(answer, expected_number, keywords):

    normalized = answer.lower()

    has_number = re.search(
        rf"(?<!\d){expected_number}(?!\d)",
        normalized,
    ) is not None

    has_keyword = any(
        keyword.lower() in normalized
        for keyword in keywords
    )

    return has_number and has_keyword


# ============================================================
# 9. MAIN TEST
# ============================================================

def main():

    print("\n" + "=" * 65)
    print("SMARTSCHEDULE AI - MULTI-TURN CONVERSATION TEST")
    print("=" * 65)

    print("API key configured:", bool(API_KEY))
    print("Model:", MODEL)
    print("API version: v1beta")
    print("Test data: MOCK ONLY")
    print("Retry attempts: 4 maximum per request")

    if not API_KEY:

        print("\nERROR: GEMINI_API_KEY is missing.")
        sys.exit(1)

    client = None

    try:

        # ----------------------------------------------------
        # Initialize Gemini client
        # ----------------------------------------------------

        client = genai.Client(
            api_key=API_KEY,
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=API_TIMEOUT,
            ),
        )

        print("\n[STEP 1] Gemini client initialized.")

        # ----------------------------------------------------
        # Conversation history
        # ----------------------------------------------------

        conversation = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(
                        text=(
                            "You are SmartSchedule AI, a helpful "
                            "school timetable assistant. "
                            "Answer using the backend function "
                            "results. Never invent timetable data. "
                            "Use the existing conversation history "
                            "to understand follow-up questions. "
                            "This test uses simulated data only."
                        )
                    )
                ],
            )
        ]

        print("[STEP 2] Conversation history initialized.")

        # ----------------------------------------------------
        # TURN 1
        # ----------------------------------------------------

        print("\n\n========== TURN 1 ==========")

        answer1 = send_message(
            client,
            conversation,
            (
                "How many teachers are scheduled on "
                "2026-12-02 at school "
                "kankeyanodai_al_aqsha?"
            ),
        )

        # ----------------------------------------------------
        # TURN 2
        # ----------------------------------------------------

        print("\n\n========== TURN 2 ==========")

        answer2 = send_message(
            client,
            conversation,
            "How many lessons are scheduled?",
        )

        # ----------------------------------------------------
        # TURN 3
        # ----------------------------------------------------

        print("\n\n========== TURN 3 ==========")

        answer3 = send_message(
            client,
            conversation,
            "How many free periods are there?",
        )

        # ----------------------------------------------------
        # VALIDATION
        # ----------------------------------------------------

        print("\n\n" + "=" * 65)
        print("MULTI-TURN VALIDATION")
        print("=" * 65)

        checks = {
            "Teacher count (18)": validate_answer(
                answer1,
                18,
                ["teacher"],
            ),
            "Lesson count (42)": validate_answer(
                answer2,
                42,
                ["lesson"],
            ),
            "Free period count (6)": validate_answer(
                answer3,
                6,
                ["free period"],
            ),
        }

        all_passed = True

        for description, passed in checks.items():

            status = "PASSED" if passed else "FAILED"

            print(f"[{status}] {description}")

            if not passed:
                all_passed = False

        print(
            "\nConversation messages stored:",
            len(conversation),
        )

        if all_passed:

            print("\nRESULT: PASSED")
            print(
                "Multi-turn conversation test completed successfully."
            )

        else:

            print("\nRESULT: FAILED")
            print(
                "Some expected information was missing "
                "from the responses."
            )

            sys.exit(1)

    except Exception as error:

        print("\n" + "=" * 65)
        print("ERROR DIAGNOSTICS")
        print("=" * 65)

        print("RESULT: FAILED")
        print("Error type:", type(error).__name__)
        print("Error:", str(error))

        sys.exit(1)

    finally:

        if client is not None:

            try:
                client.close()
            except Exception:
                pass

        print("\n" + "=" * 65)
        print("TEST FINISHED")
        print("=" * 65)


# ============================================================
# 10. ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
