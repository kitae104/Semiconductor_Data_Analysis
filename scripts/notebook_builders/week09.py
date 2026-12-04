"""9차시 노트북 2종(학생용·정답) 빌더 — 9·10차시 통합(2026-11-24). Orange 중심 차시, 파이썬 최소.

스펙: _workspace/08_architect_spec_merge910.md A-5. 파이썬 PART만 담는다(Orange Tree·Test and Score·Predictions는 .ows). 생활 예제 단계 없음.
활성 개념 4개: Feature/Label(X, y) · train_test_split · fit → predict(짝으로 1개) · accuracy_score.
재사용: read_csv·열 선택(4차시), dropna(5차시), 조건으로 세기(4·7차시), f-string(1차시).
노출 전용: DecisionTreeClassifier(max_depth=4, random_state=42)의 인자, stratify=y, 기준선 (y_test == 1).mean(), round.
노트북: 1 읽고 빈칸 정리(735행) → 2 Feature/Label·학습용/시험용(588/147) → 3 학습·채점(80.3%)
→ 4 새 로트 예측(불합격 예측 1개, 3번째 로트)
→ 5 반도체 데이터 실습(문제 1·2: 온도_C 한 열 모델, 옛 9차시 4단계 그대로).
학생 빈칸은 1~4단계에 3개(dropna, fit, predict). ChatGPT 체험 단계는 2026-12-04 제거.
붙여 넣는 코드가 없으므로 상태가 오염되지 않는다(옛 "Restart" 안내 삭제).
강의 HTML의 코드 블록 4개는 1~4단계 셀을 단계별로 이어 붙인 것과 글자 단위로 같아야 한다.

실행: python scripts/notebook_builders/week09.py [--no-execute]
"""
from _common import NotebookPair, code, look_up, md, step

DATA = "week09_pass_fail_train.csv"
NEW = "week09_new_lots_to_predict.csv"

nb = NotebookPair("week09", "9차시 실습 — 머신러닝 예측 모델 만들고 새 로트 예측하기")

nb.add(
    step(1, "데이터 읽고 빈칸 정리하기"),
    md("공정 기록 750행(교육용 가상 데이터)입니다. `합격여부`: 1 = 합격, -1 = 불합격. "
       "설비 4대(EQ-01~EQ-04)가 여러 공정 기록을 함께 남겼습니다(교육용 가상 기록). "
       "빈칸(NaN)이 있으면 모델 종류에 따라 오류가 나거나 결과가 달라지므로, 5차시의 `dropna()`로 빈칸 행을 먼저 지웁니다.",
       student="공정 기록 750행(교육용 가상 데이터)입니다. `합격여부`: 1 = 합격, -1 = 불합격. "
               "설비 4대(EQ-01~EQ-04)가 여러 공정 기록을 함께 남겼습니다(교육용 가상 기록). "
               "빈칸(NaN)이 있으면 모델 종류에 따라 오류가 나거나 결과가 달라지므로, 빈칸 행을 먼저 지웁니다.\n\n"
               "- 빈칸 행 지우기는 5차시에 배운 함수입니다. 결과가 `(735, 9)`이면 맞습니다."),
    code('import pandas as pd\n'
         '\n'
         f'df = pd.read_csv("{DATA}", encoding="utf-8")\n'
         'print(df.shape)'),
    code("print(df.isna().sum())"),
    code("df = df.dropna()\n"
         "print(df.shape)",
         "# TODO: 빈칸이 있는 행을 지우는 함수 이름을 채우세요. (결과: (735, 9))\n"
         "df = df.____()\n"
         "print(df.shape)"),
)

nb.add(
    step(2, "Feature와 Label 나누고, 학습용·시험용으로 나누기"),
    md("X(Feature) = 모델이 보고 판단할 열 6개, y(Label) = 맞혀야 할 정답 열 `합격여부`. "
       "기록의 80%(588행)로 학습하고, 떼어 둔 20%(147행)로 채점합니다.",
       student="X(Feature) = 모델이 보고 판단할 열 6개, y(Label) = 맞혀야 할 정답 열 `합격여부`. "
               "기록의 80%(588행)로 학습하고, 떼어 둔 20%(147행)로 채점합니다.\n\n"
               "**주의**: X에 `합격여부`를 넣으면 정답을 보고 맞히는 셈이라 정확도가 100%에 가깝게 나옵니다(정답 누설). "
               "`공정명`·`설비번호`는 글자 열이라 오늘은 넣지 않습니다."),
    code('features = ["온도_C", "압력_Pa", "가스유량_slm", "두께_nm", "진공도_mTorr", "습도_pct"]\n'
         'X = df[features]\n'
         'y = df["합격여부"]\n'
         'print(X.shape, y.shape)'),
    code("from sklearn.model_selection import train_test_split\n"
         "\n"
         "X_train, X_test, y_train, y_test = train_test_split(X, y, test_size=0.2, random_state=42, stratify=y)\n"
         "print(len(X_train), len(X_test))"),
    look_up("결정 트리 스무고개"),
)

