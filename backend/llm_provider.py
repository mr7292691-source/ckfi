"""
LLM Provider Abstraction — Code Knowledge Fabric Engine
========================================================
Supports multiple LLM backends via a single environment variable: LLM_PROVIDER

Supported providers:
  openai        — OpenAI API (default, gpt-4o etc.)
  azure         — Azure OpenAI (Azure AI Foundry)
  ollama        — Local Ollama server (open-source models)
  anthropic     — Anthropic Claude
  gemini        — Google Gemini (gemini-2.0-flash free tier)
  custom        — Any OpenAI-compatible endpoint (enterprise / proxy)

Configuration (set in .env):
  LLM_PROVIDER=openai           # choose provider

  # OpenAI
  OPENAI_API_KEY=sk-...
  OPENAI_MODEL=gpt-4o

  # Azure OpenAI / Azure AI Foundry
  AZURE_OPENAI_API_KEY=...
  AZURE_OPENAI_ENDPOINT=https://<resource>.openai.azure.com/
  AZURE_OPENAI_DEPLOYMENT=gpt-4o          # deployment name
  AZURE_OPENAI_API_VERSION=2024-02-01
  OPENAI_MODEL=gpt-4o                     # model label for UI display

  # Ollama (local)
  OLLAMA_BASE_URL=http://localhost:11434
  OLLAMA_MODEL=llama3

  # Anthropic Claude
  ANTHROPIC_API_KEY=sk-ant-...
  ANTHROPIC_MODEL=claude-3-5-sonnet-20241022

  # Google Gemini
  GEMINI_API_KEY=AIza...
  GEMINI_MODEL=gemini-2.0-flash

  # Custom / Enterprise OpenAI-compatible endpoint
  CUSTOM_LLM_BASE_URL=https://your-enterprise-llm/v1
  CUSTOM_LLM_API_KEY=...
  CUSTOM_LLM_MODEL=gpt-4o

Usage:
  from llm_provider import get_llm, get_embedding_model, get_provider_info

  llm = get_llm(model="gpt-4o", temperature=0.3)
  embeddings = get_embedding_model()
  info = get_provider_info()   # {"provider": "azure", "model": "gpt-4o", ...}
"""

import os
import logging
import threading
import time
import requests
from typing import Any, Optional, Dict

logger = logging.getLogger(__name__)

# ── LiteLLM enterprise token manager ─────────────────────────────────────────

class LiteLLMTokenManager:
    """Background token refresh for enterprise LiteLLM auth.login deployments.

    On startup: calls LITELLM_AUTH_ENDPOINT immediately to get a fresh token.
    Then refreshes every LITELLM_TOKEN_EXPIRY_MINUTES minutes in a daemon thread.
    If no LITELLM_AUTH_ENDPOINT is set, falls back to static CUSTOM_LLM_API_KEY.
    """

    def __init__(self):
        self._token: str = os.getenv("CUSTOM_LLM_API_KEY", "none")
        self._lock = threading.Lock()
        self._auth_endpoint = os.getenv("LITELLM_AUTH_ENDPOINT", "")
        self._username = os.getenv("LITELLM_AUTH_USERNAME", "")
        self._password = os.getenv("LITELLM_AUTH_PASSWORD", "")
        expiry_mins = int(os.getenv("LITELLM_TOKEN_EXPIRY_MINUTES", "18"))

        if self._auth_endpoint:
            self._do_refresh()                          # fetch token immediately at startup
            self._start_background_refresh(expiry_mins)

    def get_token(self) -> str:
        with self._lock:
            return self._token

    def refresh_now(self) -> str:
        """On-demand refresh — called when a 401 is detected mid-request."""
        return self._do_refresh()

    def _do_refresh(self) -> str:
        try:
            resp = requests.post(
                self._auth_endpoint,
                json={"username": self._username, "password": self._password},
                timeout=30,
            )
            resp.raise_for_status()
            data = resp.json()
            # Support common response shapes: {"token": ...}, {"access_token": ...}, {"key": ...}
            new_token = (
                data.get("token")
                or data.get("access_token")
                or data.get("key", "")
            )
            if new_token:
                with self._lock:
                    self._token = new_token
                    os.environ["CUSTOM_LLM_API_KEY"] = new_token  # keep env in sync
                logger.info("LiteLLM: token refreshed successfully")
            else:
                logger.warning(
                    f"LiteLLM: auth response had no recognized token field: {list(data.keys())}"
                )
        except Exception as exc:
            logger.error(
                f"LiteLLM: token refresh failed — {exc}. Continuing with existing token."
            )
        return self._token

    def _start_background_refresh(self, interval_minutes: int):
        def _loop():
            while True:
                time.sleep(interval_minutes * 60)
                self._do_refresh()

        t = threading.Thread(target=_loop, daemon=True, name="litellm-token-refresh")
        t.start()
        logger.info(
            f"LiteLLM: background token refresh started (every {interval_minutes} min)"
        )


