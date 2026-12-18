#!/usr/bin/env python3
"""Сверка проекта ux-workflow с реестрами материалов и артефактов.

Запуск:  python3 check_materials.py [ПАПКА_ПРОЕКТА]

Скрипт только читает: на диск ничего не пишет.
Первая строка вывода — схема папок, вторая — сводка, дальше блоки с путями.
Код выхода: 0 — норма, 2 — конфликт схем, 1 — ошибка.
"""
import hashlib
import os
import posixpath
import re
import sys
import unicodedata
from urllib.parse import unquote

MGMT_V2 = "управление-проектом"
MGMT_V1 = "project-management"
STATE = "project-state.md"
MAT_REG = "реестр-материалов.md"
ART_REG = "реестр-артефактов.md"
ZONES_V2 = ("00-материалы", "00-обсуждения")
# Пара «транскрипт → резюме» узнаётся по общей базе имени. Транскрипт ищется
# в зонах из PAIR_ZONES_V2, резюме — во всём проекте: резюме интервью лежит
# в папке этапа, а не рядом с транскриптом. Версия в конце (" v2", " (v1)") не мешает.
PAIR_ZONES_V2 = ("00-обсуждения", "00-материалы")
TRANSCRIPT_RE = re.compile(r"^(.*) - транскрипт(?: v\d+| \(v\d+\))?\.md$")
SUMMARY_RE = re.compile(r"^(.*) - резюме(?: v\d+| \(v\d+\))?\.md$")

STAGE_RE = re.compile(r"^(0[1-9]|1[0-6])-")
ROOT_IGNORED_DIRS = {"_temp"}
ROOT_IGNORED_FILES = {"инструкция.md", "CLAUDE.md", "AGENTS.md"}
UNPROCESSED = {"не разобран", "разобран частично", "ждёт расшифровки", "ждет расшифровки"}
SKIP_DUPLICATES = {"не нужен", "удалён", "удален"}
DELETED = {"удалён", "удален"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".heic", ".bmp", ".tif", ".tiff", ".svg"}

LINK_RE = re.compile(r"\[[^\]]*\]\(\s*(<[^>]*>|[^)\s]+)(?:\s+\"[^\"]*\")?\s*\)")
PACK_RE = re.compile(r"папка,\s*(\d+)\s*файл")
SEP_RE = re.compile(r"^\|?\s*:?-{2,}[\s:|-]*$")
URL_RE = re.compile(r"^[A-Za-z][A-Za-z0-9+.-]*:")
SCOPE_RE = re.compile(r"^\s*Папки под уч[её]том:\s*(.+?)\s*$", re.MULTILINE)


def nfc(text):
    """Форма для сравнения имён и ячеек.

    NFC; любой пробельный символ (неразрывный, узкий и т. п.) заменён обычным
    пробелом; невидимые символы форматирования убраны. В именах скачанных файлов
    такие символы встречаются, а глазами от обычного пробела не отличаются.
    """
    out = []
    for ch in unicodedata.normalize("NFC", text):
        category = unicodedata.category(ch)
        if category == "Zs":
            out.append(" ")
        elif category != "Cf":
            out.append(ch)
    return "".join(out)


def plural(n, one, few, many):
    n = abs(n)
    if n % 10 == 1 and n % 100 != 11:
        return one
    if 2 <= n % 10 <= 4 and not 12 <= n % 100 <= 14:
        return few
    return many


# ---------- файловая система ----------

def find_child(parent, name):
    """Ищет запись в папке по имени без учёта формы Юникода (NFC/NFD)."""
    try:
        names = os.listdir(parent)
    except OSError:
        return None
    wanted = nfc(name)
    for item in names:
        if nfc(item) == wanted:
            return os.path.join(parent, item)
    return None


def resolve_path(root, rel):
    """Возвращает настоящий путь для пути от корня проекта или None."""
    cur = root
    for part in rel.split("/"):
        if not part:
            continue
        cur = find_child(cur, part)
        if cur is None:
            return None
    return cur


def state_exists(root, mgmt):
    folder = find_child(root, mgmt)
    if not folder or not os.path.isdir(folder):
        return False
    state = find_child(folder, STATE)
    return bool(state and os.path.isfile(state))


def detect_schema(root):
    v2 = state_exists(root, MGMT_V2)
    v1 = state_exists(root, MGMT_V1)
    if v1 and v2:
        return "конфликт"
    if v2:
        return "2"
    if v1:
        return "1"
    return "новый проект"