nb.add(
    step(3, "결정 트리 학습하고 채점하기"),
    md("오늘의 미션: 이 모델이 \"무조건 합격\"이라고 찍는 것(기준선)보다 나은지 비교합니다.",
       student="오늘의 미션: 이 모델이 \"무조건 합격\"이라고 찍는 것(기준선)보다 나은지 비교합니다.\n\n"
               "- 비교 기준: 시험용 147개를 모두 \"합격\"이라고 찍으면 정확도는 78.9%입니다(기준선).\n\n"
               "**주의**: 학습하는 셀을 실행하기 전에 정확도 셀을 실행하면 `NotFittedError`가 납니다."),
    code("from sklearn.tree import DecisionTreeClassifier\n"
         "\n"
         "model = DecisionTreeClassifier(max_depth=4, random_state=42)\n"
         "model.fit(X_train, y_train)",
         "from sklearn.tree import DecisionTreeClassifier\n"
         "\n"
         "model = DecisionTreeClassifier(max_depth=4, random_state=42)\n"
         "# TODO: 학습용 X와 y로 모델을 학습시키는 함수 이름을 채우세요.\n"
         "model.____(X_train, y_train)"),
    code("from sklearn.metrics import accuracy_score\n"
         "\n"
         "acc = accuracy_score(y_test, model.predict(X_test))\n"
         'print(f"정확도: {round(acc * 100, 1)}%")'),
    md("이 모델은 시험용 불합격 31개 중 9개만 잡고 22개를 합격으로 놓쳤습니다. '무조건 합격'은 31개를 모두 놓칩니다. "
       "정확도가 비슷해도 하는 일은 다릅니다 — 실습지 문제 4에서 Orange 헷갈림 표로 같은 것을 셉니다."),
    look_up("정확도의 함정 불균형 데이터"),
)

nb.add(
    step(4, "새 로트 예측하기"),
    md("새 로트 파일(교육용 가상 데이터)에는 정답(`합격여부`) 열이 없습니다. 모델이 맞혀야 할 대상입니다. "
       "`예측` 열도 `합격여부`와 같은 규칙입니다: 1 = 합격, -1 = 불합격.",
       student="새 로트 파일(교육용 가상 데이터)에는 정답(`합격여부`) 열이 없습니다. 모델이 맞혀야 할 대상입니다. "
               "`예측` 열도 `합격여부`와 같은 규칙입니다: 1 = 합격, -1 = 불합격.\n\n"
               "- 예측하는 함수는 3단계 정확도 줄의 `model.predict(X_test)`에서 이미 보았습니다. 학습 때와 **같은 열 6개**(`features`)를 넣습니다.\n\n"
               "**주의**: `new_lots` 전체를 넣으면 `ValueError: The feature names should match those that were passed during fit.`로 시작하는 오류가 납니다. "
               "`new_lots[\"합격여부\"]`를 찾으면 `KeyError: '합격여부'`가 납니다 — 새 로트에는 정답 열이 없습니다."),
    code(f'new_lots = pd.read_csv("{NEW}", encoding="utf-8")\n'
         "print(new_lots.shape)"),
    code('new_lots["예측"] = model.predict(new_lots[features])\n'
         'print(new_lots[["공정명", "설비번호", "온도_C", "예측"]])',
         '# TODO: 학습한 모델로 새 로트의 합격/불합격을 예측하는 함수 이름을 채우세요.\n'
         'new_lots["예측"] = model.____(new_lots[features])\n'
         'print(new_lots[["공정명", "설비번호", "온도_C", "예측"]])'),
    code("print(f\"새 로트 {len(new_lots)}개 중 불합격 예측 {(new_lots['예측'] == -1).sum()}개\")"),
    look_up("예측 확률의 뜻"),
)

