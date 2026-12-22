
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

# Load environment variables from backend .env
load_dotenv(BASE_DIR / ".env", override=True)

API_KEY = os.getenv("GEMINI_API_KEY")
MODEL = os.getenv("GEMINI_MODEL", "gemini-3.1-pro-preview")

EXPECTED_RESPONSE = "SmartSchedule AI connection successful."

API_TIMEOUT = 120_000

# ============================================================
# GEMINI CONNECTION TEST
# ============================================================


def main():

    print("\n" + "=" * 60)
    print("SMARTSCHEDULE AI - GEMINI CONNECTION TEST")
    print("=" * 60)

    print("API key configured:", bool(API_KEY))
    print("Model:", MODEL)
    print("API version: v1beta")
    print("Request timeout:", f"{API_TIMEOUT // 1000} seconds")

    # --------------------------------------------------------
    # Validate API key
    # --------------------------------------------------------

    if not API_KEY:
        print("\nERROR: GEMINI_API_KEY is missing.")
        print("Check your backend .env file.")
        sys.exit(1)

    client = None

    try:

        # ----------------------------------------------------
        # Initialize Gemini client
        # ----------------------------------------------------

        client = genai.Client(
    api_key=API_KEY,
    http_options=types.HttpOptions(
        timeout=API_TIMEOUT,
    ),
)
       

        print("\nGemini client initialized successfully.")
        print("Sending request to Gemini...")

        # ----------------------------------------------------
        # Generate content
        # ----------------------------------------------------

        response = client.models.generate_content(
            model=MODEL,
            contents=(
                "Return exactly this sentence, without quotation marks: "
                "SmartSchedule AI connection successful."
            ),
            config=types.GenerateContentConfig(
                temperature=0,
                max_output_tokens=256,
            ),
        )

        # ----------------------------------------------------
        # Display response
        # ----------------------------------------------------

        print("\n" + "-" * 60)
        print("RESPONSE DETAILS")
        print("-" * 60)

        response_text = response.text or ""

        print("Response text:", repr(response_text))

        if response.candidates:

            for index, candidate in enumerate(response.candidates):

                print(
                    f"Candidate {index + 1} finish reason:",
                    candidate.finish_reason,
                )

        else:
            print("No response candidates returned.")

        # ----------------------------------------------------
        # Validate response
        # ----------------------------------------------------

        print("\n" + "-" * 60)
        print("VALIDATION")
        print("-" * 60)

        if response_text.strip() == EXPECTED_RESPONSE:

            print("RESULT: PASSED")
            print("Gemini generated the expected response.")
            print("API connection is working.")

            sys.exit(0)

        elif response_text.strip():

            print("RESULT: INCOMPLETE / UNEXPECTED RESPONSE")
            print("Gemini responded, but the response did not match.")

            sys.exit(1)

        else:

            print("RESULT: FAILED")
            print("Gemini returned no readable response.")

            sys.exit(1)

    except Exception as error:

        # ----------------------------------------------------
        # Error diagnostics
        # ----------------------------------------------------

        print("\n" + "-" * 60)
        print("ERROR DIAGNOSTICS")
        print("-" * 60)

        print("RESULT: FAILED")
        print("Error type:", type(error).__name__)
        print("Error:", str(error))

        status_code = getattr(error, "code", None)

        if status_code is None:
            status_code = getattr(error, "status_code", None)

        if status_code is not None:
            print("HTTP status code:", status_code)

        print("\nPossible causes:")

        print("- Model name is incorrect or unavailable.")
        print("- Model does not support generateContent.")
        print("- Temporary Gemini API service issue.")
        print("- API project or model access restrictions.")
        print("- API version compatibility issue.")

        sys.exit(1)

    finally:

        # ----------------------------------------------------
        # Cleanup
        # ----------------------------------------------------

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
