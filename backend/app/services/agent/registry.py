from collections.abc import Callable

from app.services.agent.base import LLMProvider

ProviderFactory = Callable[[str, str], LLMProvider]  # (access token, model) -> provider

_PROVIDERS: dict[str, ProviderFactory] = {}


def register_provider(name: str, factory: ProviderFactory) -> None:
    _PROVIDERS[name] = factory


def unregister_provider(name: str) -> None:
    _PROVIDERS.pop(name, None)


def provider_names() -> list[str]:
    return sorted(_PROVIDERS)


def model_for(name: str) -> str:
    """The configured model of a provider (AGENT_MODEL for Anthropic, GEMINI_MODEL for Gemini)."""
    from app.config import get_settings

    settings = get_settings()
    return settings.gemini_model if name == "gemini" else settings.agent_model


def build_provider(name: str, token: str, model: str | None = None) -> LLMProvider:
    try:
        factory = _PROVIDERS[name]
    except KeyError:
        raise ValueError(f"Unknown provider '{name}'") from None
    return factory(token, model or model_for(name))


def _register_defaults() -> None:
    from app.config import get_settings
    from app.services.agent.anthropic import AnthropicProvider
    from app.services.agent.gemini import GeminiProvider

    register_provider("anthropic", lambda token, model: AnthropicProvider(token, model))
    register_provider(
        "gemini", lambda token, model: GeminiProvider(token, model, base_url=get_settings().gemini_base_url)
    )


_register_defaults()