_token_manager: Optional["LiteLLMTokenManager"] = None


def _get_token_manager() -> "LiteLLMTokenManager":
    global _token_manager
    if _token_manager is None:
        _token_manager = LiteLLMTokenManager()
    return _token_manager


def _is_auth_error(exc: Exception) -> bool:
    s = str(exc).lower()
    return (
        "401" in s
        or "unauthorized" in s
        or "authentication" in s
        or "invalid api key" in s
    )


class _TokenRefreshLLM:
    """Wraps a ChatOpenAI factory; on AuthenticationError refreshes token and retries once."""

    def __init__(self, build_fn):
        self._build_fn = build_fn  # callable → fresh ChatOpenAI with current token

    def _llm(self):
        return self._build_fn()

    def invoke(self, input, config=None, **kw):
        try:
            return self._llm().invoke(input, config, **kw)
        except Exception as e:
            if _is_auth_error(e):
                logger.warning("LiteLLM: auth error — refreshing token and retrying")
                _get_token_manager().refresh_now()
                return self._build_fn().invoke(input, config, **kw)
            raise

    def stream(self, input, config=None, **kw):
        try:
            yield from self._llm().stream(input, config, **kw)
        except Exception as e:
            if _is_auth_error(e):
                logger.warning("LiteLLM: auth error on stream — refreshing token and retrying")
                _get_token_manager().refresh_now()
                yield from self._build_fn().stream(input, config, **kw)
            else:
                raise

    def __getattr__(self, name):
        return getattr(self._llm(), name)


# ── Provider detection ────────────────────────────────────────────────────────

def _provider() -> str:
    """Read LLM_PROVIDER from env, defaulting to 'openai'."""
    return os.getenv("LLM_PROVIDER", "openai").lower().strip()


# ── LLM factory ───────────────────────────────────────────────────────────────

def get_llm(model: Optional[str] = None, temperature: float = 0.3, timeout: int = 300) -> Any:
    """
    Return a LangChain-compatible chat LLM for the configured provider.
    Raises RuntimeError if the provider is not installed or misconfigured.
    """
    provider = _provider()

    if provider == "openai":
        return _get_openai_llm(model, temperature, timeout)

    elif provider == "azure":
        return _get_azure_llm(model, temperature, timeout)

    elif provider == "anthropic":
        return _get_anthropic_llm(model, temperature, timeout)

    elif provider == "ollama":
        return _get_ollama_llm(model, temperature)

    elif provider == "gemini":
        return _get_gemini_llm(model, temperature)

    elif provider == "custom":
        return _get_custom_llm(model, temperature, timeout)

    else:
        logger.warning(f"Unknown LLM_PROVIDER='{provider}', falling back to OpenAI")
        return _get_openai_llm(model, temperature, timeout)


def get_embedding_model() -> Any:
    """
    Return a LangChain-compatible embedding model for the configured provider.
    """
    provider = _provider()

    if provider == "azure":
        return _get_azure_embeddings()
    elif provider == "ollama":
        return _get_ollama_embeddings()
    elif provider == "anthropic":
        # Anthropic has no embedding API — fall back to OpenAI embeddings
        logger.info("Anthropic has no embedding API; using OpenAI embeddings.")
        return _get_openai_embeddings()
    elif provider == "gemini":
        return _get_gemini_embeddings()
    elif provider == "custom":
        return _get_custom_embeddings()
    else:
        return _get_openai_embeddings()


