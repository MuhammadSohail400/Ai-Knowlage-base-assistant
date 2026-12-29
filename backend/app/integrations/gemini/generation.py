from collections.abc import Iterator

from google import genai
from google.genai import types
from pydantic import SecretStr


class GenerationConfigurationError(RuntimeError):
    pass


class GeminiGenerationClient:
    def __init__(
        self,
        api_key: SecretStr | str,
        model: str,
        max_output_tokens: int = 1_024,
        timeout_seconds: int = 60,
    ) -> None:
        secret = api_key.get_secret_value() if isinstance(api_key, SecretStr) else api_key
        if not secret:
            raise GenerationConfigurationError("Gemini API key is not configured")
        self.model = model
        self.max_output_tokens = max_output_tokens
        self.timeout_seconds = timeout_seconds
        self.client = genai.Client(api_key=secret)

    def generate(self, prompt: str) -> str:
        response = self.client.models.generate_content(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=self.max_output_tokens,
                temperature=0,
                http_options=types.HttpOptions(timeout=self.timeout_seconds * 1000),
            ),
        )
        return (response.text or "").strip()

    def stream(self, prompt: str) -> Iterator[str]:
        for chunk in self.client.models.generate_content_stream(
            model=self.model,
            contents=prompt,
            config=types.GenerateContentConfig(
                max_output_tokens=self.max_output_tokens,
                temperature=0,
                http_options=types.HttpOptions(timeout=self.timeout_seconds * 1000),
            ),
        ):
            text = chunk.text
            if text:
                yield text
