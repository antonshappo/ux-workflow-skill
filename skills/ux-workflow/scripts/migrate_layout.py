#!/usr/bin/env python3
"""Перевод проекта ux-workflow со схемы 1 (старые названия папок) на схему 2.

Запуск:
  python3 migrate_layout.py ПАПКА_ПРОЕКТА            режим показа, ничего не меняет
  python3 migrate_layout.py ПАПКА_ПРОЕКТА --apply    выполнить перевод

Параметры для --apply:
  --no-backup          не делать копию проекта (только если копия уже есть)
  --backup-dir ПАПКА   положить копию в эту папку, а не рядом с проектом
  --guide ФАЙЛ         шаблон файла «инструкция.md»

Что делает перевод: копия проекта → переименование папок → замена старых имён
во всех .md → проверка → создание 00-материалы, 00-обсуждения, инструкция.md →
удаление пустых screenshots и docs в 06-референсы.
Скрытые папки, _temp и файлы не .md не затрагиваются.
"""
import datetime
import os
import re
import shutil
import sys
import unicodedata

RENAMES = [
    ("01-intake", "01-вход-в-задачу"),
    ("02-types", "02-тип-задачи"),
    ("05-analysis", "05-анализ"),
    ("06-references", "06-референсы"),
    ("07-current-state", "07-текущее-состояние"),
    ("08-goals", "08-цели"),
    ("09-hypotheses", "09-гипотезы"),
    ("10-structure", "10-структура"),
    ("11-research", "11-исследование"),
    ("12-artifacts", "12-артефакты"),
    ("13-testing", "13-тестирование"),
    ("14-handoff", "14-передача-в-разработку"),
    ("15-knowledge", "15-итоги-и-знания"),
    ("16-archive", "16-архив"),
    ("project-management", "управление-проектом"),
]
NEW_BY_OLD = dict(RENAMES)
MGMT_V1 = "project-management"
MGMT_V2 = "управление-проектом"
STATE = "project-state.md"
NEW_FOLDERS = ("00-материалы", "00-обсуждения")
GUIDE_NAME = "инструкция.md"
EMPTY_CANDIDATES = ("screenshots", "docs")
REFERENCES_NEW = "06-референсы"
REFERENCES_OLD = "06-references"

# Имя заменяется только как целое слово: рядом нет буквы, цифры, «_» или «-».
TOKEN_RE = re.compile(
    r"(?<![\w-])("
    + "|".join(re.escape(old) for old, _new in sorted(RENAMES, key=lambda p: -len(p[0])))
    + r")(?![\w-])"
)


def nfc(text):
    return unicodedata.normalize("NFC", text)


def plural(n, one, few, many):
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


def find_child(parent, name):
    try:
        names = os.listdir(parent)
    except OSError:
        return None
    for item in names:
        if nfc(item) == name:
            return os.path.join(parent, item)
    return None


def state_exists(root, mgmt):
    folder = find_child(root, mgmt)
    if not folder or not os.path.isdir(folder):
        return False
    state = find_child(folder, STATE)
    return bool(state and os.path.isfile(state))


def md_files(root):
    """Все .md проекта, кроме скрытых папок и _temp в корне."""
    out = []
    for folder, dirs, files in os.walk(root):
        at_root = os.path.abspath(folder) == os.path.abspath(root)
        dirs[:] = [
            d for d in dirs
            if not d.startswith(".") and not (at_root and nfc(d) == "_temp")
        ]
        for name in files:
            if name.lower().endswith(".md") and not name.startswith("."):
                out.append(os.path.join(folder, name))
    return sorted(out)


def read_md(path):
    try:
        with open(path, encoding="utf-8", newline="") as handle:
            return handle.read()
    except (UnicodeDecodeError, OSError):
        return None


def count_links(root):
    """→ ([(путь от корня, число вхождений)], [нечитаемые файлы])."""
    counts, unreadable = [], []
    for path in md_files(root):
        text = read_md(path)
        rel = nfc(os.path.relpath(path, root)).replace(os.sep, "/")
        if text is None:
            unreadable.append(rel)
            continue
        n = len(TOKEN_RE.findall(text))
        if n:
            counts.append((rel, n))
    counts.sort(key=lambda item: (-item[1], item[0]))
    return counts, unreadable


