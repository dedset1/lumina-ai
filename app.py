"""Lumina — ИИ-помощник с долгой памятью (в духе Gemini)."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import memory
from llm import (
    apply_gemini_defaults,
    chat_completion,
    ensure_model,
    is_gemini,
    is_local,
    list_local_models,
    load_config,
    ollama_reachable,
    save_config,
)
from prompts import (
    MEMORY_EXTRACT_PROMPT,
    SUMMARY_PROMPT,
    build_system_prompt,
)

ROOT = Path(__file__).parent
STATIC = ROOT / "static"

app = FastAPI(title="Lumina")
memory.init_db()


class ChatIn(BaseModel):
    message: str = Field(min_length=1)


class ProfileIn(BaseModel):
    user_name: str | None = None
    assistant_name: str | None = None
    user_profile: str = ""
    custom_style: str = ""
    extra_instructions: str = ""


class NoteIn(BaseModel):
    title: str
    content: str
    keywords: str = ""


class ConfigIn(BaseModel):
    api_base: str | None = None
    api_key: str | None = None
    model: str | None = None
    temperature: float | None = None
    max_tokens: int | None = None
    assistant_name: str | None = None
    user_name: str | None = None
    mode: str | None = None


class PullIn(BaseModel):
    model: str | None = None


class FactIn(BaseModel):
    category: str = "profile"
    content: str
    importance: int = 7


@app.get("/")
async def index() -> FileResponse:
    return FileResponse(STATIC / "index.html")


@app.get("/api/status")
async def status() -> dict[str, Any]:
    cfg = load_config()
    local = is_local(cfg)
    gemini = is_gemini(cfg)
    ollama_ok = await ollama_reachable() if local else False
    models = await list_local_models() if ollama_ok else []
    model = cfg.get("model") or ("gemini-2.0-flash" if gemini else "llama3.2:3b")
    model_ready = any(
        m == model or m.startswith(model.split(":")[0] + ":") for m in models
    ) if models else False
    has_key = bool((cfg.get("api_key") or "").strip()) and (cfg.get("api_key") != "ollama")
    mode = "local" if local else ("gemini" if gemini else "cloud")
    return {
        "ok": True,
        "mode": mode,
        "needs_key": (not local) and not has_key,
        "has_key": has_key,
        "ollama": ollama_ok,
        "model_ready": model_ready if local else has_key,
        "local_models": models,
        "model": model,
        "api_base": cfg.get("api_base"),
        "assistant_name": cfg.get("assistant_name") or cfg.get("companion_name") or "Lumina",
        "user_name": cfg.get("user_name", "Пользователь"),
        "memory": memory.memory_stats(),
        "phone_ok": (not local) and has_key,
    }


class GeminiSetupIn(BaseModel):
    api_key: str = Field(min_length=10)


@app.post("/api/setup/gemini")
async def setup_gemini(body: GeminiSetupIn) -> dict[str, Any]:
    """Облачный режим: телефон работает при выключенном ПК (ключ Google бесплатный)."""
    cfg = load_config()
    cfg = apply_gemini_defaults(cfg)
    cfg["api_key"] = body.api_key.strip()
    save_config(cfg)
    # быстрая проверка
    try:
        reply = await chat_completion(
            [{"role": "user", "content": "Ответь одним словом: ок"}],
            max_tokens=8,
            temperature=0,
        )
        ok = True
        preview = reply[:80]
    except Exception as e:
        ok = False
        preview = str(e)
    return {"status": "gemini" if ok else "error", "ok": ok, "preview": preview, "model": cfg["model"]}


@app.post("/api/setup/local")
async def setup_local() -> dict[str, Any]:
    """Включить режим без ключа (Ollama)."""
    cfg = load_config()
    cfg["mode"] = "local"
    cfg["api_base"] = "http://127.0.0.1:11434/v1"
    cfg["api_key"] = "ollama"
    if not cfg.get("model") or "/" in str(cfg.get("model")):
        cfg["model"] = "llama3.2:3b"
    save_config(cfg)
    return {"status": "local", "model": cfg["model"], "ollama": await ollama_reachable()}


@app.post("/api/pull")
async def pull_model(body: PullIn) -> dict[str, Any]:
    cfg = load_config()
    model = (body.model or cfg.get("model") or "llama3.2:3b").strip()
    if not await ollama_reachable():
        raise HTTPException(
            503,
            "Ollama не запущена. Установи с https://ollama.com/download и открой приложение Ollama.",
        )
    try:
        await ensure_model(model)
    except Exception as e:
        raise HTTPException(502, str(e)) from e
    cfg["model"] = model
    cfg["mode"] = "local"
    cfg["api_base"] = "http://127.0.0.1:11434/v1"
    save_config(cfg)
    return {"status": "ready", "model": model, "models": await list_local_models()}


@app.get("/api/config")
async def get_config() -> dict[str, Any]:
    cfg = load_config()
    safe = dict(cfg)
    key = safe.get("api_key") or ""
    if key:
        safe["api_key"] = key[:4] + "…" + key[-4:] if len(key) > 8 else "••••"
    safe["api_key_set"] = bool(key)
    if "assistant_name" not in safe and safe.get("companion_name"):
        safe["assistant_name"] = safe["companion_name"]
    return safe


@app.post("/api/config")
async def update_config(body: ConfigIn) -> dict[str, str]:
    cfg = load_config()
    data = body.model_dump(exclude_none=True)
    if "api_key" in data and "…" in data["api_key"]:
        data.pop("api_key")
    cfg.update(data)
    save_config(cfg)
    return {"status": "saved"}


@app.post("/api/profile")
async def save_profile(body: ProfileIn) -> dict[str, str]:
    if body.user_profile.strip():
        memory.set_meta("user_profile", body.user_profile.strip())
    else:
        memory.set_meta("user_profile", "")
    memory.set_meta("custom_style", body.custom_style.strip())
    memory.set_meta("extra_instructions", body.extra_instructions.strip())
    cfg = load_config()
    if body.assistant_name:
        cfg["assistant_name"] = body.assistant_name
    if body.user_name:
        cfg["user_name"] = body.user_name
    save_config(cfg)
    return {"status": "ok"}


@app.get("/api/profile")
async def get_profile() -> dict[str, str]:
    cfg = load_config()
    return {
        "user_profile": memory.get_meta("user_profile"),
        "custom_style": memory.get_meta("custom_style") or memory.get_meta("persona"),
        "extra_instructions": memory.get_meta("extra_instructions"),
        "assistant_name": cfg.get("assistant_name") or cfg.get("companion_name") or "Lumina",
        "user_name": cfg.get("user_name", "Пользователь"),
    }


@app.get("/api/history")
async def history(limit: int = 80) -> dict[str, Any]:
    return {"messages": memory.get_recent_messages(limit=limit)}


@app.get("/api/memory")
async def memory_view() -> dict[str, Any]:
    return {
        "stats": memory.memory_stats(),
        "facts": memory.search_facts("", limit=50),
        "summaries": memory.get_recent_summaries(12),
        "notes": memory.list_lore(),
    }


@app.post("/api/memory/fact")
async def add_fact(body: FactIn) -> dict[str, str]:
    memory.add_fact(body.category, body.content, body.importance)
    return {"status": "ok"}


@app.post("/api/memory/note")
async def add_note(body: NoteIn) -> dict[str, str]:
    memory.add_lore(body.title, body.content, body.keywords)
    return {"status": "ok"}


@app.post("/api/clear")
async def clear(keep_memory: bool = True) -> dict[str, str]:
    memory.clear_chat(keep_memory=keep_memory)
    memory.set_meta("last_summary_at", "0")
    return {"status": "cleared"}


async def _extract_memories(user_msg: str, assistant_msg: str) -> None:
    try:
        raw = await chat_completion(
            [
                {"role": "system", "content": MEMORY_EXTRACT_PROMPT},
                {
                    "role": "user",
                    "content": f"Пользователь: {user_msg}\n\nАссистент: {assistant_msg}",
                },
            ],
            temperature=0.2,
            max_tokens=600,
        )
        memory.import_facts_from_text(raw)
    except Exception:
        pass


async def _maybe_summarize() -> None:
    count = memory.message_count()
    last = int(memory.get_meta("last_summary_at", "0") or "0")
    if count - last < 24:
        return
    msgs = memory.get_recent_messages(limit=24)
    if len(msgs) < 10:
        return
    blob = "\n".join(f"{m['role']}: {m['content']}" for m in msgs)
    try:
        summary = await chat_completion(
            [
                {"role": "system", "content": SUMMARY_PROMPT},
                {"role": "user", "content": blob},
            ],
            temperature=0.3,
            max_tokens=400,
        )
        memory.add_summary(summary, last, count)
        memory.set_meta("last_summary_at", str(count))
    except Exception:
        pass


@app.post("/api/chat")
async def chat(body: ChatIn) -> dict[str, Any]:
    cfg = load_config()
    local = is_local(cfg)
    if local:
        if not await ollama_reachable():
            raise HTTPException(
                503,
                "Ollama не запущена (нужен включённый ПК). "
                "Чтобы пользоваться с телефона при выключенном ПК — включи режим Gemini в настройках.",
            )
    elif not (cfg.get("api_key") or "").strip() or cfg.get("api_key") == "ollama":
        raise HTTPException(
            400,
            "Для работы без ПК нужен бесплатный ключ Gemini (настройки → телефон / облако).",
        )

    user_text = body.message.strip()
    mem_block = memory.build_memory_block(user_text)
    name = cfg.get("assistant_name") or cfg.get("companion_name") or "Lumina"
    system = build_system_prompt(
        assistant_name=name,
        user_name=cfg.get("user_name", "Пользователь"),
        memory_block=mem_block,
        extra_instructions=memory.get_meta("extra_instructions"),
    )

    history = memory.get_recent_messages(limit=40)
    messages = [{"role": "system", "content": system}, *history, {"role": "user", "content": user_text}]

    try:
        reply = await chat_completion(messages)
    except Exception as e:
        raise HTTPException(502, str(e)) from e

    memory.add_message("user", user_text)
    memory.add_message("assistant", reply)

    asyncio.create_task(_extract_memories(user_text, reply))
    asyncio.create_task(_maybe_summarize())

    return {"reply": reply, "memory_stats": memory.memory_stats()}


if STATIC.exists():
    app.mount("/static", StaticFiles(directory=STATIC), name="static")
