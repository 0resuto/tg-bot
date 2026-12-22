"""Unit tests for the JSON-configurable MessageNoiseFilter service."""

from __future__ import annotations

import json
from datetime import datetime

from bot.models import ChatMessage
from bot.services.message_filter import MessageNoiseFilter


def test_noise_filter_filters_fillers():
    filter_service = MessageNoiseFilter()

    # Fillers and short reactions
    assert filter_service.is_meaningful_text("ок") is False
    assert filter_service.is_meaningful_text("OK") is False
    assert filter_service.is_meaningful_text("привет") is False
    assert filter_service.is_meaningful_text("спасибо") is False
    assert filter_service.is_meaningful_text("thx") is False
    assert filter_service.is_meaningful_text("лол") is False
    assert filter_service.is_meaningful_text("хаха") is False
    assert filter_service.is_meaningful_text("ахахаха") is False
    assert filter_service.is_meaningful_text("+++") is False
    assert filter_service.is_meaningful_text("?") is False

    # Standalone media tags
    assert filter_service.is_meaningful_text("[Photo]") is False
    assert filter_service.is_meaningful_text("[Sticker 👍]") is False
    assert filter_service.is_meaningful_text("[GIF]") is False
    assert filter_service.is_meaningful_text("[Voice message]") is False

    # Commands
    assert filter_service.is_meaningful_text("/start") is False
    assert filter_service.is_meaningful_text("/help") is False

    # Meaningful factual content
    assert filter_service.is_meaningful_text("Я переехал в новый офис на Тверской") is True
    assert filter_service.is_meaningful_text("У меня аллергия на арахис") is True
    assert (
        filter_service.is_meaningful_text("[Photo] Смотрите какую кошку я взял из приюта") is True
    )


def test_noise_filter_filter_batch():
    filter_service = MessageNoiseFilter()
    now = datetime.now()

    messages = [
        ChatMessage(
            chat_id=1,
            user_id=10,
            text="Привет",
            timestamp=now,
            message_id=1,
            display_name="Alice",
        ),
        ChatMessage(
            chat_id=1,
            user_id=10,
            text="[Sticker]",
            timestamp=now,
            message_id=2,
            display_name="Alice",
        ),
        ChatMessage(
            chat_id=1,
            user_id=10,
            text="Я сегодня защитила диплом по биохимии!",
            timestamp=now,
            message_id=3,
            display_name="Alice",
        ),
        ChatMessage(
            chat_id=1,
            user_id=10,
            text="ахаха",
            timestamp=now,
            message_id=4,
            display_name="Alice",
        ),
    ]

    filtered = filter_service.filter_batch(messages)
    assert len(filtered) == 1
    assert filtered[0].message_id == 3
    assert filtered[0].text == "Я сегодня защитила диплом по биохимии!"


def test_noise_filter_loads_custom_json_config(tmp_path):
    config_file = tmp_path / "custom.json"
    config_file.write_text(
        json.dumps(
            {
                "min_length": 3,
                "ignore_prefixes": ["!"],
                "standalone_media_tags": ["[Custom]"],
                "sticker_prefix": "[Sticker",
                "filler_words": ["meh"],
                "regex_patterns": ["^spam", ""],
            }
        ),
        encoding="utf-8",
    )
    filter_service = MessageNoiseFilter(config_file)

    assert filter_service.min_length == 3
    assert filter_service.is_meaningful_text("!command") is False
    assert filter_service.is_meaningful_text("[Custom]") is False
    assert filter_service.is_meaningful_text("meh") is False
    assert filter_service.is_meaningful_text("spam alert") is False
    assert filter_service.is_meaningful_text("real fact here") is True
    assert filter_service.is_meaningful_text("   ") is False


def test_noise_filter_handles_invalid_json_and_missing_config(tmp_path, monkeypatch):
    bad_config = tmp_path / "bad.json"
    bad_config.write_text("{not valid json", encoding="utf-8")
    filter_service = MessageNoiseFilter(bad_config)
    assert filter_service.min_length == 4
    assert filter_service.is_meaningful_text("meaningful sentence") is True

    monkeypatch.chdir(tmp_path)
    fallback_service = MessageNoiseFilter(str(tmp_path / "missing.json"))
    assert fallback_service.min_length == 4
