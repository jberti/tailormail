"""Google Gemini implementation of the provider interface (Interactions API over REST, no SDK).

Request shape: https://aistudio.google.com/docs/function-calling (``tool_choice`` with mode ``any`` forces the
``write_email`` function call). ``store`` is false so Google does not keep the interaction for later turns.
"""

import httpx
from pydantic import ValidationError

from app.services.agent.anthropic import TOOL, render_user_message
from app.services.agent.base import GeneratedEmail, ProviderError

DEFAULT_BASE_URL = "https://generativelanguage.googleapis.com"
API_REVISION = "2026-05-20"
# Gemini 4 models think before answering, and thinking counts against the output budget.
THINKING_HEADROOM = 2048

WRITE_EMAIL_FUNCTION = {
    "type": "function",
    "name": TOOL["name"],
    "description": TOOL["description"],
    "parameters": TOOL["input_schema"],
}


class GeminiProvider:
    def __init__(
        self,
        token: str,
        model: str,
        base_url: str = DEFAULT_BASE_URL,
        client: httpx.Client | None = None,
    ) -> None:
        self.model = model
        self._token = token
        self._base = base_url.rstrip("/")
        self._client = client or httpx.Client(timeout=60.0)

    def _headers(self) -> dict[str, str]:
        return {
            "x-goog-api-key": self._token,
            "Content-Type": "application/json",
            "Api-Revision": API_REVISION,
        }

    def _translate(self, response: httpx.Response) -> ProviderError:
        try:
            error = response.json().get("error", {})
        except ValueError:
            error = {}
        status_text = str(error.get("status", ""))
        reasons = {str(d.get("reason", "")) for d in error.get("details", []) if isinstance(d, dict)}
        code = response.status_code
        # An invalid key comes back as 400 INVALID_ARGUMENT with reason API_KEY_INVALID.
        if (
            code == 401
            or "API_KEY_INVALID" in reasons
            or "API key not valid" in str(error.get("message", ""))
        ):
            return ProviderError("Google rejected the Gemini API key (invalid or revoked).", retryable=False)
        if code == 403 or status_text == "PERMISSION_DENIED":
            return ProviderError(
                "The Gemini API key has no permission for this model or API (is the Gemini API enabled?).",
                retryable=False,
            )
        if code == 404:
            return ProviderError(
                f"Model '{self.model}' was not found for this Gemini API key.", retryable=False
            )
        if code == 429:
            return ProviderError("Gemini rate limit or free-tier quota reached.", retryable=True)
        if code >= 500:
            return ProviderError(f"Gemini error {code}.", retryable=True)
        if code == 400:
            message = str(error.get("message", ""))[:200] or "bad request"
            return ProviderError(f"Gemini rejected the request: {message}", retryable=False)
        return ProviderError(f"Gemini error {code}.", retryable=code >= 500)

    def _post(self, path: str, body: dict) -> dict:
        try:
            response = self._client.post(f"{self._base}{path}", json=body, headers=self._headers())
        except httpx.HTTPError:
            raise ProviderError("Could not reach Gemini (network or timeout).", retryable=True) from None
        if response.status_code >= 400:
            raise self._translate(response)
        try:
            return response.json()
        except ValueError:
            raise ProviderError("Gemini returned a response that is not JSON.") from None

    def generate(self, *, system: str, payload: dict, max_tokens: int) -> GeneratedEmail:
        body = {
            "model": self.model,
            "store": False,
            "system_instruction": system,
            "input": render_user_message(payload),
            "tools": [WRITE_EMAIL_FUNCTION],
            "generation_config": {
                "max_output_tokens": max_tokens + THINKING_HEADROOM,
                "tool_choice": {"allowed_tools": {"mode": "any", "tools": [TOOL["name"]]}},
            },
        }
        result = self._post("/v1beta/interactions", body)
        for step in result.get("steps") or []:
            if step.get("type") == "function_call" and step.get("name") == TOOL["name"]:
                arguments = step.get("arguments")
                if not isinstance(arguments, dict):
                    raise ProviderError("The model returned the email in an unexpected format.")
                try:
                    return GeneratedEmail.model_validate(arguments)
                except ValidationError as exc:
                    err = exc.errors()[0]
                    where = ".".join(str(p) for p in err["loc"])
                    raise ProviderError(
                        f"The model returned an invalid email: {where}: {err['msg']}"
                    ) from None
        status = result.get("status")
        if status and status != "completed":
            raise ProviderError(f"Gemini did not finish the response (status {status}).")
        raise ProviderError("The model did not return an email.")

    def verify(self) -> None:
        """Reads the model's metadata: checks the key and the model name without spending tokens."""
        try:
            response = self._client.get(f"{self._base}/v1beta/models/{self.model}", headers=self._headers())
        except httpx.HTTPError:
            raise ProviderError("Could not reach Gemini (network or timeout).", retryable=True) from None
        if response.status_code >= 400:
            raise self._translate(response)
