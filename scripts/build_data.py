"""stock_demand.xlsx를 읽어 GitHub Pages에 올릴 정적 사이트(dist/)를 만듭니다.

사용법 (레포 최상위 폴더에서):
    python scripts/build_data.py
    python scripts/build_data.py --xlsx 다른경로.xlsx --out dist
"""

from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

from openpyxl import load_workbook

ROOT = Path(__file__).resolve().parent.parent
SITE_DIR = ROOT / "site"
DEFAULT_XLSX = ROOT / "data" / "stock_demand.xlsx"
DEFAULT_OUT = ROOT / "dist"

SHEET_NAME = "stock_demand"

# A~H열 헤더. 열 구성이 바뀌면 단위가 바뀌었을 수 있으므로 빌드를 멈춥니다.
EXPECTED_HEADERS = (
    "코드",
    "종목",
    "순매수 수요(원)",
    "매수 수요(원)",
    "매도 수요(원)",
    "시가총액 대비 순매수 수요(%)",
    "60일평균거래대금 대비 순매수 수요(%)",
    "주요 매수/매도 ETF TOP3",
)
UPDATED_AT_COLUMN = 10  # K열(0부터 셈). K1에 집계 실행 시각이 있습니다.

AMOUNT_SCALE = 1_000_000  # 원 → 백만원
RATIO_SCALE = 100  # 엑셀에 저장된 비율 → 퍼센트 (기존 Streamlit 앱과 동일)

# index.html에서 캐시 무효화용 ?v=해시를 붙일 파일
STAMPED_ASSETS = ("style.css", "app.js", "data.js")

ETF_RANK_PATTERN = re.compile(r"(?:^|\s+)([1-3])\.\s+(.*?)(?=\s+[1-3]\.\s+|$)", re.DOTALL)


def clean_text(value) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    return str(value).strip()


