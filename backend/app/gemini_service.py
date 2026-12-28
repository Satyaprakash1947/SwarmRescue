"""Real Gemini API integration using the unified google-genai SDK."""

import json
import re
import time
from google import genai
from google.genai import errors as genai_errors
from google.genai import types
from app.config import Settings
from app.models import (
    IncidentAnalysisResponse,
    IncidentAnalysisSchema,
    SwarmTelemetryBatch,
)

MAX_API_ATTEMPTS = 3
BASE_BACKOFF_SECONDS = 1.0

SYSTEM_INSTRUCTION = (
    "You are an autonomous robotics incident commander AI for SwarmRescue. "
    "Analyze synthetic multi-robot disaster telemetry and return a structured, "
    "evidence-based incident assessment. Reference exact robot IDs and sensor "
    "values from the telemetry. Never fabricate sensor readings that are not "
    "present, and explicitly note any uncertainty or degraded robot conditions."
)


class GeminiConfigurationError(RuntimeError):
    """Raised when GEMINI_API_KEY is missing or invalid."""


class GeminiUpstreamError(RuntimeError):
    """Raised when the Gemini API call fails."""


def redact_credentials(message: str, api_key: str = "") -> str:
    """Redact API keys or bearer tokens from any error string before returning or logging."""
    redacted = message
    if api_key:
        redacted = redacted.replace(api_key, "[REDACTED_API_KEY]")
    redacted = re.sub(r"(AIza[0-9A-Za-z_-]{10,}|AQ\.[0-9A-Za-z_-]{10,})", "[REDACTED_API_KEY]", redacted)
    redacted = re.sub(r"(key=)[^&\s\"']+", r"\1[REDACTED]", redacted, flags=re.IGNORECASE)
    return redacted


def verify_model_availability(settings: Settings) -> dict:
    """Verify configured Gemini model availability via client.models.list()."""
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        raise GeminiConfigurationError("GEMINI_API_KEY is not configured in backend/.env.")

    client = genai.Client(api_key=settings.gemini_api_key)
    try:
        available_models = [
            m.name.removeprefix("models/")
            for m in client.models.list()
            if getattr(m, "name", None)
        ]
    except Exception as exc:
        safe_msg = redact_credentials(str(exc), settings.gemini_api_key)
        raise GeminiUpstreamError(
            f"Failed to list Gemini models ({type(exc).__name__}): {safe_msg}"
        ) from exc

    return {
        "configured_model": settings.gemini_model,
        "available": settings.gemini_model in available_models,
        "total_models_listed": len(available_models),
    }


def analyze_swarm_telemetry(
    batch: SwarmTelemetryBatch, settings: Settings
) -> IncidentAnalysisResponse:
    """Send 3-robot telemetry to Gemini with up to 3 attempts and exponential backoff."""
    if not settings.gemini_api_key or settings.gemini_api_key == "your_gemini_api_key_here":
        raise GeminiConfigurationError(
            "GEMINI_API_KEY is not configured in backend/.env."
        )

    client = genai.Client(api_key=settings.gemini_api_key)
    telemetry_json = json.dumps(batch.model_dump(), indent=2)
    prompt = (
        "Analyze the following SYNTHETIC_SIMULATION telemetry from 3 rescue robots "
        "and produce a structured incident analysis.\n\n"
        f"Telemetry:\n{telemetry_json}"
    )

    last_exc: Exception | None = None
    response = None
    for attempt in range(MAX_API_ATTEMPTS):
        try:
            response = client.models.generate_content(
                model=settings.gemini_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                    temperature=0.2,
                    response_mime_type="application/json",
                    response_schema=IncidentAnalysisSchema,
                ),
            )
            break
        except genai_errors.ServerError as exc:
            last_exc = exc
            if attempt < MAX_API_ATTEMPTS - 1 and getattr(exc, "code", None) in (500, 502, 503, 504):
                time.sleep(BASE_BACKOFF_SECONDS * (2**attempt))
                continue
            safe_msg = redact_credentials(str(exc), settings.gemini_api_key)
            raise GeminiUpstreamError(
                f"Gemini API request failed ({type(exc).__name__}): {safe_msg}"
            ) from exc
        except Exception as exc:
            safe_msg = redact_credentials(str(exc), settings.gemini_api_key)
            raise GeminiUpstreamError(
                f"Gemini API request failed ({type(exc).__name__}): {safe_msg}"
            ) from exc

    if response is None:
        safe_msg = redact_credentials(str(last_exc), settings.gemini_api_key)
        raise GeminiUpstreamError(
            f"Gemini API request failed after {MAX_API_ATTEMPTS} attempts: {safe_msg}"
        )

    if response.parsed is not None:
        parsed = (
            response.parsed
            if isinstance(response.parsed, IncidentAnalysisSchema)
            else IncidentAnalysisSchema.model_validate(response.parsed)
        )
    elif response.text:
        parsed = IncidentAnalysisSchema.model_validate_json(response.text)
    else:
        raise GeminiUpstreamError("Gemini API returned an empty response.")

    return IncidentAnalysisResponse(
        simulation_label="SYNTHETIC_SIMULATION",
        incident_id=batch.incident_id,
        model_used=settings.gemini_model,
        analysis=parsed,
    )
