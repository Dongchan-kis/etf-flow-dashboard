# ETF 수급 대시보드

`data/stock_demand.xlsx`를 읽어 만든 정적 웹페이지입니다. GitHub Pages로 배포합니다.

## 구조

```
├─ data/stock_demand.xlsx        ← 데이터 (이 파일만 바꾸면 됨)
├─ scripts/build_data.py         ← 엑셀 → dist/ 사이트 생성
├─ site/                         ← 화면 원본 (index.html, app.js, style.css)
├─ requirements.txt              ← 빌드용 (openpyxl)
└─ .github/workflows/deploy.yml  ← main에 push하면 빌드 후 Pages 배포
```

`dist/`는 빌드할 때마다 새로 만들어지므로 레포에 올리지 않습니다(`.gitignore`).

## 처음 한 번 설정

레포 **Settings → Pages → Build and deployment → Source**에서 **GitHub Actions**를 선택합니다.

## 데이터 갱신

1. 새 `stock_demand.xlsx`로 `data/stock_demand.xlsx`를 교체하고 main에 push(또는 웹에서 업로드 후 커밋)합니다.
2. **Actions** 탭에서 `Deploy to GitHub Pages`가 초록색으로 끝나면 반영된 것입니다.

엑셀 A~H열 헤더가 `scripts/build_data.py`의 `EXPECTED_HEADERS`와 다르면 빌드가 실패하고, 사이트는 직전 버전이 그대로 유지됩니다. 헤더를 바꿨다면 이 값도 같이 고치세요.

## 로컬에서 미리보기

```bat
python -m pip install -r requirements.txt
python scripts/build_data.py
```

만들어진 `dist\index.html`을 더블클릭하면 브라우저에서 열립니다.
