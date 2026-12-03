import json
import logging

import httpx
from google import genai
from google.genai import types
from google.genai._interactions_errors import APIError
from pydantic import ValidationError

from app.config import Gemini_ai_api_key, OLLAMA_BASE_URL, OLLAMA_MODEL
from app.models.models import AnalysisResult, ClauseAnalysis, RiskFlag
from app.service.prompt import (
    CONTRACT_ANALYSIS_PROMPT,
    OLLAMA_CONTRACT_ANALYSIS_PROMPT,
)

logger = logging.getLogger(__name__)

GEMINI_REQUEST_TIMEOUT_MS = 30_000
OLLAMA_READ_TIMEOUT_SECONDS = 300.0


class AnalysisProvidersUnavailableError(Exception):
    """Raised when neither Gemini nor Ollama can complete an analysis."""


async def _generate_with_gemini(prompt: str) -> str:
    """Send the prompt to Gemini and return its generated analysis text."""
    client = genai.Client(
        api_key=Gemini_ai_api_key,
        http_options=types.HttpOptions(
            timeout=GEMINI_REQUEST_TIMEOUT_MS,
            retry_options=types.HttpRetryOptions(attempts=1),
        ),
    )
    async_client = client.aio
    try:
        # Disable SDK retries so a failed primary request reaches the Ollama fallback promptly.
        interaction = await async_client.interactions.create(
            model="gemini-3.5-flash",
            input=prompt,
        )
    finally:
        await async_client.aclose()

    if not interaction.output_text:
        raise ValueError("Gemini returned an empty analysis.")
    return interaction.output_text


async def _generate_with_ollama(prompt: str) -> str:
    """Generate analysis with Ollama and combine its streamed response chunks."""
    async with httpx.AsyncClient(
        timeout=httpx.Timeout(
            connect=10.0,
            read=OLLAMA_READ_TIMEOUT_SECONDS,
            write=30.0,
            pool=10.0,
        )
    ) as client:
        async with client.stream(
            "POST",
            f"{OLLAMA_BASE_URL.rstrip('/')}/api/generate",
            json={
                "model": OLLAMA_MODEL,
                "prompt": prompt,
                "format": "json",
                "stream": True,
                "options": {
                    "num_ctx": 8192,
                    "num_predict": 900,
                    "temperature": 0.1,
                },
            },
        ) as response:
            response.raise_for_status()
            response_parts = []
            # Ollama sends newline-delimited JSON chunks; join their text for JSON validation.
            async for line in response.aiter_lines():
                if not line:
                    continue
                chunk = json.loads(line)
                if not isinstance(chunk, dict):
                    raise ValueError("Ollama returned an invalid response.")
                if chunk.get("error"):
                    raise ValueError("Ollama reported a generation error.")
                response_part = chunk.get("response", "")
                if not isinstance(response_part, str):
                    raise ValueError("Ollama returned an invalid response.")
                response_parts.append(response_part)
                if chunk.get("done"):
                    break

    response_text = "".join(response_parts)
    if not response_text.strip():
        raise ValueError("Ollama returned an empty analysis.")
    return response_text


def _parse_analysis_result(
    contract_id: int,
    response_text: str,
) -> AnalysisResult:
    """Parse provider JSON and validate it against the analysis data models."""
    raw_text = response_text.strip()
    # Some models wrap otherwise-valid JSON in Markdown fences.
    if raw_text.startswith("```"):
        raw_text = raw_text.split("\n", 1)[-1]
    if raw_text.endswith("```"):
        raw_text = raw_text[:-3]

    analysis_data = json.loads(raw_text.strip())
    if not isinstance(analysis_data, dict):
        raise ValueError("The model response must be a JSON object.")

    return AnalysisResult(
        contract_id=contract_id,
        summary=analysis_data.get("summary", ""),
        contract_type=analysis_data.get("contract_type", "Unknown"),
        key_clauses=[
            ClauseAnalysis(**clause)
            for clause in analysis_data.get("key_clauses", [])
        ],
        risk_flags=[
            RiskFlag(**risk)
            for risk in analysis_data.get("risk_flags", [])
        ],
        overall_risk_level=analysis_data.get("overall_risk_level", "low"),
        recommendations=analysis_data.get("recommendations", []),
    )


async def analyze_contract(
    contract_id: int,
    text_content: str,
) -> AnalysisResult:
    """Analyze contract text, trying Gemini first and Ollama as a fallback."""
    # Limit the text sent to either provider to keep each request bounded.
    prompt = CONTRACT_ANALYSIS_PROMPT.format(
        contract_text=text_content[:15000]
    )

    # A configured Gemini key enables Gemini as the primary provider.
    if Gemini_ai_api_key:
        try:
            response_text = await _generate_with_gemini(prompt)
            return _parse_analysis_result(contract_id, response_text)
        except (APIError, TypeError, ValueError, ValidationError) as exc:
            # Log the failure type without logging contract text or provider response.
            logger.warning(
                "Gemini analysis failed; falling back to Ollama (%s).",
                type(exc).__name__,
            )

    try:
        # Use Ollama's compact prompt when Gemini is unavailable or fails.
        ollama_prompt = OLLAMA_CONTRACT_ANALYSIS_PROMPT.format(
            contract_text=text_content[:15000]
        )
        response_text = await _generate_with_ollama(ollama_prompt)
        return _parse_analysis_result(contract_id, response_text)
    except (httpx.HTTPError, TypeError, ValueError, ValidationError) as exc:
        logger.error(
            "Ollama analysis failed (%s).",
            type(exc).__name__,
        )
        raise AnalysisProvidersUnavailableError(
            "Gemini analysis failed and Ollama could not complete the fallback."
        ) from exc