def get_provider_info() -> Dict[str, str]:
    """Return human-readable provider information for health check and UI."""
    provider = _provider()

    if provider == "openai":
        return {
            "provider": "OpenAI",
            "model": os.getenv("OPENAI_MODEL", "gpt-4o"),
            "embedding_model": os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
            "endpoint": "https://api.openai.com/v1",
        }
    elif provider == "azure":
        return {
            "provider": "Azure OpenAI",
            "model": os.getenv("AZURE_OPENAI_DEPLOYMENT", os.getenv("OPENAI_MODEL", "gpt-4o")),
            "embedding_model": os.getenv("AZURE_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"),
            "endpoint": os.getenv("AZURE_OPENAI_ENDPOINT", ""),
        }
    elif provider == "anthropic":
        return {
            "provider": "Anthropic Claude",
            "model": os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022"),
            "embedding_model": "OpenAI (fallback)",
            "endpoint": "https://api.anthropic.com",
        }
    elif provider == "ollama":
        return {
            "provider": "Ollama (local)",
            "model": os.getenv("OLLAMA_MODEL", "llama3"),
            "embedding_model": os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"),
            "endpoint": os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
        }
    elif provider == "gemini":
        return {
            "provider": "Google Gemini",
            "model": os.getenv("GEMINI_MODEL", "gemini-2.0-flash"),
            "embedding_model": os.getenv("GEMINI_EMBEDDING_MODEL", "models/text-embedding-004"),
            "endpoint": "https://generativelanguage.googleapis.com",
        }
    elif provider == "custom":
        base_url = os.getenv("CUSTOM_LLM_BASE_URL", "")
        label = "OpenRouter" if "openrouter.ai" in base_url else "Custom LLM"
        emb = "Gemini text-embedding-004" if os.getenv("GEMINI_API_KEY") else os.getenv("CUSTOM_EMBEDDING_MODEL", "text-embedding-3-small")
        return {
            "provider": label,
            "model": os.getenv("CUSTOM_LLM_MODEL", "gpt-4o"),
            "embedding_model": emb,
            "endpoint": base_url,
        }
    return {"provider": provider, "model": "unknown"}


# ── Cost / token pricing ──────────────────────────────────────────────────────

# Per-1K-token pricing (input, output)
PRICING_TABLE: Dict[str, Dict[str, float]] = {
    # OpenAI
    "gpt-4o":                     {"input": 0.005,   "output": 0.015},
    "gpt-4o-mini":                {"input": 0.00015, "output": 0.0006},
    "gpt-4-turbo":                {"input": 0.01,    "output": 0.03},
    "gpt-4":                      {"input": 0.03,    "output": 0.06},
    "gpt-3.5-turbo":              {"input": 0.0005,  "output": 0.0015},
    "gpt-4.1":                    {"input": 0.002,   "output": 0.008},
    "gpt-4.1-mini":               {"input": 0.0004,  "output": 0.0016},
    "gpt-4.1-nano":               {"input": 0.0001,  "output": 0.0004},
    "gpt-5":                      {"input": 0.015,   "output": 0.060},  # estimated
    # Anthropic
    "claude-3-5-sonnet-20241022": {"input": 0.003,   "output": 0.015},
    "claude-3-opus-20240229":     {"input": 0.015,   "output": 0.075},
    "claude-3-haiku-20240307":    {"input": 0.00025, "output": 0.00125},
    # Google Gemini
    "gemini-1.5-pro":             {"input": 0.00125, "output": 0.005},
    "gemini-1.5-flash":           {"input": 0.000075,"output": 0.0003},
    "gemini-2.0-flash":           {"input": 0.0,     "output": 0.0},
    "gemini-2.0-flash-lite":      {"input": 0.0,     "output": 0.0},
    "gemini-2.5-flash":           {"input": 0.0,     "output": 0.0},
    "gemini-1.5-flash":           {"input": 0.0,     "output": 0.0},
    # Local (Ollama) — effectively free
    "llama3":                     {"input": 0.0,     "output": 0.0},
    "mistral":                    {"input": 0.0,     "output": 0.0},
    "codellama":                  {"input": 0.0,     "output": 0.0},
}

def get_available_models() -> list:
    """Return model options for the current provider, for UI dropdowns."""
    provider = _provider()

    if provider == "openai":
        return [
            {"value": "gpt-4.1-mini",  "label": "GPT-4.1 Mini (Fast)"},
            {"value": "gpt-4.1",       "label": "GPT-4.1 (Best Quality)"},
            {"value": "gpt-4o",        "label": "GPT-4o"},
            {"value": "gpt-4o-mini",   "label": "GPT-4o Mini"},
        ]
    elif provider == "azure":
        deployment = os.getenv("AZURE_OPENAI_DEPLOYMENT", os.getenv("OPENAI_MODEL", "gpt-4o"))
        return [{"value": deployment, "label": f"Azure: {deployment}"}]
    elif provider == "anthropic":
        return [
            {"value": "claude-haiku-4-5-20251001",  "label": "Claude Haiku 4.5 (Fast)"},
            {"value": "claude-sonnet-4-6",           "label": "Claude Sonnet 4.6 (Recommended)"},
            {"value": "claude-opus-4-8",             "label": "Claude Opus 4.8 (Best Quality)"},
        ]
    elif provider == "gemini":
        return [
            {"value": "gemini-2.5-flash",      "label": "Gemini 2.5 Flash (Free · Fast)"},
            {"value": "gemini-2.0-flash",       "label": "Gemini 2.0 Flash (Free · Stable)"},
            {"value": "gemini-2.0-flash-lite",  "label": "Gemini 2.0 Flash Lite (Free · Fastest)"},
            {"value": "gemini-1.5-flash",       "label": "Gemini 1.5 Flash (Free)"},
        ]
    elif provider == "ollama":
        model = os.getenv("OLLAMA_MODEL", "llama3")
        return [{"value": model, "label": f"Ollama: {model}"}]
    elif provider == "custom":
        model = os.getenv("CUSTOM_LLM_MODEL", "gpt-4o")
        return [{"value": model, "label": f"Custom: {model}"}]
    return [{"value": "gpt-4o", "label": "GPT-4o"}]