def project_size(root):
    total = 0
    for folder, _dirs, files in os.walk(root):
        for name in files:
            try:
                total += os.path.getsize(os.path.join(folder, name))
            except OSError:
                pass
    return total


def human(size):
    if size >= 1 << 30:
        return "%.1f ГБ" % (size / (1 << 30))
    if size >= 1 << 20:
        return "%d МБ" % round(size / (1 << 20))
    return "%d КБ" % max(1, round(size / 1024))


def is_empty_dir(path):
    try:
        return all(name == ".DS_Store" for name in os.listdir(path))
    except OSError:
        return False


def backup_target(root, backup_dir):
    parent = backup_dir or os.path.dirname(root)
    base = "%s — копия до перевода %s" % (
        os.path.basename(root), datetime.date.today().isoformat())
    candidate = os.path.join(parent, base)
    n = 2
    while os.path.exists(candidate):
        candidate = os.path.join(parent, "%s (%d)" % (base, n))
        n += 1
    return candidate


def links_line(counts):
    total = sum(n for _rel, n in counts)
    return "%d в %d %s" % (total, len(counts), plural(len(counts), "файле", "файлах", "файлах"))


def parse_args(argv):
    opts = {"root": None, "apply": False, "backup": True, "backup_dir": None, "guide": None}
    i = 0
    while i < len(argv):
        arg = argv[i]
        if arg == "--apply":
            opts["apply"] = True
        elif arg == "--no-backup":
            opts["backup"] = False
        elif arg in ("--backup-dir", "--guide"):
            if i + 1 >= len(argv):
                return None, "Ошибка: после %s нужен путь." % arg
            opts["backup_dir" if arg == "--backup-dir" else "guide"] = argv[i + 1]
            i += 1
        elif arg.startswith("--"):
            return None, "Ошибка: неизвестный параметр %s." % arg
        elif opts["root"] is None:
            opts["root"] = arg
        else:
            return None, "Ошибка: лишний аргумент %s." % arg
        i += 1
    if opts["root"] is None:
        return None, "Ошибка: укажите папку проекта."
    return opts, None


