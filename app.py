# ETF 수급 대시보드
from html import escape
from pathlib import Path
import re

import pandas as pd
import streamlit as st
from streamlit.components.v1 import declare_component


st.set_page_config(page_title="ETF 수급 대시보드", layout="wide")
st.markdown(
    """
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Noto+Serif+KR:wght@700&display=swap');

    h1.etf-dashboard-title {
        font-family: "Noto Serif KR", "Noto Serif CJK KR", "Batang", serif;
        font-weight: 700;
    }
    </style>

    <h1 class="etf-dashboard-title">ETF 수급 대시보드</h1>
    """,
    unsafe_allow_html=True,
)

app_dir = Path(__file__).resolve().parent
excel_path = app_dir / "stock_demand.xlsx"
component_dir = app_dir / "sortable_table"

amount_columns = ["순매수 수요", "매수 수요", "매도 수요"]
ratio_columns = ["시가총액 대비", "60일 평균 거래대금 대비"]
numeric_columns = amount_columns + ratio_columns
etf_column = "주요 매수·매도 ETF TOP3"
columns = ["코드", "종목", *numeric_columns, etf_column]


@st.cache_data(show_spinner=False, max_entries=2)
def load_stock_demand(path, modified_at):
    # modified_at은 엑셀을 다시 저장했을 때 캐시를 갱신하는 데 사용합니다.
    with pd.ExcelFile(path, engine="openpyxl") as workbook:
        data = workbook.parse(
            "stock_demand", usecols="A:H", header=0, dtype=str
        )
        updated = workbook.parse(
            "stock_demand", usecols="K", header=None, nrows=1
        )
    return data, updated


if not excel_path.is_file():
    st.error(f"app.py와 같은 폴더에서 {excel_path.name} 파일을 찾을 수 없습니다.")
    st.stop()

if not (component_dir / "index.html").is_file():
    st.error("정렬 컴포넌트가 없습니다. 주피터에서 첫 번째 셀을 실행하세요.")
    st.stop()

df, updated = load_stock_demand(
    str(excel_path),
    excel_path.stat().st_mtime_ns,
)

if not updated.empty and pd.notna(updated.iat[0, 0]):
    st.caption(f"집계 실행 시각 {updated.iat[0, 0]}")

df.columns = columns
df = df.dropna(subset=["코드", "종목"]).copy()

# 원 단위 금액을 백만원으로 변환합니다.
for column in amount_columns:
    df[column] = pd.to_numeric(df[column], errors="coerce") / 1_000_000

# 엑셀에 저장된 비율을 퍼센트로 변환합니다.
for column in ratio_columns:
    df[column] = pd.to_numeric(df[column], errors="coerce") * 100

search = st.text_input("종목명 또는 종목코드 검색").strip()

sort_column = st.radio(
    "정렬 기준",
    ["순매수 수요", *ratio_columns],
    horizontal=True,
)
sort_direction = st.radio(
    "정렬 방향",
    ["높은 순", "낮은 순"],
    horizontal=True,
)
ascending = sort_direction == "낮은 순"

if search:
    matches = (
        df["종목"].str.contains(search, case=False, regex=False, na=False)
        | df["코드"].str.contains(search, case=False, regex=False, na=False)
    )
    df = df.loc[matches]

df = df.sort_values(sort_column, ascending=ascending, kind="stable")

if df.empty:
    st.info("표시할 종목이 없습니다.")
    st.stop()


def format_etf_ranks(value):
    if pd.isna(value) or not str(value).strip():
        return "—"

    # 실제 줄바꿈과 문자로 저장된 \n을 모두 처리합니다.
    text = str(value).replace("\\r\\n", "\n").replace("\\n", "\n")
    text = text.replace("\r\n", "\n").replace("\r", "\n").strip()

    ranks = re.findall(
        r"(?:^|\s+)([1-3])\.\s+(.*?)(?=\s+[1-3]\.\s+|$)",
        text,
        flags=re.DOTALL,
    )
    if not ranks:
        return escape(text).replace("\n", "<br>")

    lines = []
    for rank, name in ranks:
        name = escape(" ".join(name.split()))
        lines.append(f"<div><strong>{rank}위</strong> {name}</div>")

    return "".join(lines)


def render_cell(column, value, label):
    if column in amount_columns:
        content = "—" if pd.isna(value) else f"{value:,.2f}"
    elif column in ratio_columns:
        content = "—" if pd.isna(value) else f"{value:.4f}%"
    elif column == etf_column:
        content = format_etf_ranks(value)
    else:
        content = escape(str(value))

    css_class = "number" if column in numeric_columns else ""

    # 표에 표시하는 반올림값과 정렬에 사용하는 값을 구분합니다.
    sort_value = "" if pd.isna(value) else str(value).strip()

    return (
        f'<td class="{css_class}" data-sort-value="{escape(sort_value, quote=True)}">'
        f'<span class="mobile-label">{escape(label)}</span>'
        f'<div class="cell-value">{content}</div></td>'
    )


labels = {}
for column in columns:
    if column in amount_columns:
        labels[column] = f"{column}(백만원)"
    elif column in ratio_columns:
        labels[column] = f"{column}(%)"
    else:
        labels[column] = column

header_cells = []
for index, column in enumerate(columns):
    css_class = "number" if column in numeric_columns else ""
    header_cells.append(
        f'<th scope="col" class="{css_class}" aria-sort="none">'
        f'<button type="button" data-column="{index}">'
        f'{escape(labels[column])}<span class="arrow" aria-hidden="true"></span>'
        '</button></th>'
    )

headers = "".join(header_cells)

rows = []
for values in df.itertuples(index=False, name=None):
    cells = "".join(
        render_cell(column, value, labels[column])
        for column, value in zip(columns, values)
    )
    rows.append(f"<tr>{cells}</tr>")

styles = """
<style>
.etf-table {
    width: 100%;
    border-collapse: collapse;
    font-size: .9rem;
}
.etf-table th, .etf-table td {
    padding: .65rem;
    vertical-align: top;
    text-align: left;
}
.etf-table th, .etf-table td {
    border-bottom: 1px solid #d9dee7;
}
.etf-table th.number, .etf-table td.number {
    text-align: right;
    font-variant-numeric: tabular-nums;
}
.etf-table .number .cell-value {
    white-space: nowrap;
}
.etf-table .cell-value {
    min-width: 0;
    overflow-wrap: anywhere;
}
.etf-table .mobile-label {
    display: none;
}

.etf-table-scroll {
    width: 100%;
    overflow-x: auto;
}

@media (max-width: 900px) {
    .etf-table {
        min-width: 1050px;
    }

    .etf-table th button {
        min-height: 44px;
        padding: .25rem 0;
    }
}

</style>
"""

table_markup = (
    styles
    + '<div class="etf-table-scroll" role="region" '
    + 'aria-label="종목별 ETF 수급 표" tabindex="0">'
    + f'<table class="etf-table"><thead><tr>{headers}</tr></thead>'
    + f'<tbody>{"".join(rows)}</tbody></table>'
    + '</div>'
)

sortable_table = declare_component(
    "etf_sortable_table",
    path=str(component_dir),
)

sortable_table(
    markup=table_markup,
    column=columns.index(sort_column),
    ascending=ascending,
    key="stock_demand_table",
)