def get_pricing(model: str) -> Dict[str, float]:
    """Return per-1K-token pricing for the given model (best-effort match)."""
    if model in PRICING_TABLE:
        return PRICING_TABLE[model]
    # Fuzzy match
    for key, pricing in PRICING_TABLE.items():
        if key in model or model in key:
            return pricing
    return PRICING_TABLE["gpt-4o"]  # safe default


# ── Provider implementations ──────────────────────────────────────────────────

def _get_openai_llm(model, temperature, timeout):
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        raise RuntimeError("langchain-openai not installed: pip install langchain-openai")

    api_key = os.getenv("OPENAI_API_KEY", "")
    if not api_key or api_key in ("your-openai-api-key-here", ""):
        raise RuntimeError("OPENAI_API_KEY not set in .env")

    model_name = model or os.getenv("OPENAI_MODEL", "gpt-4o")
    logger.info(f"LLM: OpenAI / {model_name}")
    return ChatOpenAI(
        model_name=model_name,
        temperature=temperature,
        openai_api_key=api_key,
        timeout=timeout,
        max_retries=2,
    )


def _get_azure_llm(model, temperature, timeout):
    try:
        from langchain_openai import AzureChatOpenAI
    except ImportError:
        raise RuntimeError("langchain-openai not installed: pip install langchain-openai")

    api_key  = os.getenv("AZURE_OPENAI_API_KEY", "")
    endpoint = os.getenv("AZURE_OPENAI_ENDPOINT", "")
    deploy   = os.getenv("AZURE_OPENAI_DEPLOYMENT", model or os.getenv("OPENAI_MODEL", "gpt-4o"))
    version  = os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01")

    if not api_key:
        raise RuntimeError("AZURE_OPENAI_API_KEY not set in .env")
    if not endpoint:
        raise RuntimeError("AZURE_OPENAI_ENDPOINT not set in .env")

    logger.info(f"LLM: Azure OpenAI / {deploy} @ {endpoint}")
    return AzureChatOpenAI(
        azure_deployment=deploy,
        azure_endpoint=endpoint,
        api_key=api_key,
        api_version=version,
        temperature=temperature,
        timeout=timeout,
        max_retries=2,
    )


def _get_anthropic_llm(model, temperature, timeout):
    try:
        from langchain_anthropic import ChatAnthropic
    except ImportError:
        raise RuntimeError("langchain-anthropic not installed: pip install langchain-anthropic")

    api_key    = os.getenv("ANTHROPIC_API_KEY", "")
    model_name = model or os.getenv("ANTHROPIC_MODEL", "claude-3-5-sonnet-20241022")

    if not api_key:
        raise RuntimeError("ANTHROPIC_API_KEY not set in .env")

    logger.info(f"LLM: Anthropic / {model_name}")
    return ChatAnthropic(
        model=model_name,
        api_key=api_key,
        temperature=temperature,
        max_tokens=8192,
        timeout=timeout,
    )


def _get_ollama_llm(model, temperature):
    try:
        from langchain_ollama import ChatOllama
    except ImportError:
        try:
            from langchain_community.chat_models import ChatOllama
        except ImportError:
            raise RuntimeError("langchain-ollama not installed: pip install langchain-ollama")

    base_url   = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
    model_name = model or os.getenv("OLLAMA_MODEL", "llama3")

    logger.info(f"LLM: Ollama / {model_name} @ {base_url}")
    return ChatOllama(model=model_name, base_url=base_url, temperature=temperature)