def list_files(root, exact=None):
    """Файлы проекта, которые видит сверка: [(путь для сравнения, настоящий путь, размер)].

    В словарь exact попадают пути, у которых точное имя на диске отличается от
    формы сравнения: {путь для сравнения: точный путь}.
    """
    out = []
    for folder, dirs, files in os.walk(root):
        rel_dir = nfc(os.path.relpath(folder, root)).replace(os.sep, "/")
        if rel_dir == ".":
            rel_dir = ""
        dirs[:] = [
            d for d in dirs
            if not d.startswith(".") and not (rel_dir == "" and nfc(d) in ROOT_IGNORED_DIRS)
        ]
        for name in files:
            if name.startswith(".") or name.startswith("~$") or name == "Icon\r":
                continue
            if rel_dir == "" and nfc(name) in ROOT_IGNORED_FILES:
                continue
            path = os.path.join(folder, name)
            try:
                size = os.path.getsize(path)
            except OSError:
                continue
            if size == 0:
                continue
            rel = (rel_dir + "/" if rel_dir else "") + nfc(name)
            out.append((rel, path, size))
            if exact is not None:
                true_rel = unicodedata.normalize(
                    "NFC", os.path.relpath(path, root)).replace(os.sep, "/")
                if true_rel != rel:
                    exact[rel] = true_rel
    return out


