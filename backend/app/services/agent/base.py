from typing import Protocol

from pydantic import BaseModel, Field, field_validator


class GeneratedEmail(BaseModel):
    subject: str = Field(min_length=1, max_length=150)
    body_html: str = Field(min_length=1)

    @field_validator("subject")
    @classmethod
    def _one_line(cls, v: str) -> str:
        v = v.strip()
        if not v or "\n" in v or "\r" in v:
            raise ValueError("subject must be a single non-empty line")
        return v

    @field_validator("body_html")
    @classmethod
    def _not_blank(cls, v: str) -> str:
        if not v.strip():
            raise ValueError("body must not be empty")
        return v


class ProviderError(Exception):
    """A provider call failed. ``message`` is safe to show to the admin and never contains the token."""

    def __init__(self, message: str, *, retryable: bool = True) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable


class LLMProvider(Protocol):
    def generate(self, *, system: str, payload: dict, max_tokens: int) -> GeneratedEmail: ...

    def verify(self) -> None:
        """Raise ProviderError with a readable message when the credentials do not work."""
        ...