def run(argv):
    """→ (код выхода, текст вывода). argv без имени скрипта."""
    opts, error = parse_args(argv)
    if error:
        return 1, error
    root = os.path.abspath(opts["root"])
    if not os.path.isdir(root):
        return 1, "Ошибка: папка не найдена: %s" % root

    v1 = state_exists(root, MGMT_V1)
    v2 = state_exists(root, MGMT_V2)
    if v1 and v2:
        return 1, ("Перевод остановлен: найдены оба файла состояния "
                   "(%s и %s). Нужно решить, какая схема настоящая." % (MGMT_V1, MGMT_V2))
    if v2:
        return 1, "Перевод не нужен: в проекте уже схема 2."
    if not v1:
        return 1, "Проект ux-workflow не найден: нет %s/%s." % (MGMT_V1, STATE)

    pairs = []          # (старое имя, новое имя, настоящий путь старой папки)
    conflicts = []
    for old, new in RENAMES:
        old_path = find_child(root, old)
        if not old_path or not os.path.isdir(old_path):
            continue
        if find_child(root, new):
            conflicts.append(new)
        pairs.append((old, new, old_path))
    if conflicts:
        return 1, ("Перевод остановлен, ничего не изменено. "
                   "Уже существуют папки с новыми именами: %s." % ", ".join(conflicts))

    counts, unreadable = count_links(root)
    guide = opts["guide"] or os.path.join(
        os.path.dirname(os.path.abspath(__file__)), "..", "references", "user-guide-template.md")
    has_guide = os.path.isfile(guide)
    guide_exists = find_child(root, GUIDE_NAME) is not None
    to_create = [f + "/" for f in NEW_FOLDERS if not find_child(root, f)]
    if has_guide and not guide_exists:
        to_create.append(GUIDE_NAME)
    refs_old = find_child(root, REFERENCES_OLD)
    empty_dirs = []
    if refs_old:
        for name in EMPTY_CANDIDATES:
            path = find_child(refs_old, name)
            if path and os.path.isdir(path) and is_empty_dir(path):
                empty_dirs.append(name)

    backup_dir = os.path.abspath(opts["backup_dir"]) if opts["backup_dir"] else None
    if backup_dir and os.path.commonpath([backup_dir, root]) == root:
        return 1, "Ошибка: папка для копии лежит внутри проекта."
    if backup_dir and not os.path.isdir(backup_dir):
        return 1, "Ошибка: папка для копии не найдена: %s" % backup_dir

    plan = []
    plan.append("Папки к переименованию (%d):" % len(pairs))
    plan.extend("  %s → %s" % (old, new) for old, new, _path in pairs)
    plan.append("Ссылки к исправлению: " + links_line(counts))
    plan.extend("  %4d  %s" % (n, rel) for rel, n in counts[:15])
    if len(counts) > 15:
        plan.append("  … и ещё %d" % (len(counts) - 15))
    if unreadable:
        plan.append("Не читаются как UTF-8 и будут пропущены: " + ", ".join(unreadable))
    plan.append("Будут созданы: " + (", ".join(to_create) if to_create else "ничего"))
    if empty_dirs:
        plan.append("Будут удалены пустые папки: " + ", ".join(
            "%s/%s" % (REFERENCES_NEW, name) for name in empty_dirs))
    if not has_guide and not guide_exists:
        plan.append("Шаблон инструкции не найден: %s не будет создан." % GUIDE_NAME)

    if not opts["apply"]:
        target = backup_target(root, backup_dir)
        text = ["Режим показа: ничего не изменено.", ""] + plan + [
            "Копия проекта перед переводом: %s → %s" % (human(project_size(root)), target),
            "Не затрагиваются: скрытые папки, _temp, файлы не .md.",
            "",
            "Чтобы выполнить перевод, запустите с --apply.",
        ]
        return 0, "\n".join(text)

    report = []
    if opts["backup"]:
        target = backup_target(root, backup_dir)
        shutil.copytree(root, target, symlinks=True)
        report.append("Копия: %s" % target)
    else:
        report.append("Копия не делалась (--no-backup).")

    try:
        for _old, new, old_path in pairs:
            os.rename(old_path, os.path.join(root, new))
    except OSError as exc:
        return 1, "\n".join(report + [
            "Ошибка при переименовании: %s" % exc,
            "Проект изменён частично. Восстановите его из копии."])
    report.append("Переименовано папок: %d" % len(pairs))

    fixed_files = fixed_links = 0
    for path in md_files(root):
        text = read_md(path)
        if text is None:
            continue
        new_text, n = TOKEN_RE.subn(lambda m: NEW_BY_OLD[m.group(1)], text)
        if n:
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(new_text)
            fixed_files += 1
            fixed_links += n
    report.append("Исправлено ссылок: %d в %d %s" % (
        fixed_links, fixed_files, plural(fixed_files, "файле", "файлах", "файлах")))

    left, _unreadable = count_links(root)
    if left:
        report.append("Проверка: старые имена остались — " + links_line(left))
        report.extend("  %4d  %s" % (n, rel) for rel, n in left)
    else:
        report.append("Проверка: старых имён в .md не осталось.")

    created = []
    for name in NEW_FOLDERS:
        if not find_child(root, name):
            os.makedirs(os.path.join(root, name))
            created.append(name + "/")
    if has_guide and not guide_exists:
        shutil.copyfile(guide, os.path.join(root, GUIDE_NAME))
        created.append(GUIDE_NAME)
    report.append("Созданы: " + (", ".join(created) if created else "ничего"))

    removed = []
    refs_new = find_child(root, REFERENCES_NEW)
    if refs_new:
        for name in EMPTY_CANDIDATES:
            path = find_child(refs_new, name)
            if path and os.path.isdir(path) and is_empty_dir(path):
                ds_store = os.path.join(path, ".DS_Store")
                if os.path.exists(ds_store):
                    os.remove(ds_store)
                os.rmdir(path)
                removed.append("%s/%s" % (REFERENCES_NEW, name))
    if removed:
        report.append("Удалены пустые папки: " + ", ".join(removed))

    report.append("")
    report.append("Дальше: запустить check_materials.py и внести файлы в реестр материалов.")
    return (1 if left else 0), "Перевод выполнен.\n" + "\n".join(report)


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__.strip())
        return 0 if len(argv) > 1 else 1
    code, text = run(argv[1:])
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
