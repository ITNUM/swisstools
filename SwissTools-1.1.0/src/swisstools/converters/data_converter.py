"""Convertisseur de tableurs et données structurées (CSV, Excel .xlsx, JSON -> XLSX/CSV/JSON/HTML/PDF/TXT)."""

from __future__ import annotations

import csv
import html
import io
import json
import re
from pathlib import Path
from typing import Any, Optional

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from ..formats import canonical_ext
from .base import (
    CancelCheck,
    ConversionOptions,
    ConversionResult,
    ProgressCallback,
    check_cancelled,
    notify,
    resolve_output_path,
)
from .document_converter import BASE_HTML_CSS, render_html_to_pdf


def _decode_bytes(raw: bytes) -> str:
    for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
        try:
            return raw.decode(enc)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def _read_csv(path: Path) -> tuple[list[str], list[list[Any]]]:
    text = _decode_bytes(path.read_bytes())
    sample = text[:8192]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
        delimiter = dialect.delimiter
    except csv.Error:
        delimiter = ";" if sample.count(";") > sample.count(",") else ","

    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    rows = [row for row in reader if any(cell.strip() for cell in row)]
    if not rows:
        return [], []
    headers = [str(c) for c in rows[0]]
    data_rows = rows[1:]
    return headers, data_rows


def _read_xlsx(path: Path) -> tuple[list[str], list[list[Any]]]:
    wb = load_workbook(filename=str(path), read_only=True, data_only=True)
    try:
        ws = wb.active
        all_rows = [list(r) for r in ws.iter_rows(values_only=True)]
    finally:
        wb.close()

    non_empty = [r for r in all_rows if any(v is not None and str(v).strip() != "" for v in r)]
    if not non_empty:
        return [], []
    headers = ["" if c is None else str(c) for c in non_empty[0]]
    data_rows = [["" if v is None else v for v in r] for r in non_empty[1:]]
    return headers, data_rows


def _read_json(path: Path) -> tuple[list[str], list[list[Any]]]:
    text = _decode_bytes(path.read_bytes())
    payload = json.loads(text)

    if isinstance(payload, list):
        if not payload:
            return [], []
        if all(isinstance(item, dict) for item in payload):
            headers: list[str] = []
            for item in payload:
                for k in item.keys():
                    if str(k) not in headers:
                        headers.append(str(k))
            rows = []
            for item in payload:
                row = []
                for h in headers:
                    val = item.get(h, "")
                    if isinstance(val, (dict, list)):
                        val = json.dumps(val, ensure_ascii=False)
                    row.append("" if val is None else val)
                rows.append(row)
            return headers, rows
        if all(isinstance(item, list) for item in payload):
            headers = [str(c) for c in payload[0]]
            return headers, payload[1:]
        return ["valeur"], [[item] for item in payload]

    if isinstance(payload, dict):
        # Si c'est un dict {clé: valeur}, convertir en table clé/valeur
        rows = []
        for k, v in payload.items():
            if isinstance(v, (dict, list)):
                v = json.dumps(v, ensure_ascii=False)
            rows.append([str(k), "" if v is None else v])
        return ["clé", "valeur"], rows

    return ["valeur"], [[payload]]


_SAFE_SIGNED_NUMBER_RE = re.compile(r"^[+-]\s*\d[\d\s.,/-]*$")


def _sanitize_csv_cell(value: Any) -> Any:
    """Neutralise l'injection de formules CSV/Excel (=, @, +CMD...) sans altérer les nombres signés ou téléphones."""
    if value is None:
        return ""
    if not isinstance(value, str):
        return value
    stripped = value.lstrip(" ")
    if not stripped:
        return value
    first = stripped[0]
    if first in ("=", "@", "\t", "\r", "\n"):
        return "'" + value
    if first in ("+", "-") and not _SAFE_SIGNED_NUMBER_RE.match(stripped):
        return "'" + value
    return value


def _write_csv(out_path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    # utf-8-sig garantit l'ouverture propre des accents dans Microsoft Excel sur Windows
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=";")
        if headers:
            writer.writerow([_sanitize_csv_cell(h) for h in headers])
        for row in rows:
            writer.writerow([_sanitize_csv_cell(v) for v in row])


