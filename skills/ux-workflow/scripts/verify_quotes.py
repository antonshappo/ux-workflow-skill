#!/usr/bin/env python3
"""Сверка цитат резюме интервью с транскриптом.

Запуск:  python3 verify_quotes.py РЕЗЮМЕ ТРАНСКРИПТ [--segments ОЧИЩЕННЫЙ_ТЕКСТ]

Берёт каждую цитату вида «…» (ММ:СС) или «…» (ММ:СС–ММ:СС), режет её по <…>
и ищет каждую часть в транскрипте. Подписи спикеров вида
**Респондент Анна** (12:28): или **Респондент Анна:** разрывают текст:
цитата, склеенная из реплик двух спикеров, не найдётся. Регистр, «ё» и вид
кавычек не учитываются.
С --segments сверяет время: в каком сегменте *[ММ:СС]* очищенного текста
начинается цитата.

Скрипт только читает: на диск ничего не пишет.
Код выхода: 0 — текст всех цитат найден, 1 — есть расхождения текста, 2 — ошибка запуска.
Предупреждения о времени код выхода не меняют.
"""
import argparse
import re
import sys

QUOTE_RE = re.compile(r"«([^»]{6,})»\s*\((\d{1,2}:\d\d)(?:[–-]\d{1,2}:\d\d)?\)")
SPEAKER_RE = re.compile(
    r"\*\*[^*\n]+\*\*\s*\(\d{1,2}:\d\d\)(?:\s*\([^)]*\))*(?:\s*\[[^\]]*\])?\s*:"  # **Роль Имя** (ММ:СС):
    r"|\*\*[^*\n]+:\*\*"  # **Роль Имя:**
)
QUOTES = str.maketrans({c: '"' for c in "«»„“”"})
SEGMENT_RE = re.compile(r"\*\[(\d{1,2}:\d\d)\]\*\s*(.*?)(?=\n\s*\*\[|\Z)", re.S)
CUT = "<…>"
KEY_WORDS = 4


def norm(text):
    text = text.replace("ё", "е").replace("Ё", "Е").translate(QUOTES)
    return re.sub(r"\s+", " ", text).strip().lower()


def read(path):
    try:
        with open(path, encoding="utf-8") as handle:
            return handle.read()
    except OSError as error:
        print("Ошибка: не читается файл %s: %s" % (path, error))
        sys.exit(2)


def main():
    parser = argparse.ArgumentParser(description="Сверка цитат резюме с транскриптом")
    parser.add_argument("summary")
    parser.add_argument("transcript")
    parser.add_argument("--segments", help="очищенный текст с метками *[ММ:СС]*")
    args = parser.parse_args()

    # подпись спикера заменяется разрывом: цитата, склеенная из двух реплик, не найдётся
    transcript = norm(SPEAKER_RE.sub(" ¶ ", read(args.transcript)))
    segments = []
    if args.segments:
        segments = [(time, norm(body)) for time, body in SEGMENT_RE.findall(read(args.segments))]
        if not segments:
            print("Предупреждение: в %s нет меток *[ММ:СС]*, время не сверяется." % args.segments)

    total = 0
    text_errors = []
    time_warnings = []
    for match in QUOTE_RE.finditer(read(args.summary)):
        quote, time = match.group(1), match.group(2)
        total += 1
        parts = [p.strip(" .,") for p in quote.split(CUT) if p.strip(" .,")]
        for part in parts:
            if norm(part) not in transcript:
                text_errors.append("%s | %s" % (time, part))
        if segments and parts:
            first = re.sub(r"\[[^\]]*\]", " ", parts[0])
            key = " ".join(norm(first).split()[:KEY_WORDS])
            hits = [seg_time for seg_time, body in segments if key and key in body]
            if hits and time not in hits:
                time_warnings.append("%s → найдено в %s | %s" % (time, ", ".join(hits[:3]), parts[0][:70]))

    for line in text_errors:
        print("НЕТ В ТРАНСКРИПТЕ: " + line)
    for line in time_warnings:
        print("ВРЕМЯ: " + line)
    print("Цитат со временем: %d. Расхождений текста: %d. Предупреждений о времени: %d."
          % (total, len(text_errors), len(time_warnings)))
    return 1 if text_errors else 0


if __name__ == "__main__":
    sys.exit(main())
