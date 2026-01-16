import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_ollama import ChatOllama
from langchain_openai import ChatOpenAI


class LLMWrapper:
    """Wrapper to add provider attribute to LLM instances"""
    def __init__(self, llm, provider):
        self._llm = llm
        self.provider = provider
    
    def __getattr__(self, name):
        # Delegate all other attributes to the wrapped LLM
        return getattr(self._llm, name)


def get_llm_model(provider: str, **kwargs):
    """
    Get LLM model based on provider
    """
    if provider not in ["ollama"]:
        env_var = f"{provider.upper()}_API_KEY"
        api_key = kwargs.get("api_key", "") or os.getenv(env_var, "")
        if not api_key:
            provider_display = provider.upper()
            error_msg = f"💥 {provider_display} API key not found! 🔑 Please set the `{env_var}` environment variable."
            raise ValueError(error_msg)
        kwargs["api_key"] = api_key

    llm = None
    if provider == "google":
        llm = ChatGoogleGenerativeAI(
            model=kwargs.get("model_name", "gemini-2.0-flash-exp"),
            temperature=kwargs.get("temperature", 0.0),
            api_key=kwargs["api_key"],
        )
    elif provider == "openai":
        base_url = kwargs.get("base_url", "") or os.getenv("OPENAI_ENDPOINT", "https://api.openai.com/v1")
        llm = ChatOpenAI(
            model=kwargs.get("model_name", "gpt-4o-mini"),
            temperature=kwargs.get("temperature", 0.0),
            base_url=base_url,
            api_key=kwargs["api_key"],
        )
    elif provider == "ollama":
        base_url = kwargs.get("base_url", "") or os.getenv("OLLAMA_ENDPOINT", "http://localhost:11434")
        llm = ChatOllama(
            model=kwargs.get("model_name", "qwen2.5:7b"),
            temperature=kwargs.get("temperature", 0.0),
            num_ctx=kwargs.get("num_ctx", 32000),
            base_url=base_url,
        )
    else:
        raise ValueError(f"Unsupported provider: {provider}")
    
    # Wrap LLM to add provider attribute
    return LLMWrapper(llm, provider)
