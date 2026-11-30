"""Read-only Google model-access diagnostic. No inference or drawing upload."""
from .gemini_provider import DEFAULT_MODEL, safe_api_error, settings


def main() -> int:
    from google import genai
    from google.genai import types
    config = settings()
    key = config.get("GEMINI_API_KEY", "")
    if not key:
        print("No Google key configured. Run scripts/configure_gemini.py locally.")
        return 1
    model = config.get("GEMINI_MODEL", DEFAULT_MODEL)
    print(f"Configured model: {model}")
    print("Checking model metadata only. No drawing upload or generation request.")
    try:
        with genai.Client(api_key=key, http_options=types.HttpOptions(timeout=20000, retry_options=types.HttpRetryOptions(attempts=1))) as client:
            models = []
            for item in client.models.list(config={"page_size": 100}):
                if item.name:
                    models.append(item.name.removeprefix("models/"))
                if len(models) >= 100:
                    break
    except Exception as error:
        print(safe_api_error(error, key))
        return 1
    print("Google key accepted for model listing.")
    print("Configured model listed: " + str(model in models))
    print("Available Gemini model IDs: " + ", ".join(m for m in models if m.startswith("gemini-")))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
