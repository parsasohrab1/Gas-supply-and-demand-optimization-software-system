"""Pinned EIA monthly end-use workbook.

The file is the 30 October 2026 release of the U.S. Energy Information Administration
table "U.S. Natural Gas Consumption by End Use". EIA materials are U.S. government
works. The loader refuses a file whose SHA-256 does not match this snapshot.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

import xlrd

ROOT = Path(__file__).resolve().parents[1]
WORKBOOK = ROOT / "data" / "eia" / "NG_CONS_SUM_DCU_NUS_M.xls"
WORKBOOK_SHA256 = "f63c9385c6e0b69785e9079b2dbdf3a197c12bab99dd62e6a18fb15b5b43291a"
WORKBOOK_BYTES = 80896
RELEASE_DATE = "2026-10-30"
SOURCE_PAGE = "https://www.eia.gov/dnav/ng/ng_cons_sum_dcu_nus_m.htm"
DOWNLOAD_URL = "https://www.eia.gov/dnav/ng/xls/NG_CONS_SUM_DCU_NUS_M.xls"
DATASET_NAME = "U.S. Natural Gas Consumption by End Use"
DATA_LICENSE = "US-government-public-domain"
UNIT = "MMcf"

SERIES = (
    ("residential", "N3010US2"),
    ("commercial", "N3020US2"),
    ("industrial", "N3035US2"),
    ("electric_power", "N3045US2"),
)


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _release_date(contents: xlrd.sheet.Sheet) -> str:
    for row in range(contents.nrows):
        for col in range(contents.ncols - 1):
            if contents.cell_value(row, col) != "Release Date:":
                continue
            month, day, year = str(contents.cell_value(row, col + 1)).split("/")
            return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    raise RuntimeError("workbook has no release date")


def _integer_cell(cell: object, series_id: str, month: str) -> int:
    number = float(cell)
    if abs(number - round(number)) > 1e-6:
        raise RuntimeError(f"{series_id} {month} is not an integer MMcf value")
    return int(round(number))


def _assert_monthly(months: list[str]) -> None:
    def parts(token: str) -> tuple[int, int]:
        year, month = token.split("-")
        return int(year), int(month)

    def advance(year: int, month: int) -> tuple[int, int]:
        if month == 12:
            return year + 1, 1
        return year, month + 1

    cursor = parts(months[0])
    for token in months[1:]:
        cursor = advance(*cursor)
        if parts(token) != cursor:
            raise RuntimeError(f"months are not contiguous at {token}")


def load_end_use() -> dict:
    """Return months and four end-use series on their common complete window."""
    if not WORKBOOK.exists():
        raise RuntimeError(f"missing pinned workbook {WORKBOOK}")
    size = WORKBOOK.stat().st_size
    digest = sha256_file(WORKBOOK)
    if size != WORKBOOK_BYTES or digest != WORKBOOK_SHA256:
        raise RuntimeError(f"workbook sha256 {digest} size {size} does not match the pin")
    book = xlrd.open_workbook(WORKBOOK)
    release = _release_date(book.sheet_by_name("Contents"))
    if release != RELEASE_DATE:
        raise RuntimeError(f"release date {release} does not match {RELEASE_DATE}")
    sheet = book.sheet_by_name("Data 1")
    keys = [sheet.cell_value(1, col) for col in range(sheet.ncols)]
    column_of = {}
    for series_id, key in SERIES:
        if key not in keys:
            raise RuntimeError(f"workbook is missing {key}")
        column_of[series_id] = keys.index(key)
    months: list[str] = []
    values = {series_id: [] for series_id, _key in SERIES}
    for row in range(3, sheet.nrows):
        stamp = xlrd.xldate_as_datetime(sheet.cell_value(row, 0), book.datemode)
        month = f"{stamp.year:04d}-{stamp.month:02d}"
        cells = [sheet.cell_value(row, column_of[series_id]) for series_id, _key in SERIES]
        if any(cell == "" or cell is None for cell in cells):
            continue
        months.append(month)
        for series_id, cell in zip((item[0] for item in SERIES), cells, strict=True):
            values[series_id].append(_integer_cell(cell, series_id, month))
    if len(months) < 24:
        raise RuntimeError("complete window is too short")
    _assert_monthly(months)
    return {
        "months": months,
        "values": values,
        "sha256": digest,
        "release_date": release,
        "n_months": len(months),
        "month_start": months[0],
        "month_end": months[-1],
    }
