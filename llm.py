"""LLM client: локальный Ollama ИЛИ облако (Gemini) — для телефона без ПК."""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import httpx

CONFIG_PATH = Path(__file__).parent / "config.json"
OLLAMA_BASE = "http://127.0.0.1:11434"
GEMINI_OPENAI_BASE = "https://generativelanguage.googleapis.com/v1beta/openai"


def load_config() -> dict[str, Any]:
    if not CONFIG_PATH.exists():
        raise FileNotFoundError(f"Нет config.json: {CONFIG_PATH}")
    with open(CONFIG_PATH, encoding="utf-8") as f:
        cfg = json.load(f)

    # На хостинге ключ удобно задавать переменной окружения
    env_key = (
        os.environ.get("LUMINA_API_KEY")
        or os.environ.get("GEMINI_API_KEY")
        or os.environ.get("GOOGLE_API_KEY")
        or ""
    ).strip()
    if env_key:
        cfg["api_key"] = env_key
    if os.environ.get("LUMINA_MODE"):
        cfg["mode"] = os.environ["LUMINA_MODE"]
    if os.environ.get("LUMINA_MODEL"):
        cfg["model"] = os.environ["LUMINA_MODEL"]
    if os.environ.get("LUMINA_API_BASE"):
        cfg["api_base"] = os.environ["LUMINA_API_BASE"]
    return cfg


def save_config(cfg: dict[str, Any]) -> None:
    # Не записываем секреты из env поверх файла как «обязательные»
    to_save = dict(cfg)
    with open(CONFIG_PATH, "w", encoding="utf-8") as f:
        json.dump(to_save, f, ensure_ascii=False, indent=2)


def is_local(cfg: dict[str, Any] | None = None) -> bool:
    cfg = cfg or load_config()
    if cfg.get("mode") == "gemini" or cfg.get("mode") == "cloud":
        return False
    base = (cfg.get("api_base") or "").lower()
    return "127.0.0.1" in base or "localhost" in base or cfg.get("mode") == "local"


def is_gemini(cfg: dict[str, Any] | None = None) -> bool:
    cfg = cfg or load_config()
    base = (cfg.get("api_base") or "").lower()
    return cfg.get("mode") == "gemini" or "generativelanguage.googleapis.com" in base


async def ollama_reachable() -> bool:
    try:
        async with httpx.AsyncClient(timeout=3.0) as client:
            r = await client.get(f"{OLLAMA_BASE}/api/tags")
            return r.status_code == 200
    except Exception:
        return False


async def list_local_models() -> list[str]:
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            r = await client.get(f"{OLLAMA_BASE}/api/tags")
            if r.status_code != 200:
                return []
            data = r.json()
            return [m.get("name", "") for m in data.get("models", []) if m.get("name")]
    except Exception:
        return []


async def ensure_model(model: str) -> None:
    models = await list_local_models()
    if model in models:
        return
    if any(m == model or m.endswith("/" + model) for m in models):
        return

    async with httpx.AsyncClient(timeout=None) as client:
        resp = await client.post(
            f"{OLLAMA_BASE}/api/pull",
            json={"name": model, "stream": False},
        )
        if resp.status_code >= 400:
            raise RuntimeError(f"Не удалось скачать модель {model}: {resp.text[:500]}")


def apply_gemini_defaults(cfg: dict[str, Any]) -> dict[str, Any]:
    cfg["mode"] = "gemini"
    cfg["api_base"] = GEMINI_OPENAI_BASE
    if not str(cfg.get("model") or "").startswith("gemini"):
        cfg["model"] = "gemini-2.0-flash"
    return cfg


async def chat_completion(
    messages: list[dict[str, str]],
    *,
    temperature: float | None = None,
    max_tokens: int | None = None,
    model: str | None = None,
) -> str:
    cfg = load_config()
    if is_gemini(cfg):
        cfg = apply_gemini_defaults(cfg)

    api_key = (cfg.get("api_key") or "").strip()
    api_base = (cfg.get("api_base") or f"{OLLAMA_BASE}/v1").rstrip("/")
    model = model or cfg.get("model") or "llama3.2:3b"
    temperature = cfg.get("temperature", 0.75) if temperature is None else temperature
    max_tokens = cfg.get("max_tokens", 2048) if max_tokens is None else max_tokens

    headers = {"Content-Type": "application/json"}
    if is_local(cfg):
        headers["Authorization"] = "Bearer ollama"
    elif api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    if "openrouter.ai" in api_base:
        headers["HTTP-Referer"] = "http://localhost:8765"
        headers["X-Title"] = "Lumina"

    payload = {
        "model": model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }

    url = f"{api_base}/chat/completions"
    async with httpx.AsyncClient(timeout=300.0) as client:
        resp = await client.post(url, headers=headers, json=payload)
        if resp.status_code >= 400:
            detail = resp.text[:800]
            if is_local(cfg) and resp.status_code == 404:
                raise RuntimeError(
                    f"Модель «{model}» не найдена. Скачай её: ollama pull {model}"
                )
            if is_gemini(cfg) and resp.status_code in (401, 403):
                raise RuntimeError(
                    "Ключ Gemini не принят. Проверь ключ на https://aistudio.google.com/apikey"
                )
            raise RuntimeError(f"API {resp.status_code}: {detail}")
        data = resp.json()

    try:
        return data["choices"][0]["message"]["content"].strip()
    except (KeyError, IndexError, TypeError) as e:
        raise RuntimeError(f"Неожиданный ответ API: {data}") from e
