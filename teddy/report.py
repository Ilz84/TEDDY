"""Локальная статистика класса для учителя.

Модуль читает экспортированные файлы ``progress.json`` (формат
``teddy-progress``) и собирает безопасный отчёт: уровень, стадия, бейджи и
следующий шаг. Никаких сетевых запросов и персональных данных: имена
питомцев и персон не читаются и не попадают в результат.

Идентификация ученика — только по пути/имени папки, которое учитель задал
сам (например, ``класс/Аня/progress.json`` → ``Аня``).
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Iterable

from .ascii import STAGE_NAMES, stage_for_level
from .state import SCHEMA_VERSION

FORMAT = "teddy-progress"
REPORT_FORMAT = "teddy-class-report"
REPORT_SCHEMA_VERSION = 1

# Короткие подсказки без команд ``check``: что делать дальше.
NEXT_STEPS: dict[int, str] = {
    0: "поговорить с Тедди в чате",
    1: "создать teddy_home/address.txt с адресом дома",
    2: "создать teddy_home/diary.txt с первой записью",
    3: "создать teddy_home/hello.py — первую программу",
    4: "создать teddy_home/helper.py с функцией и циклом",
    5: "подключить мозг (можно в демо-режиме)",
    6: "попросить Тедди посчитать 2+2",
    7: "попросить решить задачу в два шага",
    8: "настроить имя и характер питомца",
    9: "создать паспорт питомца",
    10: "попросить Тедди запомнить факт о себе",
    11: "попросить Тедди найти слово в своих файлах",
    12: "дать Тедди задачу с двумя инструментами",
}


class ProgressError(ValueError):
    """Ошибка чтения или проверки файла прогресса."""


def _fail(path: Path, reason: str) -> ProgressError:
    return ProgressError(f"{path}: {reason}")


def read_progress(path) -> dict:
    """Прочитать ``progress.json`` и вернуть только безопасные поля.

    Возвращает ``{level, badges, pet_kind}``. Поля ``persona`` и ``pet.name``
    намеренно отбрасываются.
    """
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise _fail(file_path, f"не удалось прочитать файл ({exc.__class__.__name__})") from exc

    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise _fail(file_path, "битый JSON") from exc

    if not isinstance(payload, dict):
        raise _fail(file_path, "ожидался объект JSON")

    if payload.get("format") != FORMAT:
        raise _fail(file_path, "это не экспорт TEDDY (неверный format)")

    raw_version = payload.get("schema_version", 1)
    if isinstance(raw_version, bool) or not isinstance(raw_version, int):
        raise _fail(file_path, "неверная версия схемы (schema_version)")
    if raw_version < 1:
        raise _fail(file_path, f"неверная версия схемы: {raw_version}")
    if raw_version > SCHEMA_VERSION:
        raise _fail(
            file_path,
            f"формат новее (schema_version={raw_version}), обнови TEDDY",
        )

    state = payload.get("state")
    if not isinstance(state, dict):
        raise _fail(file_path, "отсутствует или повреждён state")

    raw_level = state.get("level", 0)
    if isinstance(raw_level, bool) or not isinstance(raw_level, int):
        raise _fail(file_path, "уровень должен быть целым числом")
    if raw_level < 0:
        raise _fail(file_path, "уровень не может быть отрицательным")

    raw_badges = state.get("badges", [])
    if raw_badges is None:
        raw_badges = []
    if not isinstance(raw_badges, list):
        raise _fail(file_path, "поле badges должно быть списком")
    badges = [item for item in raw_badges if isinstance(item, str)]

    pet = payload.get("pet")
    pet_kind = None
    if isinstance(pet, dict):
        kind = pet.get("kind")
        if isinstance(kind, str) and kind.strip():
            pet_kind = kind.strip()

    return {"level": raw_level, "badges": badges, "pet_kind": pet_kind}


def find_progress_files(paths: Iterable) -> list[Path]:
    """Найти файлы ``progress.json``.

    Файл-путь принимается как есть, директория сканируется рекурсивно.
    Результаты дедуплицируются по ``resolve()`` и сортируются. Пустой
    список — не ошибка.
    """
    found: dict[Path, Path] = {}
    for raw in paths:
        candidate = Path(raw)
        try:
            if candidate.is_file():
                found.setdefault(candidate.resolve(), candidate)
            elif candidate.is_dir():
                for child in candidate.rglob("progress.json"):
                    if child.is_file():
                        found.setdefault(child.resolve(), child)
        except OSError:
            continue

    return [found[key] for key in sorted(found, key=lambda item: str(item))]


def _label_for(file_path: Path, base: Path | None, index: int) -> str:
    label = ""
    if base is not None:
        try:
            relative = file_path.resolve().parent.relative_to(Path(base).resolve())
            label = relative.as_posix()
        except (OSError, ValueError):
            label = ""

    if label in ("", "."):
        label = file_path.parent.name
    if label in ("", "."):
        label = f"ученик {index}"
    return label


def _next_step(level: int) -> str:
    if level >= 13:
        return "все уровни пройдены"
    return NEXT_STEPS.get(level, "все уровни пройдены")


def build_report(files: Iterable, base=None) -> dict:
    """Собрать агрегированный отчёт по списку файлов прогресса."""
    base_path = Path(base) if base is not None else None
    students: list[dict] = []

    for index, raw_file in enumerate(files, start=1):
        file_path = Path(raw_file)
        data = read_progress(file_path)
        level = data["level"]
        students.append(
            {
                "label": _label_for(file_path, base_path, index),
                "level": level,
                "stage": STAGE_NAMES.get(stage_for_level(level), ""),
                "badges": data["badges"],
                "next_step": _next_step(level),
            }
        )

    students.sort(key=lambda item: (item["level"], item["label"]))

    level_counter = Counter(item["level"] for item in students)
    levels = {str(level): level_counter[level] for level in sorted(level_counter)}

    stage_counter = Counter(item["stage"] for item in students)
    stages = {
        name: stage_counter[name]
        for name in STAGE_NAMES.values()
        if stage_counter[name]
    }

    stuck: list[str] = []
    if students:
        minimum = min(item["level"] for item in students)
        stuck = [item["label"] for item in students if item["level"] == minimum]

    return {
        "students": students,
        "total": len(students),
        "levels": levels,
        "stages": stages,
        "stuck": stuck,
    }


def _table(rows: list[list[str]]) -> list[str]:
    widths = [max(len(row[column]) for row in rows) for column in range(len(rows[0]))]

    def format_row(row: list[str]) -> str:
        return " | ".join(value.ljust(widths[column]) for column, value in enumerate(row))

    lines = [format_row(rows[0])]
    lines.append("-+-".join("-" * width for width in widths))
    lines.extend(format_row(row) for row in rows[1:])
    return lines


def render_text(report: dict) -> str:
    """Отрисовать русский текстовый отчёт без ANSI."""
    students = list(report.get("students") or [])

    rows = [["Ученик", "Уровень", "Стадия", "Бейджи", "Следующий шаг"]]
    for student in students:
        badges = ", ".join(student.get("badges") or []) or "—"
        rows.append(
            [
                str(student.get("label", "")),
                str(student.get("level", 0)),
                str(student.get("stage", "")),
                badges,
                str(student.get("next_step", "")),
            ]
        )

    levels = report.get("levels") or {}
    level_text = ", ".join(
        f"{level}×{count}" for level, count in levels.items()
    ) or "—"

    stuck = list(report.get("stuck") or [])
    stuck_text = ", ".join(stuck) if stuck else "Отстающих нет"

    lines = [f"Учеников: {report.get('total', len(students))}", ""]
    lines.extend(_table(rows))
    lines.append("")
    lines.append(f"Уровни: {level_text}")

    stages = report.get("stages") or {}
    if stages:
        stage_text = ", ".join(f"{name}×{count}" for name, count in stages.items())
        lines.append(f"Стадии: {stage_text}")

    lines.append(f"Отстают: {stuck_text}" if stuck else stuck_text)
    return "\n".join(lines)