def to_number(value) -> float | None:
    """숫자로 바꿀 수 없으면 None (기존 pd.to_numeric(errors="coerce")와 같은 역할)."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        number = float(value)
    else:
        try:
            number = float(str(value).strip())
        except ValueError:
            return None
    if math.isnan(number) or math.isinf(number):
        return None
    return number


def to_million_won(value) -> float | None:
    number = to_number(value)
    return None if number is None else number / AMOUNT_SCALE


def to_percent(value) -> float | None:
    number = to_number(value)
    return None if number is None else number * RATIO_SCALE


def format_updated_at(value) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.strftime("%Y-%m-%d %H:%M:%S")
    if isinstance(value, date):
        return value.isoformat()
    text = str(value).strip()
    return text or None


def parse_etf_ranks(value):
    """'1. A (매수 …)\\n2. B …' → [[1, "A (매수 …)"], [2, "B …"]].

    순위 형식이 아니면 원문 문자열을, 비어 있으면 None을 돌려줍니다.
    """
    if value is None:
        return None
    text = str(value)
    if not text.strip():
        return None

    # 실제 줄바꿈과 문자로 저장된 \n을 모두 처리합니다.
    text = text.replace("\\r\\n", "\n").replace("\\n", "\n")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    ranks = ETF_RANK_PATTERN.findall(text)
    if not ranks:
        return text
    return [[int(rank), " ".join(name.split())] for rank, name in ranks]


def read_stock_demand(path: Path) -> dict:
    workbook = load_workbook(path, read_only=True, data_only=True)
    try:
        if SHEET_NAME not in workbook.sheetnames:
            sys.exit(f"[오류] '{SHEET_NAME}' 시트가 없습니다. 시트 목록: {workbook.sheetnames}")

        rows = workbook[SHEET_NAME].iter_rows(values_only=True)
        header_row = list(next(rows, ()))

        headers = tuple(clean_text(cell) for cell in (header_row + [None] * 8)[:8])
        if headers != EXPECTED_HEADERS:
            sys.exit(
                "[오류] A~H열 헤더가 예상과 다릅니다. 단위가 바뀌었을 수 있어 빌드를 멈춥니다.\n"
                f"  예상: {list(EXPECTED_HEADERS)}\n"
                f"  실제: {list(headers)}"
            )

        updated_at = None
        if len(header_row) > UPDATED_AT_COLUMN:
            updated_at = format_updated_at(header_row[UPDATED_AT_COLUMN])

        records = []
        for row in rows:
            cells = (list(row) + [None] * 8)[:8]
            code, name = clean_text(cells[0]), clean_text(cells[1])
            if not code or not name:
                continue
            
            # 매수·매도 수요가 모두 0인 종목은 공개 표에서 제외합니다.
            if to_million_won(cells[3]) == 0 and to_million_won(cells[4]) == 0:
                continue
            
            records.append(
                {
                    "code": code,
                    "name": name,
                    "net": to_million_won(cells[2]),
                    "buy": to_million_won(cells[3]),
                    "sell": to_million_won(cells[4]),
                    "mcapRatio": to_percent(cells[5]),
                    "advRatio": to_percent(cells[6]),
                    "etf": parse_etf_ranks(cells[7]),
                }
            )
        flow_records = []
        if "etf_flow" in workbook.sheetnames:
            for code, name, amount in workbook["etf_flow"].iter_rows(
                min_row=2, max_col=3, values_only=True
            ):
                code = clean_text(code)
                name = clean_text(name)
                amount = to_million_won(amount)
                if code and name and amount is not None and amount != 0:
                    flow_records.append(
                        {"code": code, "name": name, "amount": amount}
                    )
    finally:
        workbook.close()

    if not records:
        sys.exit("[오류] 코드와 종목이 모두 있는 행이 하나도 없습니다.")

    inflows = sorted(
        (row for row in flow_records if row["amount"] > 0),
        key=lambda row: row["amount"],
        reverse=True,
    )
    outflows = sorted(
        (row for row in flow_records if row["amount"] < 0),
        key=lambda row: row["amount"],
    )

    return {
        "updatedAt": updated_at,
        "rows": records,
        "inflowTop10": inflows[:10],
        "outflowTop10": outflows[:10],
    }


def stamp_assets(index_html: str, out_dir: Path) -> str:
    for name in STAMPED_ASSETS:
        target = f'"{name}"'
        if index_html.count(target) != 1:
            sys.exit(f"[오류] index.html에서 {target} 참조를 정확히 1개 찾지 못했습니다.")
        digest = hashlib.sha256((out_dir / name).read_bytes()).hexdigest()[:10]
        index_html = index_html.replace(target, f'"{name}?v={digest}"')
    return index_html


def build(xlsx_path: Path, out_dir: Path) -> None:
    if not xlsx_path.is_file():
        sys.exit(f"[오류] 엑셀 파일이 없습니다: {xlsx_path}")

    data = read_stock_demand(xlsx_path)

    shutil.copytree(SITE_DIR, out_dir, dirs_exist_ok=True)

    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    (out_dir / "data.js").write_text(f"window.STOCK_DEMAND = {payload};\n", encoding="utf-8")

    index_path = out_dir / "index.html"
    index_path.write_text(
        stamp_assets(index_path.read_text(encoding="utf-8"), out_dir), encoding="utf-8"
    )

    print(f"완료: {len(data['rows']):,}개 종목, 집계 실행 시각 {data['updatedAt'] or '없음'}")
    print(f"출력: {out_dir}")


def main() -> None:
    parser = argparse.ArgumentParser(description="stock_demand.xlsx → 정적 사이트 빌드")
    parser.add_argument("--xlsx", type=Path, default=DEFAULT_XLSX, help="입력 엑셀 경로")
    parser.add_argument("--out", type=Path, default=DEFAULT_OUT, help="출력 폴더")
    args = parser.parse_args()
    build(args.xlsx.resolve(), args.out.resolve())


if __name__ == "__main__":
    main()
