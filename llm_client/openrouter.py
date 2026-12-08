"""OpenRouter transport using the OpenAI-compatible Chat Completions API."""

from contextlib import contextmanager

from httpx import Client
from openai import APIConnectionError, APIError, APIStatusError, OpenAI


BASE_URL = "https://openrouter.ai/api/v1"


class ProviderError(RuntimeError):
    def __init__(self, status: str, retryable: bool = False):
        super().__init__(status)
        self.status = status
        self.retryable = retryable


class OpenRouterAdapter:
    def __init__(self, base_url, api_key, timeout):
        self.base_url = base_url.rstrip("/")
        if self.base_url != BASE_URL:
            raise ValueError("LLM_BASE_URL phải trỏ tới API HTTPS của OpenRouter.")
        self.api_key = api_key
        self.timeout = timeout

    @staticmethod
    def options(purpose, options):
        response_format = options.get("response_format")
        if response_format and response_format.get("type") == "json_object" and "schema" in response_format:
            options = {**options, "response_format": {
                "type": "json_schema",
                "json_schema": {"name": purpose, "strict": True, "schema": response_format["schema"]},
            }}
        return options

    @contextmanager
    def connection(self):
        with Client(timeout=self.timeout, trust_env=False, follow_redirects=False) as http:
            with OpenAI(base_url=self.base_url, api_key=self.api_key, timeout=self.timeout, max_retries=0,
                        http_client=http) as sdk:
                yield sdk.chat.completions

    def complete(self, connection, model, messages, options):
        try:
            response = connection.create(
                model=model, messages=messages, **options,
                extra_body={"provider": {"require_parameters": True, "data_collection": "deny"}},
            )
        except APIStatusError as error:
            status = error.status_code
            raise ProviderError(f"http_{status}", status == 429 or status >= 500) from None
        except APIConnectionError:
            raise ProviderError("unavailable") from None
        except (APIError, ValueError):
            raise ProviderError("invalid_response") from None

        try:
            choice = response.choices[0]
            if choice.finish_reason == "length":
                raise ProviderError("truncated")
            output = choice.message.content
            usage = {name: getattr(response.usage, name, 0) for name in
                     ("prompt_tokens", "completion_tokens", "total_tokens")}
            if (choice.finish_reason != "stop" or not isinstance(output, str) or not output.strip()
                    or not isinstance(response.model, str) or not response.model.strip()
                    or not all(type(value) is int and value >= 0 for value in usage.values())):
                raise ValueError
            return output, response.model, usage, response.id
        except (ValueError, AttributeError, IndexError, TypeError):
            raise ProviderError("invalid_response") from None