def md5_of(path):
    digest = hashlib.md5()
    with open(path, "rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


# ---------- разбор реестров ----------

def read_text(path):
    if not path or not os.path.isfile(path):
        return ""
    with open(path, encoding="utf-8-sig", errors="replace") as handle:
        return handle.read()


def clean(cell):
    return nfc(cell).replace("*", "").replace("`", "").strip().lower()


def split_row(line):
    text = line.strip()
    if text.startswith("|"):
        text = text[1:]
    if text.endswith("|") and not text.endswith("\\|"):
        text = text[:-1]
    return [cell.strip() for cell in re.split(r"(?<!\\)\|", text)]


def tables(text):
    """Выдаёт таблицы markdown: (ячейки шапки, [ячейки строк])."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        if not lines[i].lstrip().startswith("|"):
            i += 1
            continue
        j = i
        block = []
        while j < len(lines) and lines[j].lstrip().startswith("|"):
            block.append(lines[j])
            j += 1
        if len(block) >= 2 and SEP_RE.match(block[1].strip()):
            yield split_row(block[0]), [split_row(row) for row in block[2:]]
        i = j


def resolve_target(raw, base_rel):
    """Цель ссылки → путь от корня проекта в NFC. None для внешних ссылок."""
    target = raw.strip()
    bracketed = target.startswith("<") and target.endswith(">")
    if bracketed:
        # Внутри <…> путь берётся как есть: пробел в конце имени папки бывает
        # настоящим, и его обрезка делает папку «пропавшей».
        target = target[1:-1]
    if not target or target.startswith("#") or URL_RE.match(target):
        return None
    if not bracketed:
        target = unquote(target)
    target = target.replace("\\", "/")
    if target.startswith("/"):
        path = posixpath.normpath(target.lstrip("/"))
    else:
        path = posixpath.normpath(posixpath.join(base_rel, target))
    if path == "." or path.startswith(".."):
        return None
    return nfc(path).strip("/")


def parse_materials(text, base_rel):
    """→ ([{'path', 'status', 'pack', 'expected'}], число неразобранных строк)."""
    entries, unprocessed = [], 0
    for header, rows in tables(text):
        names = [clean(cell) for cell in header]
        file_col = next((i for i, n in enumerate(names) if n in ("файл", "файлы")), None)
        status_col = next((i for i, n in enumerate(names) if n == "статус"), None)
        if file_col is None:
            continue
        for cells in rows:
            if file_col >= len(cells):
                continue
            status = ""
            if status_col is not None and status_col < len(cells):
                status = clean(cells[status_col])
            if status in UNPROCESSED:
                unprocessed += 1
            cell = cells[file_col]
            links = list(LINK_RE.finditer(cell))
            for k, link in enumerate(links):
                # Пометка «папка, N файлов» относится к ссылке, после которой стоит.
                # Если ссылка в ячейке одна — к ней, где бы пометка ни стояла.
                if len(links) == 1:
                    segment = cell
                else:
                    end = links[k + 1].start() if k + 1 < len(links) else len(cell)
                    before = cell[:link.start()] if k == 0 else ""
                    segment = before + cell[link.end():end]
                pack = PACK_RE.search(nfc(segment))
                raw = link.group(1)
                path = resolve_target(raw, base_rel)
                if path is None:
                    continue
                entries.append({
                    "path": path,
                    "status": status,
                    "pack": bool(pack),
                    "expected": int(pack.group(1)) if pack else None,
                })
    return entries, unprocessed


def parse_artifacts(text, base_rel):
    """Пути из первой ячейки каждой строки: ссылка или текст от корня проекта."""
    paths = set()
    for _header, rows in tables(text):
        for cells in rows:
            if not cells or not cells[0]:
                continue
            links = LINK_RE.findall(cells[0])
            if links:
                for raw in links:
                    path = resolve_target(raw, base_rel)
                    if path:
                        paths.add(path)
                continue
            text_path = cells[0].replace("`", "").strip().replace("\\", "/")
            while text_path.startswith("./"):
                text_path = text_path[2:]
            text_path = text_path.strip("/")
            if text_path:
                paths.add(nfc(posixpath.normpath(text_path)))
    return paths


def parse_scope(text):
    match = SCOPE_RE.search(text)
    if not match:
        return None
    zones = []
    for part in match.group(1).split(","):
        name = nfc(part).replace("`", "").strip().strip("/").strip()
        if name:
            zones.append(name)
    return zones


# ---------- сверка ----------

def analyze(root, mgmt, zones, check_stray, has_stages, check_artifacts, pair_zones=()):
    exact = {}
    files = list_files(root, exact)
    all_files = {rel for rel, _path, _size in files}

    def show(rel):
        """Путь так, как он записан на диске (нужен для работающих ссылок)."""
        return exact.get(rel, rel)
    mgmt_abs = find_child(root, mgmt)
    mat_text = read_text(find_child(mgmt_abs, MAT_REG)) if mgmt_abs else ""
    art_text = read_text(find_child(mgmt_abs, ART_REG)) if mgmt_abs else ""
    entries, unprocessed = parse_materials(mat_text, mgmt)
    art_paths = parse_artifacts(art_text, mgmt) if check_artifacts else set()

    packs, file_entries = {}, {}
    for entry in entries:
        real = resolve_path(root, entry["path"])
        if entry["pack"] or (real is not None and os.path.isdir(real)):
            packs[entry["path"]] = (entry["expected"], entry["status"])
        else:
            file_entries[entry["path"]] = entry["status"]

    def in_pack(rel):
        return any(rel.startswith(p + "/") for p in packs)

    def zone_of(rel):
        if any(rel.startswith(z + "/") for z in zones):
            return "material"
        top = rel.split("/", 1)[0]
        if "/" in rel and top == mgmt:
            return "mgmt"
        if has_stages and "/" in rel and STAGE_RE.match(top):
            return "stage"
        return "stray"

    accounted = set(file_entries) | art_paths

    # статистика по папкам: сколько файлов, сколько картинок, сколько учтено по одному
    stats = {}
    for rel, _path, _size in files:
        parts = rel.split("/")
        is_image = os.path.splitext(rel)[1].lower() in IMAGE_EXT
        for depth in range(1, len(parts)):
            folder = "/".join(parts[:depth])
            st = stats.setdefault(folder, {"total": 0, "images": 0, "accounted": 0})
            st["total"] += 1
            st["images"] += 1 if is_image else 0
            st["accounted"] += 1 if rel in accounted else 0

    def pack_like(folder):
        st = stats.get(folder)
        if not st or st["total"] == 0 or st["accounted"] > 0:
            return False
        name = folder.rsplit("/", 1)[-1]
        parent = folder.rsplit("/", 1)[0] if "/" in folder else ""
        if name.endswith("_files"):
            base = (parent + "/" if parent else "") + name[: -len("_files")]
            if base + ".html" in all_files or base + ".htm" in all_files:
                return True
        if st["total"] >= 5 and st["images"] == st["total"]:
            return True
        return st["total"] > 50

    def container(rel, zone):
        """Самая верхняя папка, похожая на пачку, или None."""
        parts = rel.split("/")
        start = 1
        if zone == "material":
            zone_root = next(z for z in zones if rel.startswith(z + "/"))
            start = zone_root.count("/") + 2
        for depth in range(start, len(parts)):
            folder = "/".join(parts[:depth])
            if pack_like(folder):
                return folder
        return None

    new_files, stray_files, stage_missing = [], [], []
    new_packs, stray_packs = {}, {}
    collapsed = set()
    for rel, _path, _size in files:
        if in_pack(rel):
            continue
        zone = zone_of(rel)
        if zone == "mgmt":
            continue
        if rel in accounted:
            continue
        if zone == "stage":
            if check_artifacts:
                stage_missing.append(rel)
            continue
        if zone == "stray" and not check_stray:
            continue
        folder = container(rel, zone)
        if folder:
            collapsed.add(folder)
            (new_packs if zone == "material" else stray_packs)[folder] = stats[folder]["total"]
        elif zone == "material":
            new_files.append(rel)
        else:
            stray_files.append(rel)

    def exists_file(rel):
        real = resolve_path(root, rel)
        return real is not None and os.path.exists(real)

    missing = [
        rel for rel, status in file_entries.items()
        if status not in DELETED and not exists_file(rel)
    ]
    missing_packs = [
        rel for rel, (_expected, status) in packs.items()
        if status not in DELETED and not exists_file(rel)
    ]

    # перенос: пропавший файл и ровно один неучтённый с тем же именем
    moved = []
    by_name_missing, by_name_candidates = {}, {}
    for rel in missing:
        by_name_missing.setdefault(posixpath.basename(rel), []).append(rel)
    for rel in new_files + stray_files:
        by_name_candidates.setdefault(posixpath.basename(rel), []).append(rel)
    for name, gone in by_name_missing.items():
        found = by_name_candidates.get(name, [])
        if len(gone) == 1 and len(found) == 1:
            moved.append((gone[0], found[0]))
            missing.remove(gone[0])
            (new_files if found[0] in new_files else stray_files).remove(found[0])

    # дубли: одинаковый размер → одинаковая контрольная сумма
    by_size = {}
    for rel, path, size in files:
        zone = zone_of(rel)
        if zone not in ("material", "stray") or (zone == "stray" and not check_stray):
            continue
        if in_pack(rel) or any(rel.startswith(c + "/") for c in collapsed):
            continue
        if file_entries.get(rel) in SKIP_DUPLICATES:
            continue
        by_size.setdefault(size, []).append((rel, path))
    duplicates = []
    for same_size in by_size.values():
        if len(same_size) < 2:
            continue
        by_hash = {}
        for rel, path in same_size:
            try:
                by_hash.setdefault(md5_of(path), []).append(rel)
            except OSError:
                continue
        for group in by_hash.values():
            if len(group) < 2:
                continue
            group.sort(key=lambda r: (0 if r in file_entries else 1, len(r), r))
            for copy in group[1:]:
                duplicates.append((copy, group[0]))

    changed_packs = []
    for rel, (expected, status) in packs.items():
        if expected is None or status in DELETED or rel in missing_packs:
            continue
        actual = sum(1 for f in all_files if f.startswith(rel + "/"))
        if actual != expected:
            changed_packs.append((rel, expected, actual))

    def pack_line(folder, total):
        return "%s/ (папка, %d %s, похоже на пачку)" % (
            folder, total, plural(total, "файл", "файла", "файлов"))

    # транскрипт без резюме: транскрипт — в зонах пар, резюме — где угодно в проекте
    no_summary = []
    if pair_zones:
        summary_bases = set()
        for rel in all_files:
            found = SUMMARY_RE.match(posixpath.basename(rel))
            if found:
                summary_bases.add(found.group(1))
        for rel in sorted(all_files):
            if not any(rel.startswith(z + "/") for z in pair_zones):
                continue
            found = TRANSCRIPT_RE.match(posixpath.basename(rel))
            if found and found.group(1) not in summary_bases:
                no_summary.append(show(rel))

    odd = sorted(
        true_rel for rel, true_rel in exact.items()
        if zone_of(rel) != "mgmt" and not in_pack(rel)
        and not any(rel.startswith(c + "/") for c in collapsed)
        and (check_stray or zone_of(rel) != "stray")
    )

    return {
        "new": sorted(show(f) for f in new_files)
               + sorted(pack_line(f, n) for f, n in new_packs.items()),
        "stray": sorted(show(f) for f in stray_files)
                 + sorted(pack_line(f, n) for f, n in stray_packs.items()),
        "missing": sorted(missing) + sorted(p + "/" for p in missing_packs),
        "moved": sorted("%s → %s" % (old, show(new)) for old, new in moved),
        "duplicates": sorted("%s = %s" % (show(a), show(b)) for a, b in duplicates),
        "packs": sorted("%s/: в реестре %d, на диске %d" % item for item in changed_packs),
        "artifacts": sorted(show(f) for f in stage_missing),
        "no_summary": sorted(no_summary),
        "odd_names": odd,
        "unprocessed": unprocessed,
    }


def summary(result, with_artifacts):
    parts = []
    n = len(result["new"])
    if n:
        parts.append("%d %s" % (n, plural(n, "новый", "новых", "новых")))
    n = len(result["stray"])
    if n:
        parts.append("%d вне папок" % n)
    n = result["unprocessed"]
    if n:
        parts.append("%d не разобрано" % n)
    n = len(result["no_summary"])
    if n:
        parts.append("%d без резюме" % n)
    n = len(result["missing"])
    if n:
        parts.append("%d %s" % (n, plural(n, "пропал", "пропало", "пропало")))
    n = len(result["moved"])
    if n:
        parts.append("%d %s" % (n, plural(n, "перенесён", "перенесено", "перенесено")))
    n = len(result["duplicates"])
    if n:
        parts.append("%d %s" % (n, plural(n, "дубль", "дубля", "дублей")))
    n = len(result["packs"])
    if n:
        parts.append("%d %s" % (n, plural(
            n, "пачка изменилась", "пачки изменились", "пачек изменилось")))
    artifacts = len(result["artifacts"]) if with_artifacts else 0
    if not parts and not artifacts:
        return "Материалы и артефакты: всё учтено." if with_artifacts else "Материалы: всё учтено."
    line = "Материалы: " + (", ".join(parts) if parts else "всё учтено") + "."
    if artifacts:
        line += " Артефакты: %d не в реестре." % artifacts
    return line


BLOCKS = (
    ("new", "Новые"),
    ("stray", "Вне папок"),
    ("missing", "Пропавшие"),
    ("moved", "Перенесённые"),
    ("duplicates", "Дубли"),
    ("packs", "Изменившиеся пачки"),
    ("no_summary", "Транскрипты без резюме"),
    ("artifacts", "Артефакты не в реестре"),
    ("odd_names", "Необычные пробелы в именах"),
)


def render(result, with_artifacts):
    lines = [summary(result, with_artifacts)]
    for key, title in BLOCKS:
        items = result[key]
        if not items:
            continue
        lines.append("")
        lines.append("%s (%d):" % (title, len(items)))
        lines.extend("  " + item for item in items)
    return "\n".join(lines)


def run(root):
    """→ (код выхода, текст вывода)."""
    if not os.path.isdir(root):
        return 1, "Ошибка: папка не найдена: %s" % root
    schema = detect_schema(root)
    head = "Схема: %s" % schema
    if schema == "конфликт":
        return 2, head + (
            "\nНайдены оба файла состояния: %s/%s и %s/%s. "
            "Сверка остановлена: нужно решить, какая схема настоящая."
            % (MGMT_V2, STATE, MGMT_V1, STATE))
    if schema == "новый проект":
        return 0, head
    if schema == "1":
        mgmt_abs = find_child(root, MGMT_V1)
        register = find_child(mgmt_abs, MAT_REG) if mgmt_abs else None
        if not register:
            return 0, head + "\nРеестра материалов нет: сверка не выполняется."
        zones = parse_scope(read_text(register))
        note = ""
        if zones is None:
            zones = []
            note = "\nВ реестре нет строки «Папки под учётом»: новые файлы не ищутся."
        result = analyze(root, MGMT_V1, zones, check_stray=False, has_stages=False,
                         check_artifacts=False)
        return 0, head + "\n" + render(result, with_artifacts=False) + note
    # Пока реестра артефактов нет, файлы этапов не сверяются: он заводится
    # при первом закрытии сессии, а до этого в папках лежат одни заготовки.
    mgmt_abs = find_child(root, MGMT_V2)
    has_register = bool(mgmt_abs and find_child(mgmt_abs, ART_REG))
    result = analyze(root, MGMT_V2, list(ZONES_V2), check_stray=True, has_stages=True,
                     check_artifacts=has_register, pair_zones=PAIR_ZONES_V2)
    return 0, head + "\n" + render(result, with_artifacts=has_register)


def main(argv):
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except (AttributeError, ValueError):
        pass
    root = argv[1] if len(argv) > 1 else "."
    code, text = run(os.path.abspath(root))
    print(text)
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv))
