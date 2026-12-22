
import os
import sys
import json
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


# ============================================================
# 2. MOCK BACKEND FUNCTION
# ============================================================
# IMPORTANT:
# This is a simulated backend function.
# It does NOT connect to MongoDB or modify real timetable data.
# ============================================================

def get_timetable_summary(school_id: str, date: str) -> dict:

    print("\n[BACKEND] Executing get_timetable_summary()")

    if not isinstance(school_id, str) or not school_id.strip():
        raise ValueError("Invalid school_id.")

    if not isinstance(date, str):
        raise ValueError("Invalid date.")

    try:
        datetime.strptime(date, "%Y-%m-%d")
    except ValueError:
        raise ValueError("Date must use YYYY-MM-DD format.")

    if school_id != SCHOOL_ID:
        raise ValueError("School not found.")

    print("[BACKEND] School ID:", school_id)
    print("[BACKEND] Date:", date)

    # Simulated timetable response
    result = {
        "school_id": school_id,
        "date": date,
        "status": "success",
        "is_mock_data": True,
        "summary": {
            "total_lessons": 42,
            "total_teachers": 18,
            "scheduled_classes": 7,
            "free_periods": 6,
        },
        "message": (
            "This is simulated timetable information "
            "for testing Gemini function execution."
        ),
    }

    print("[BACKEND] Function executed successfully.")

    return result


# ============================================================
# 3. GEMINI FUNCTION DECLARATION
# ============================================================

get_timetable_summary_declaration = types.FunctionDeclaration(
    name="get_timetable_summary",
    description=(
        "Retrieve a read-only summary of a school's timetable "
        "for a specified date."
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
    function_declarations=[
        get_timetable_summary_declaration
    ]
)


# ============================================================
# 4. FUNCTION EXECUTION ROUTER
# ============================================================

def execute_function(function_call):

    function_name = function_call.name
    arguments = function_call.args or {}

    print("\n[FUNCTION CALL]")
    print("Function:", function_name)
    print("Arguments:", arguments)

    if function_name == "get_timetable_summary":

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

    raise ValueError(f"Unsupported function: {function_name}")


# ============================================================
# 5. MAIN GEMINI FUNCTION EXECUTION TEST
# ============================================================

def main():

    print("\n" + "=" * 65)
    print("SMARTSCHEDULE AI - FUNCTION EXECUTION TEST")
    print("=" * 65)

    print("API key configured:", bool(API_KEY))
    print("Model:", MODEL)
    print("Test mode: MOCK DATA ONLY")

    if not API_KEY:
        print("\nERROR: GEMINI_API_KEY is missing.")
        sys.exit(1)

    client = None

    try:

        # ----------------------------------------------------
        # Initialize Gemini
        # ----------------------------------------------------

        client = genai.Client(
            api_key=API_KEY,
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=120_000,
            ),
        )

        print("\n[STEP 1] Gemini client initialized.")

        # ----------------------------------------------------
        # Send initial user message
        # ----------------------------------------------------

        user_message = (
            "Find the timetable summary for school "
            f"{SCHOOL_ID} on {TEST_DATE}. "
            "Use the get_timetable_summary function."
        )

        conversation = [
            types.Content(
                role="user",
                parts=[
                    types.Part.from_text(text=user_message)
                ],
            )
        ]

        print("\n[STEP 2] Sending user request to Gemini...")

        first_response = client.models.generate_content(
            model=MODEL,
            contents=conversation,
            config=types.GenerateContentConfig(
                temperature=0,
                max_output_tokens=512,
                tools=[tool],
                tool_config=types.ToolConfig(
                    function_calling_config=(
                        types.FunctionCallingConfig(
                            mode="ANY"
                        )
                    )
                ),
            ),
        )

        # ----------------------------------------------------
        # Check function call
        # ----------------------------------------------------

        function_calls = first_response.function_calls or []

        if not function_calls:

            print("\nRESULT: FAILED")
            print("Gemini did not select a function.")
            print("Response:", first_response.text)

            sys.exit(1)

        print("\n[STEP 3] Gemini selected a function.")

        # Preserve Gemini's function-call response
        conversation.append(first_response.candidates[0].content)

        # ----------------------------------------------------
        # Execute selected backend functions
        # ----------------------------------------------------

        function_response_parts = []

        for function_call in function_calls:

            function_result = execute_function(function_call)

            function_response_parts.append(
                types.Part.from_function_response(
                    name=function_call.name,
                    response={
                        "result": function_result
                    },
                )
            )

        print("\n[STEP 4] Backend function execution completed.")

        # ----------------------------------------------------
        # Send function result back to Gemini
        # ----------------------------------------------------

        conversation.append(
            types.Content(
                role="user",
                parts=function_response_parts,
            )
        )

        print("\n[STEP 5] Sending backend result to Gemini...")

        final_response = client.models.generate_content(
            model=MODEL,
            contents=conversation,
            config=types.GenerateContentConfig(
                temperature=0.2,
                max_output_tokens=512,
                tools=[tool],
            ),
        )

        final_text = (final_response.text or "").strip()

        if not final_text:

            print("\nRESULT: FAILED")
            print("Gemini did not generate a final text response.")

            sys.exit(1)

        # ----------------------------------------------------
        # Display final response
        # ----------------------------------------------------

        print("\n" + "=" * 65)
        print("FINAL GEMINI RESPONSE")
        print("=" * 65)

        print(final_text)

        # ----------------------------------------------------
        # Final validation
        # ----------------------------------------------------

        print("\n" + "=" * 65)
        print("VALIDATION")
        print("=" * 65)

        print("[PASSED] Gemini selected a backend function.")
        print("[PASSED] Backend function executed.")
        print("[PASSED] Function result returned to Gemini.")
        print("[PASSED] Gemini generated a final response.")

        print("\nRESULT: PASSED")
        print("Complete function execution cycle is working.")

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
# 6. ENTRY POINT
# ============================================================

if __name__ == "__main__":
    main()
