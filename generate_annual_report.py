#!/usr/bin/env python3
"""
Генератор річного звіту ВЦП: зводить квартальні YAML в один HTML.
Використання: python generate_annual_report.py [--year 2026] [--dir ТЕКА] [--out ФАЙЛ] [--template ФАЙЛ]
"""
import argparse
import re
import sys
from datetime import datetime
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, select_autoescape

HERE = Path(__file__).resolve().parent


def norm(value) -> str:
    """Нормалізує рядок для порівняння (регістр, пробіли, '(лекції)' тощо)."""
    text = re.sub(r"\((лекції|практичні)\)", "", str(value or ""))
    return " ".join(text.split()).casefold()


def fields(*names):
    return lambda item: tuple(norm(item.get(n)) for n in names)


def student_key(item):
    # Прізвище + рівень: стійко до описок в імені в окремих кварталах
    name = norm(item.get("student_name")).split()
    return (name[0] if name else "", norm(item.get("degree_level")))


# (розділ, список) -> ключ, за яким записи вважаються однаковими
KEYS = {
    ("science", "submitted_articles"): fields("title"),
    ("science", "published_articles"): fields("title"),
    ("science", "preprints"): fields("title"),
    ("science", "conference_presentations"): fields("conference_name", "report_title"),
    ("science", "published_abstracts"): fields("conference_name", "report_title"),
    ("science", "submitted_abstracts"): fields("conference_name", "report_title"),
    ("science", "patents"): fields("title"),
    ("methodical", "preprints"): fields("title"),
    ("methodical", "completed_manuals"): fields("title"),
    ("methodical", "in_progress_manuals"): fields("title"),
    ("methodical", "courses_taught"): fields("course_name"),
    ("methodical", "pract_classes"): fields("course_name"),
    ("methodical", "lab_classes"): fields("course_name"),
    ("other", "supervised_students"): student_key,
    ("other", "consultee_students"): fields("student_name", "role"),
    ("other", "awards"): fields("title"),
}


def extract_doi(item) -> str:
    """DOI: з явного поля doi, інакше — з бібліографічного опису (dstu)."""
    explicit = str((item or {}).get("doi") or "").strip()
    text = explicit or str((item or {}).get("dstu") or "")
    m = re.search(r"10\.\d{4,9}/\S+", text)
    return m.group(0).rstrip(".,;)") if m else ""


def extract_url(item) -> str:
    """URL: з явного поля url, інакше — перше посилання з бібліографічного опису (dstu)."""
    explicit = str((item or {}).get("url") or "").strip()
    if explicit:
        return explicit
    m = re.search(r"https?://\S+", str((item or {}).get("dstu") or ""))
    return m.group(0).rstrip(".,;)") if m else ""


def is_filled(item) -> bool:
    return isinstance(item, dict) and any(str(v or "").strip() for v in item.values())


def merge(reports):
    """Зводить квартали: пізніші непорожні поля мають пріоритет."""
    result = {"science": {}, "methodical": {}, "other": {}}
    for (section, name), key in KEYS.items():
        merged = {}
        # «У підготовці» — це стан на кінець року, а не сума за рік
        source = reports
        if name == "in_progress_manuals":
            source = [r for r in reports if (r.get(section) or {}).get(name)][-1:]
        for report in source:
            for item in (report.get(section) or {}).get(name) or []:
                if is_filled(item):
                    new = {k: v for k, v in item.items() if str(v or "").strip()}
                    merged.setdefault(key(item), {}).update(new)
        result[section][name] = merged

    # Те, що вже вийшло / завершене, не показуємо як подане / у підготовці
    for section, pending, done in (
        ("science", "submitted_articles", "published_articles"),
        ("science", "preprints", "published_articles"),
        ("science", "submitted_abstracts", "published_abstracts"),
        ("methodical", "in_progress_manuals", "completed_manuals"),
    ):
        for k in result[section][done]:
            result[section][pending].pop(k, None)

    return {s: {n: list(v.values()) for n, v in lists.items()} for s, lists in result.items()}


def main():
    p = argparse.ArgumentParser(description="Річний звіт ВЦП")
    p.add_argument("--year", type=int, default=2026)
    p.add_argument("--dir", type=Path, default=HERE)
    p.add_argument("--out", type=Path)
    p.add_argument("--template", type=Path, default=HERE / "report_template_annual.html")
    args = p.parse_args()

    files = [args.dir / f"report_{q}_{args.year}.yaml" for q in range(1, 5)]
    missing = [f.name for f in files if not f.exists()]
    if missing:
        print("⚠️  Немає файлів:", ", ".join(missing), file=sys.stderr)
    reports = [yaml.safe_load(f.read_text(encoding="utf-8")) or {} for f in files if f.exists()]
    if not reports:
        sys.exit("Не знайдено жодного квартального YAML.")

    # Дані про автора — з останнього кварталу
    data = merge(reports)
    env = Environment(loader=FileSystemLoader(str(args.template.parent)),
                      autoescape=select_autoescape(["html"]))
    env.filters["valid_items"] = lambda items: [i for i in items or [] if is_filled(i)]
    env.filters["doi"] = extract_doi
    env.filters["url"] = extract_url
    html = env.get_template(args.template.name).render(
        meta=reports[-1].get("meta", {}),
        year=args.year,
        generated=datetime.now().strftime("%d.%m.%Y %H:%M"),
        **data,
    )
    out = args.out or args.dir / f"report_{args.year}.html"
    out.write_text(html, encoding="utf-8")
    print(f"✅  Звіт збережено: {out}")


if __name__ == "__main__":
    main()