def _write_xlsx(out_path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    wb = Workbook()
    ws = wb.active
    ws.title = "Données"

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(bold=True, color="FFFFFF")

    if headers:
        ws.append(headers)
        for col_idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill = header_fill
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")
        ws.freeze_panes = "A2"

    for row in rows:
        ws.append(["" if v is None else v for v in row])

    # Ajustement automatique de la largeur des colonnes
    col_count = max(len(headers), max((len(r) for r in rows), default=0))
    for col_idx in range(1, col_count + 1):
        max_len = 10
        if col_idx <= len(headers):
            max_len = max(max_len, len(str(headers[col_idx - 1])) + 4)
        for row in rows[:200]:
            if col_idx <= len(row):
                max_len = max(max_len, min(50, len(str(row[col_idx - 1])) + 3))
        ws.column_dimensions[get_column_letter(col_idx)].width = max_len

    wb.save(str(out_path))


def _write_json(out_path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    if headers:
        records = []
        for row in rows:
            rec = {}
            for idx, key in enumerate(headers):
                rec[key or f"col_{idx + 1}"] = row[idx] if idx < len(row) else ""
            records.append(rec)
        payload: Any = records
    else:
        payload = rows
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def _build_table_html(title: str, headers: list[str], rows: list[list[Any]]) -> str:
    head_html = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    body_rows = []
    for row in rows:
        cells = "".join(f"<td>{html.escape(str(v))}</td>" for v in row)
        body_rows.append(f"<tr>{cells}</tr>")
    return (
        f"<h2>{html.escape(title)}</h2>"
        f"<table><thead><tr>{head_html}</tr></thead>"
        f"<tbody>{''.join(body_rows)}</tbody></table>"
    )


def _write_txt(out_path: Path, headers: list[str], rows: list[list[Any]]) -> None:
    all_rows = ([headers] if headers else []) + [[str(v) for v in r] for r in rows]
    if not all_rows:
        out_path.write_text("", encoding="utf-8")
        return
    col_count = max(len(r) for r in all_rows)
    widths = [0] * col_count
    for r in all_rows:
        for i, cell in enumerate(r):
            widths[i] = max(widths[i], len(cell))
    lines = []
    for idx, r in enumerate(all_rows):
        padded = [
            (r[i] if i < len(r) else "").ljust(widths[i])
            for i in range(col_count)
        ]
        lines.append(" | ".join(padded))
        if idx == 0 and headers:
            lines.append("-+-".join("-" * w for w in widths))
    out_path.write_text("\n".join(lines), encoding="utf-8")


def convert_data(
    input_path: Path,
    target_format: str,
    options: ConversionOptions,
    progress_cb: Optional[ProgressCallback] = None,
    cancel_check: Optional[CancelCheck] = None,
) -> ConversionResult:
    source = canonical_ext(input_path.suffix)
    target = canonical_ext(target_format)
    out_path = resolve_output_path(input_path, target, options)

    check_cancelled(cancel_check)
    notify(progress_cb, 20, f"Lecture des données ({source.upper()})...")

    if source == "csv":
        headers, rows = _read_csv(input_path)
    elif source == "xlsx":
        headers, rows = _read_xlsx(input_path)
    elif source == "json":
        headers, rows = _read_json(input_path)
    else:
        raise ValueError(f"Format de données source non pris en charge : {source}")

    check_cancelled(cancel_check)
    notify(progress_cb, 65, f"Écriture vers {target.upper()} ({len(rows)} lignes)...")

    if target == "csv":
        _write_csv(out_path, headers, rows)
    elif target == "xlsx":
        _write_xlsx(out_path, headers, rows)
    elif target == "json":
        _write_json(out_path, headers, rows)
    elif target == "html":
        table_html = _build_table_html(input_path.stem, headers, rows)
        full_html = (
            "<!DOCTYPE html><html><head><meta charset='utf-8'>"
            f"<title>{html.escape(input_path.stem)}</title>{BASE_HTML_CSS}"
            f"</head><body>{table_html}</body></html>"
        )
        out_path.write_text(full_html, encoding="utf-8")
    elif target == "pdf":
        table_html = _build_table_html(input_path.stem, headers, rows)
        render_html_to_pdf(table_html, out_path, landscape=(len(headers) > 5))
    elif target == "txt":
        _write_txt(out_path, headers, rows)
    else:
        raise ValueError(f"Format de données cible non pris en charge : {target}")

    notify(progress_cb, 100, "Terminé")
    return ConversionResult(
        success=True,
        input_path=input_path,
        target_format=target,
        output_paths=[out_path],
        message=f"Converti en {out_path.name} ({len(rows)} lignes)",
    )
