from mailroom.config import Settings
from mailroom.extraction.provider import Provider, ProviderConfig, ProviderError


def provider_config(settings: Settings) -> ProviderConfig:
    return ProviderConfig(
        provider=settings.provider, model=settings.provider_model, api_key_env=settings.provider_api_key_env,
        allows_real_letters=settings.provider_allows_real_letters, force_ipv4=settings.provider_force_ipv4)


def build_provider(settings: Settings) -> Provider:
    cfg = provider_config(settings)
    if cfg.provider == "gemini":
        from mailroom.extraction.gemini import GeminiProvider
        return GeminiProvider(cfg)
    raise ProviderError(f"unknown provider {cfg.provider!r}")
