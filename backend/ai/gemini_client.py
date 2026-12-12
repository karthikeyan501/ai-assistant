"""Official Google GenAI SDK wrapper for Gemini chat, tool calling, and text generation."""

import logging
from typing import Any, Dict, Iterator, List, Optional

from google import genai
from google.genai import types

from backend.config import get_settings

logger = logging.getLogger(__name__)


class GeminiServiceError(Exception):
    """Raised when the Gemini API is unconfigured or returns an upstream failure."""


class GeminiClient:
    """Thin, safe wrapper around the official google-genai SDK."""

    def __init__(self, api_key: Optional[str] = None, model: Optional[str] = None):
        settings = get_settings()
        self.api_key = api_key if api_key is not None else settings.GEMINI_API_KEY
        self.model = model or settings.GEMINI_MODEL
        self._client: Optional[genai.Client] = None

    def _get_client(self) -> genai.Client:
        if not self.api_key or self.api_key.startswith("your-"):
            raise GeminiServiceError(
                "GEMINI_API_KEY is not configured. Please set a valid Gemini API key in your .env file."
            )
        if self._client is None:
            self._client = genai.Client(api_key=self.api_key)
        return self._client

    def generate_text(
        self,
        prompt: str,
        *,
        system_instruction: Optional[str] = None,
        temperature: float = 0.3,
    ) -> str:
        """Generate a plain text response from Gemini."""
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        )
        try:
            response = client.models.generate_content(
                model=self.model,
                contents=prompt,
                config=config,
            )
            return (response.text or "").strip()
        except Exception as exc:
            logger.error("Gemini generate_text error: %s", exc)
            raise GeminiServiceError(f"Gemini API request failed: {exc}") from exc

    def generate_with_tools(
        self,
        contents: List[types.Content],
        *,
        system_instruction: str,
        function_declarations: List[Dict[str, Any]],
        temperature: float = 0.2,
    ) -> types.GenerateContentResponse:
        """Run a Gemini generation turn with structured function declarations."""
        client = self._get_client()
        decls = [types.FunctionDeclaration(**fd) for fd in function_declarations]
        tool = types.Tool(function_declarations=decls)
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            tools=[tool],
            temperature=temperature,
        )
        try:
            return client.models.generate_content(
                model=self.model,
                contents=contents,
                config=config,
            )
        except Exception as exc:
            logger.error("Gemini generate_with_tools error: %s", exc)
            raise GeminiServiceError(f"Gemini API request failed: {exc}") from exc

    def stream_text(
        self,
        contents: List[types.Content] | str,
        *,
        system_instruction: Optional[str] = None,
        temperature: float = 0.3,
    ) -> Iterator[str]:
        """Stream text chunks from Gemini."""
        client = self._get_client()
        config = types.GenerateContentConfig(
            system_instruction=system_instruction,
            temperature=temperature,
        )
        try:
            for chunk in client.models.generate_content_stream(
                model=self.model,
                contents=contents,
                config=config,
            ):
                if getattr(chunk, "text", None):
                    yield chunk.text
        except Exception as exc:
            logger.error("Gemini stream_text error: %s", exc)
            raise GeminiServiceError(f"Gemini streaming request failed: {exc}") from exc
