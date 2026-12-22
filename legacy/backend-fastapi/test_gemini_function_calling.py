
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from google import genai
from google.genai import types


# ============================================================
# CONFIGURATION
# ============================================================

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env", override=True)

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.5-flash-lite")


# ============================================================
# DEFINE A TEST FUNCTION
# ============================================================

get_timetable_summary = types.FunctionDeclaration(
    name="get_timetable_summary",
    description=(
        "Retrieve a summary of a school's timetable "
        "for a specified date."
    ),
    parameters=types.Schema(
        type=types.Type.OBJECT,
        properties={
            "school_id": types.Schema(
                type=types.Type.STRING,
                description="The school identifier."
            ),
            "date": types.Schema(
                type=types.Type.STRING,
                description="Date in YYYY-MM-DD format."
            ),
        },
        required=["school_id", "date"],
    ),
)

tool = types.Tool(
    function_declarations=[get_timetable_summary]
)


# ============================================================
# MAIN TEST
# ============================================================

def main():

    print("\n" + "=" * 60)
    print("SMARTSCHEDULE AI - FUNCTION CALLING TEST")
    print("=" * 60)

    print("API key configured:", bool(API_KEY))
    print("Model:", MODEL)

    if not API_KEY:
        print("ERROR: GEMINI_API_KEY is missing.")
        sys.exit(1)

    client = None

    try:

        client = genai.Client(
            api_key=API_KEY,
            http_options=types.HttpOptions(
                api_version="v1beta",
                timeout=120_000,
            ),
        )

        print("\nGemini client initialized.")
        print("Sending function calling request...")

        response = client.models.generate_content(
            model=MODEL,
            contents=(
                "Find the timetable summary for school "
                "kankeyanodai_al_aqsha on 2026-12-02. "
                "You must use the get_timetable_summary function."
            ),
            config=types.GenerateContentConfig(
                temperature=0,
                max_output_tokens=512,
                tools=[tool],
                tool_config=types.ToolConfig(
                    function_calling_config=types.FunctionCallingConfig(
                        mode="ANY"
                    )
                ),
            ),
        )

        print("\n" + "-" * 60)
        print("FUNCTION CALL RESULTS")
        print("-" * 60)

        function_calls = response.function_calls or []

        if not function_calls:
            print("RESULT: FAILED")
            print("Gemini did not return a function call.")
            print("Response:", response.text)
            sys.exit(1)

        for index, function_call in enumerate(function_calls, start=1):

            print(f"\nFunction call {index}")
            print("Function name:", function_call.name)
            print("Arguments:", function_call.args)

            if function_call.name != "get_timetable_summary":
                print("Unexpected function name.")

        if any(
            call.name == "get_timetable_summary"
            for call in function_calls
        ):
            print("\nRESULT: PASSED")
            print("Gemini successfully selected a backend function.")
            print("Function calling is working.")

        else:
            print("\nRESULT: FAILED")
            print("Expected function was not selected.")
            sys.exit(1)

    except Exception as error:

        print("\nRESULT: FAILED")
        print("Error type:", type(error).__name__)
        print("Error:", str(error))
        sys.exit(1)

    finally:

        if client is not None:
            try:
                client.close()
            except Exception:
                pass

        print("\n" + "=" * 60)
        print("TEST FINISHED")
        print("=" * 60)


if __name__ == "__main__":
    main()
