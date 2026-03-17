"""Configuration management for grok-cli."""

import json
import os
from dataclasses import dataclass, field, asdict
from pathlib import Path


CONFIG_DIR = Path.home() / ".grok-cli"
CONFIG_FILE = CONFIG_DIR / "config.json"
HISTORY_FILE = CONFIG_DIR / "history.json"
PROMPT_HISTORY_FILE = CONFIG_DIR / "prompt_history"

AVAILABLE_MODELS = [
    "grok-3",
    "grok-3-fast",
    "grok-3-mini",
    "grok-3-mini-fast",
    "grok-2",
]

DEFAULT_MODEL = "grok-3"
DEFAULT_TEMPERATURE = 0.7
DEFAULT_MAX_TOKENS = 4096
XAI_API_BASE = "https://api.x.ai/v1"


@dataclass
class Config:
    api_key: str = ""
    model: str = DEFAULT_MODEL
    temperature: float = DEFAULT_TEMPERATURE
    max_tokens: int = DEFAULT_MAX_TOKENS
    system_prompt: str = "You are Grok, a helpful AI assistant built by xAI."
    stream: bool = True
    live_search: bool = False
    show_tokens: bool = False
    theme: str = "monokai"
    save_conversations: bool = True
    max_history_messages: int = 100
    reasoning_effort: str = ""  # "", "low", "medium", "high" — for models that support it

    def save(self) -> None:
        CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        CONFIG_FILE.write_text(json.dumps(asdict(self), indent=2))

    @classmethod
    def load(cls) -> "Config":
        if CONFIG_FILE.exists():
            try:
                data = json.loads(CONFIG_FILE.read_text())
                return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})
            except (json.JSONDecodeError, TypeError):
                pass

        config = cls()
        # Check environment for API key
        env_key = os.environ.get("XAI_API_KEY", "")
        if env_key:
            config.api_key = env_key
        return config
