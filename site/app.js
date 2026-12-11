(() => {
  "use strict";

  // 표 열 정의. key는 data.js의 필드명과 같습니다.
  const COLUMNS = [
    { key: "code", label: "코드", type: "text" },
    { key: "name", label: "종목", type: "text" },
    { key: "net", label: "순매수 수요(백만원)", type: "amount" },
    { key: "buy", label: "매수 수요(백만원)", type: "amount" },
    { key: "sell", label: "매도 수요(백만원)", type: "amount" },
    { key: "mcapRatio", label: "시가총액 대비(%)", type: "ratio" },
    { key: "advRatio", label: "60일 평균 거래대금 대비(%)", type: "ratio" },
    { key: "etf", label: "주요 매수·매도 ETF TOP3", type: "etf" },
  ];
  const isNumeric = (column) => column.type === "amount" || column.type === "ratio";
  const classAttr = (column) =>
    isNumeric(column) ? ' class="number"' : column.type === "etf" ? ' class="etf"' : "";

  const amountFormat = new Intl.NumberFormat("ko-KR", {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2,
  });
  const collator = new Intl.Collator("ko", { numeric: true });

  const el = {
    updatedAt: document.getElementById("updated-at"),
    search: document.getElementById("search"),
    sortKeyRadios: document.querySelectorAll('input[name="sort-key"]'),
    sortDirectionRadios: document.querySelectorAll('input[name="sort-direction"]'),
    notice: document.getElementById("notice"),
    tableWrap: document.getElementById("table-wrap"),
    head: document.getElementById("table-head"),
    body: document.getElementById("table-body"),
  };

  const state = { query: "", sortKey: "net", ascending: false };

  // ---------- 표시 형식 ----------

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;")
      .replace(/'/g, "&#39;");
  }

  function formatEtf(value) {
    if (value === null || value === undefined) return "—";
    if (Array.isArray(value)) {
      return value
        .map(([rank, name]) => `<div><strong>${rank}위</strong> ${escapeHtml(name)}</div>`)
        .join("");
    }
    return escapeHtml(value).replace(/\n/g, "<br>");
  }

  function formatCell(column, value) {
    if (column.type === "etf") return formatEtf(value);
    if (value === null || value === undefined) return "—";
    if (column.type === "amount") return amountFormat.format(value);
    if (column.type === "ratio") return `${value.toFixed(4)}%`;
    return escapeHtml(value);
  }

  // ---------- 정렬 ----------

  function sortValue(column, row) {
    const value = row[column.key];
    if (value === null || value === undefined) return null;
    if (column.type === "etf" && Array.isArray(value)) {
      return value.map(([rank, name]) => `${rank}. ${name}`).join("\n");
    }
    return value;
  }

  function compareRows(column, ascending) {
    const numeric = isNumeric(column);
    return (left, right) => {
      const a = sortValue(column, left);
      const b = sortValue(column, right);
      // 값이 없는 행은 정렬 방향과 관계없이 항상 맨 아래로 보냅니다.
      if (a === null && b === null) return 0;
      if (a === null) return 1;
      if (b === null) return -1;
      const result = numeric ? a - b : collator.compare(a, b);
      return ascending ? result : -result;
    };
  }

  // ---------- 화면 갱신 ----------

  function renderHead() {
    el.head.innerHTML = COLUMNS.map((column) => {
      return (
        `<th scope="col"${classAttr(column)} aria-sort="none">` +
        `<button type="button" data-key="${column.key}">` +
        `${escapeHtml(column.label)}<span class="arrow" aria-hidden="true"></span>` +
        "</button></th>"
      );
    }).join("");
  }

  function syncSortIndicators() {
    for (const th of el.head.children) {
      const active = th.querySelector("button").dataset.key === state.sortKey;
      th.setAttribute("aria-sort", active ? (state.ascending ? "ascending" : "descending") : "none");
      th.querySelector(".arrow").textContent = active ? (state.ascending ? " ↑" : " ↓") : "";
    }
    // 헤더로 라디오에 없는 열을 정렬하면 정렬 기준 라디오는 선택 해제합니다.
    for (const radio of el.sortKeyRadios) radio.checked = radio.value === state.sortKey;
    for (const radio of el.sortDirectionRadios) {
      radio.checked = radio.value === (state.ascending ? "asc" : "desc");
    }
  }

  function visibleRows(rows) {
    const query = state.query.toLowerCase();
    const filtered = query
      ? rows.filter(
          (row) =>
            row.name.toLowerCase().includes(query) || row.code.toLowerCase().includes(query)
        )
      : rows.slice();
    const column = COLUMNS.find((c) => c.key === state.sortKey);
    return filtered.sort(compareRows(column, state.ascending));
  }

  function renderBody(rows) {
    const shown = visibleRows(rows);
    const empty = shown.length === 0;

    el.tableWrap.hidden = empty;
    el.notice.hidden = !empty;
    el.notice.textContent = empty ? "표시할 종목이 없습니다." : "";

    el.body.innerHTML = shown
      .map((row) => {
        const cells = COLUMNS.map(
          (column) =>
            `<td${classAttr(column)}><div class="cell-value">${formatCell(column, row[column.key])}</div></td>`
        );
        return `<tr>${cells.join("")}</tr>`;
      })
      .join("");

    syncSortIndicators();
  }

  function showError(message) {
    el.tableWrap.hidden = true;
    el.notice.hidden = false;
    el.notice.classList.add("error");
    el.notice.textContent = message;
  }

  // ---------- 시작 ----------
  function renderFlowRankings(data) {
    const section = document.getElementById("etf-flow-rankings");
    const inflows = data.inflowTop10 ?? [];
    const outflows = data.outflowTop10 ?? [];
    const formatAmount = new Intl.NumberFormat("ko-KR", {
      minimumFractionDigits: 2,
      maximumFractionDigits: 2,
      signDisplay: "exceptZero",
    });

    const maxAmount = Math.max(
      0, ...[...inflows, ...outflows].map(({ amount }) => Math.abs(amount))
    );

    function renderList(id, rows) {
      const list = document.getElementById(id);
      list.replaceChildren();

      if (rows.length === 0) {
        const item = document.createElement("li");
        item.textContent = "해당 ETF 없음";
        list.appendChild(item);
        return;
      }

      for (const row of rows) {
        const item = document.createElement("li");
        const label = document.createElement("div");
        label.className = "flow-label";

        const name = document.createElement("span");
        name.textContent = row.name;
        const amount = document.createElement("span");
        amount.className = "flow-amount";
        amount.textContent = `${formatAmount.format(row.amount / 100)}억원`;
        label.append(name, amount);

        const track = document.createElement("div");
        track.className = "flow-track";
        track.setAttribute("aria-hidden", "true");
        const bar = document.createElement("div");
        bar.className = "flow-bar";
        bar.style.width = `${maxAmount ? Math.abs(row.amount) / maxAmount * 100 : 0}%`;
        track.append(bar);

        item.append(label, track);
        list.append(item);
      }
    }

    renderList("etf-inflow-list", inflows);
    renderList("etf-outflow-list", outflows);
    section.hidden = inflows.length === 0 && outflows.length === 0;
  }
  function init() {
    const data = window.STOCK_DEMAND;
    if (data) renderFlowRankings(data);
    if (!data || !Array.isArray(data.rows)) {
      showError("데이터 파일(data.js)을 불러오지 못했습니다. scripts/build_data.py를 먼저 실행하세요.");
      return;
    }

    if (data.updatedAt) {
      el.updatedAt.textContent = `집계 실행 시각 ${data.updatedAt}`;
      el.updatedAt.hidden = false;
    }

    const rows = data.rows;
    const render = () => renderBody(rows);

    renderHead();
    render();

    el.search.addEventListener("input", () => {
      state.query = el.search.value.trim();
      render();
    });

    for (const radio of el.sortKeyRadios) {
      radio.addEventListener("change", () => {
        state.sortKey = radio.value;
        render();
      });
    }

    for (const radio of el.sortDirectionRadios) {
      radio.addEventListener("change", () => {
        state.ascending = radio.value === "asc";
        render();
      });
    }

    // 헤더 클릭: 같은 열이면 방향 전환, 새 열이면 숫자는 높은 순·문자는 가나다순부터.
    el.head.addEventListener("click", (event) => {
      const button = event.target.closest("button[data-key]");
      if (!button) return;
      const column = COLUMNS.find((c) => c.key === button.dataset.key);
      if (column.key === state.sortKey) {
        state.ascending = !state.ascending;
      } else {
        state.sortKey = column.key;
        state.ascending = !isNumeric(column);
      }
      render();
    });
  }

  init();
})();
