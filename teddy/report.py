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

from . import i18n
from .ascii import STAGE_NAMES, stage_for_level
from .state import SCHEMA_VERSION, badge_label

FORMAT = "teddy-progress"
REPORT_FORMAT = "teddy-class-report"
REPORT_SCHEMA_VERSION = 1

# Короткие подсказки без команд ``check``: что делать дальше.
# Храним ключи каталога, а переводим в момент вывода (язык выбирается позже).
NEXT_STEPS: dict[int, str] = {
    0: "report.next_step.0",
    1: "report.next_step.1",
    2: "report.next_step.2",
    3: "report.next_step.3",
    4: "report.next_step.4",
    5: "report.next_step.5",
    6: "report.next_step.6",
    7: "report.next_step.7",
    8: "report.next_step.8",
    9: "report.next_step.9",
    10: "report.next_step.10",
    11: "report.next_step.11",
    12: "report.next_step.12",
}
_DONE_KEY = "report.next_step.done"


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
        raise _fail(
            file_path,
            i18n.tr("report.error.read", error=exc.__class__.__name__),
        ) from exc

    try:
        payload = json.loads(text)
    except ValueError as exc:
        raise _fail(file_path, i18n.tr("report.error.json")) from exc

    if not isinstance(payload, dict):
        raise _fail(file_path, i18n.tr("report.error.object"))

    if payload.get("format") != FORMAT:
        raise _fail(file_path, i18n.tr("report.error.format"))

    raw_version = payload.get("schema_version", 1)
    if isinstance(raw_version, bool) or not isinstance(raw_version, int):
        raise _fail(file_path, i18n.tr("report.error.schema"))
    if raw_version < 1:
        raise _fail(
            file_path,
            i18n.tr("report.error.schema_version", version=raw_version),
        )
    if raw_version > SCHEMA_VERSION:
        raise _fail(
            file_path,
            i18n.tr("report.error.schema_new", version=raw_version),
        )

    state = payload.get("state")
    if not isinstance(state, dict):
        raise _fail(file_path, i18n.tr("report.error.state"))

    raw_level = state.get("level", 0)
    if isinstance(raw_level, bool) or not isinstance(raw_level, int):
        raise _fail(file_path, i18n.tr("report.error.level_type"))
    if raw_level < 0:
        raise _fail(file_path, i18n.tr("report.error.level_negative"))

    raw_badges = state.get("badges", [])
    if raw_badges is None:
        raw_badges = []
    if not isinstance(raw_badges, list):
        raise _fail(file_path, i18n.tr("report.error.badges"))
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
        label = i18n.tr("report.student_fallback", index=index)
    return label


def _next_step(level: int) -> str:
    if level >= 13:
        return i18n.tr(_DONE_KEY)
    return i18n.tr(NEXT_STEPS.get(level, _DONE_KEY))


def _next_step_raw(level: int) -> str:
    """Следующий шаг для JSON-отчёта: всегда русский, как данные."""
    if level >= 13:
        return i18n.tr_in("ru", _DONE_KEY)
    return i18n.tr_in("ru", NEXT_STEPS.get(level, _DONE_KEY))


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
                "stage": STAGE_NAMES[stage_for_level(level)],
                "badges": list(data["badges"]),
                "next_step": _next_step_raw(level),
            }
        )

    students.sort(key=lambda item: (item["level"], item["label"]))

    level_counter = Counter(item["level"] for item in students)
    levels = {str(level): level_counter[level] for level in sorted(level_counter)}

    stage_counter = Counter(item["stage"] for item in students)
    stages: dict[str, int] = {}
    for stage_id in STAGE_NAMES:
        name = STAGE_NAMES[stage_id]
        count = stage_counter[name]
        if count:
            stages[name] = count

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

    rows = [
        [
            i18n.tr("report.header.student"),
            i18n.tr("report.header.level"),
            i18n.tr("report.header.stage"),
            i18n.tr("report.header.badges"),
            i18n.tr("report.header.next_step"),
        ]
    ]
    stage_ids = {name: stage_id for stage_id, name in STAGE_NAMES.items()}
    for student in students:
        level = int(student.get("level", 0))
        badges = (
            ", ".join(badge_label(item) for item in (student.get("badges") or []))
            or "—"
        )
        rows.append(
            [
                str(student.get("label", "")),
                str(level),
                i18n.tr(f"pet.stage.{stage_for_level(level)}"),
                badges,
                _next_step(level),
            ]
        )

    levels = report.get("levels") or {}
    level_text = ", ".join(
        f"{level}×{count}" for level, count in levels.items()
    ) or "—"

    stuck = list(report.get("stuck") or [])
    stuck_text = ", ".join(stuck) if stuck else i18n.tr("report.stuck.none")

    total = report.get("total", len(students))
    lines = [i18n.tr("report.total", total=total), ""]
    lines.extend(_table(rows))
    lines.append("")
    lines.append(i18n.tr("report.levels", levels=level_text))

    stages = report.get("stages") or {}
    if stages:
        stage_text = ", ".join(
            f"{i18n.tr(f'pet.stage.{stage_ids.get(name, name)}')}×{count}"
            for name, count in stages.items()
        )
        lines.append(i18n.tr("report.stages", stages=stage_text))

    lines.append(
        i18n.tr("report.stuck", students=stuck_text) if stuck else stuck_text
    )
    return "\n".join(lines)