def _get_custom_llm(model, temperature, timeout):
    """OpenAI-compatible custom / enterprise endpoint with auto token refresh."""
    try:
        from langchain_openai import ChatOpenAI
    except ImportError:
        raise RuntimeError("langchain-openai not installed: pip install langchain-openai")

    base_url   = os.getenv("CUSTOM_LLM_BASE_URL", "")
    model_name = model or os.getenv("CUSTOM_LLM_MODEL", "gpt-4o")

    if not base_url:
        raise RuntimeError("CUSTOM_LLM_BASE_URL not set in .env")

    mgr = _get_token_manager()  # initialises singleton; starts background thread if auth endpoint set

    def _build():
        return ChatOpenAI(
            model_name=model_name,
            openai_api_key=mgr.get_token(),  # always reads latest token
            openai_api_base=base_url,
            temperature=temperature,
            timeout=timeout,
            max_retries=2,
        )

    if os.getenv("LITELLM_AUTH_ENDPOINT", ""):
        logger.info(f"LLM: Custom (LiteLLM auth) / {model_name} @ {base_url}")
        return _TokenRefreshLLM(_build)  # wrapped with auto-refresh on 401
    else:
        logger.info(f"LLM: Custom / {model_name} @ {base_url}")
        return _build()  # static key — original behaviour


def _get_gemini_llm(model, temperature):
    try:
        from langchain_google_genai import ChatGoogleGenerativeAI
    except ImportError:
        raise RuntimeError("langchain-google-genai not installed: pip install langchain-google-genai")

    api_key    = os.getenv("GEMINI_API_KEY", "")
    model_name = model or os.getenv("GEMINI_MODEL", "gemini-2.0-flash")

    if not api_key:
        raise RuntimeError("GEMINI_API_KEY not set in .env")

    logger.info(f"LLM: Google Gemini / {model_name}")
    return ChatGoogleGenerativeAI(
        model=model_name,
        google_api_key=api_key,
        temperature=temperature,
        convert_system_message_to_human=True,
    )


# ── Embedding model implementations ──────────────────────────────────────────

def _get_openai_embeddings():
    try:
        from langchain_openai import OpenAIEmbeddings
    except ImportError:
        raise RuntimeError("langchain-openai not installed")
    return OpenAIEmbeddings(
        model=os.getenv("OPENAI_EMBEDDING_MODEL", "text-embedding-3-small"),
        openai_api_key=os.getenv("OPENAI_API_KEY", ""),
    )


def _get_azure_embeddings():
    try:
        from langchain_openai import AzureOpenAIEmbeddings
    except ImportError:
        raise RuntimeError("langchain-openai not installed")
    return AzureOpenAIEmbeddings(
        azure_deployment=os.getenv("AZURE_EMBEDDING_DEPLOYMENT", "text-embedding-3-small"),
        azure_endpoint=os.getenv("AZURE_OPENAI_ENDPOINT", ""),
        api_key=os.getenv("AZURE_OPENAI_API_KEY", ""),
        api_version=os.getenv("AZURE_OPENAI_API_VERSION", "2024-02-01"),
    )


def _get_ollama_embeddings():
    try:
        from langchain_ollama import OllamaEmbeddings
    except ImportError:
        try:
            from langchain_community.embeddings import OllamaEmbeddings
        except ImportError:
            logger.warning("langchain-ollama not installed, falling back to OpenAI embeddings")
            return _get_openai_embeddings()
    return OllamaEmbeddings(
        model=os.getenv("OLLAMA_EMBEDDING_MODEL", "nomic-embed-text"),
        base_url=os.getenv("OLLAMA_BASE_URL", "http://localhost:11434"),
    )


def _get_gemini_embeddings():
    try:
        from langchain_google_genai import GoogleGenerativeAIEmbeddings
    except ImportError:
        raise RuntimeError("langchain-google-genai not installed: pip install langchain-google-genai")
    return GoogleGenerativeAIEmbeddings(
        model=os.getenv("GEMINI_EMBEDDING_MODEL", "models/embedding-001"),
        google_api_key=os.getenv("GEMINI_API_KEY", ""),
    )


def _get_custom_embeddings():
    # OpenRouter and most custom gateways don't expose an /embeddings endpoint.
    # Use Gemini embeddings when GEMINI_API_KEY is set (free, 768-dim).
    if os.getenv("GEMINI_API_KEY", ""):
        logger.info("Custom provider: using Gemini embeddings (GEMINI_API_KEY is set)")
        return _get_gemini_embeddings()
    try:
        from langchain_openai import OpenAIEmbeddings
    except ImportError:
        raise RuntimeError("langchain-openai not installed")
    return OpenAIEmbeddings(
        model=os.getenv("CUSTOM_EMBEDDING_MODEL", "text-embedding-3-small"),
        openai_api_key=_get_token_manager().get_token(),
        openai_api_base=os.getenv("CUSTOM_LLM_BASE_URL", ""),
    )