nb.add(
    step(5, "반도체 데이터 실습"),
    md("실습지 문제 1~2와 같은 문제입니다. Orange Tree Viewer의 첫 갈림길은 `온도_C`였습니다. "
       "그렇다면 `온도_C` 한 열만 보는 모델은 6개 열 모델(3단계)이나 기준선(78.9%)과 비교해 어떨까요?"),

    md("### 문제 1 — `온도_C` 한 열로 Feature 만들고, 학습용·시험용으로 나누기",
       student="### 문제 1 — `온도_C` 한 열로 Feature 만들고, 학습용·시험용으로 나누기\n\n"
               "- 2단계 `features`처럼 열 이름을 리스트(대괄호)에 넣습니다. 열이 하나여도 리스트로 씁니다.\n"
               "- 나누는 줄은 2단계와 같고, 이름에만 `1`을 붙였습니다. y는 2단계의 `y`를 그대로 씁니다.\n\n"
               "**주의**: 열 이름은 따옴표로 감쌉니다. `X1 = df[features]`로 쓰면 오류 없이 6개 열이 들어가 3단계와 같은 모델이 됩니다. "
               "`(735,)`가 나오면 대괄호가 빠진 것입니다(`temp_features = \"온도_C\"`). "
               "그대로 학습하면 `ValueError: Expected a 2-dimensional container`로 시작하는 오류가 납니다."),
    code('temp_features = ["온도_C"]\n'
         'X1 = df[temp_features]\n'
         'print(X1.shape)',
         '# TODO: 온도 열 이름 하나를 리스트에 넣고, 그 리스트 변수 이름으로 X1을 만드세요.\n'
         'temp_features = [____]\n'
         'X1 = df[____]\n'
         'print(X1.shape)'),
    code("X1_train, X1_test, y1_train, y1_test = train_test_split(X1, y, test_size=0.2, random_state=42, stratify=y)\n"
         "print(len(X1_train), len(X1_test))",
         "# TODO: 2단계와 같은 모양입니다. 정답 y의 변수 이름을 두 곳에 채우세요. (결과: 588 147)\n"
         "X1_train, X1_test, y1_train, y1_test = train_test_split(X1, ____, test_size=0.2, random_state=42, stratify=____)\n"
         "print(len(X1_train), len(X1_test))"),

    md("### 문제 2 — 결정 트리 학습하고 정확도 구하기 (직접 쓰기)",
       student="### 문제 2 — 결정 트리 학습하고 정확도 구하기 (직접 쓰기)\n\n"
               "- 빈칸이 없습니다. 3단계의 학습·정확도 코드와 같은 모양으로 직접 씁니다.\n"
               "- 모델 이름은 `model1`, 정확도 이름은 `acc1`, 데이터는 문제 1의 `X1_train`·`y1_train`·`X1_test`·`y1_test`로 바꿉니다. "
               "설정(`max_depth=4, random_state=42`)은 그대로 둡니다.\n"
               "- 출력 문장은 `온도_C 한 열 정확도: …%`로 씁니다. 3단계 정확도(6개 열), 기준선 78.9%와 비교하세요.\n\n"
               "**주의**: `X_test`(6개 열)와 `X1_test`(1개 열)를 섞어 쓰면 `ValueError`가 납니다. "
               "`fit`을 실행하기 전에 정확도 줄을 실행하면 `NotFittedError`가 납니다. "
               "82.7%가 나오면 학습용(`X1_train`, `y1_train`)으로 채점한 것입니다. 이미 본 문제라 점수가 부풀려집니다. "
               "채점은 시험용(`X1_test`, `y1_test`)으로 합니다. "
               "80.3%가 나오면 문제 1의 `X1`에 6개 열이 들어갔거나, 정확도 줄에 `model`·`X_test`가 그대로 남은 것입니다."),
    code("model1 = DecisionTreeClassifier(max_depth=4, random_state=42)\n"
         "model1.fit(X1_train, y1_train)\n"
         "acc1 = accuracy_score(y1_test, model1.predict(X1_test))\n"
         'print(f"온도_C 한 열 정확도: {round(acc1 * 100, 1)}%")',
         "# TODO: 여기에 직접 써 보세요 — model1 만들기 → fit(X1_train, y1_train) → acc1 구하기 → print\n"),
)

if __name__ == "__main__":
    nb.cli()
