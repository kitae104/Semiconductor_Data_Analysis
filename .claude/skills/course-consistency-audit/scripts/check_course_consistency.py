"""차시 산출물 교차 정합성 검사.

`scripts/validate_datasets.py`(데이터 자체)와 `scripts/validate_notebooks.py`(노트북 실행)가
잡지 못하는 **산출물 사이의 불일치**를 잡는다. 한 차시를 고칠 때 강의 HTML·실습지·퀴즈·운영안·
노트북 2종·주차 데이터·데이터사전 중 일부만 고치고 나머지를 두면 학생이 바로 막히기 때문이다.

검사 항목
  1. 차시별 필수 산출물 7종 존재 여부
  2. quiz.json 스키마(타입별 필수 키, 보기 인덱스 범위, week 번호 일치)
  3. HTML이 참조하는 상대경로(css/js/img/a href) 대상 파일 존재
  4. HTML class 속성이 common.css/print.css 또는 같은 문서의 <style>에 정의되어 있는지
  5. 주차 내비게이션(week-nav) 링크 10개 + current 표시가 해당 차시인지
  6. HTML·노트북이 참조하는 data/weekly CSV 실제 존재
  7. 노트북 규약: student에 TODO 존재, solutions에 TODO 부재, 세 노트북의 단계 제목 정렬
  8. 주차 CSV utf-8-sig 로드 가능 + 데이터사전에 모든 열 이름 등장
  9. 표현 규칙: 인과 단정, 가짜 실시간 표현, fab.csv 센서 의미 단정
 10. v3(2026-10-23): .ows 내장 데이터 경로 금지·basedir 경로·start/done 짝·강의의 .ows 링크(항상 검사),
     PART 앵커·실습지 5문제·찾아보기 3~6·반도체 이해 포인트·시간 표기·한국어 단위 접미사·노트북 v3 구조
     (강의에 id="part1"이 있는 차시만. 없으면 INFO "v3 미적용")

사용법
    python .claude/skills/course-consistency-audit/scripts/check_course_consistency.py            # 전 차시
    python .claude/skills/course-consistency-audit/scripts/check_course_consistency.py --week 4   # 특정 차시
    python .claude/skills/course-consistency-audit/scripts/check_course_consistency.py --week 4 5 --json

종료 코드: FAIL이 하나라도 있으면 1, 아니면 0. WARN·INFO는 종료 코드에 영향을 주지 않는다.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import re
import sys

BASE = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", ".."))

QUIZ_REQUIRED_KEYS = {
    "multiple_choice": {"question", "options", "answer", "explanation"},
    "chart_choice": {"question", "options", "answer", "explanation"},
    "true_false": {"question", "answer", "explanation"},
    "fill_blank": {"question", "answer"},
    "result_prediction": {"question", "answer"},
    "term_matching": {"question", "pairs"},
    "short_answer": {"question", "sample_answer"},
}

# 상관관계를 인과로 단정하는 표현. CLAUDE.md: 8~10차시는 "원인 후보"로 쓴다.
CAUSAL_PATTERNS = [
    r"원인이다", r"원인입니다", r"원인이 된다", r"때문에 불량이 발생한다",
    r"이것이\s*원인", r"원인임을\s*알\s*수\s*있",
]
# 위 표현이 "단정하면 안 된다"를 가르치려고 인용된 것이면 위반이 아니다.
# 교재 본문은 거의 항상 이 형태이므로, 주변 문맥에 반증 표현이 있으면 통과시킨다.
CAUSAL_SAFEGUARDS = [
    "단정", "아니", "없다", "없습니다", "말고", "말자", "말아", "뜻은", "≠",
    "원인 후보", "성급", "결론 내리지", "착각", "주의",
]
CAUSAL_CONTEXT = 80  # 매치 앞뒤로 살펴볼 글자 수
# 존재하지 않는 실시간 기능처럼 보이게 하는 표현(docs/design-system.md).
FAKE_LIVE_PATTERNS = [r"\bLIVE\b", r"실시간\s*모니터링", r"실시간\s*수집", r"Online\s*<", r">\s*Online\s*<"]
# fab.csv 센서의 물리적 의미 단정(CLAUDE.md 금지).
SENSOR_CLAIM_PATTERNS = [r"Sensor\d+\s*(은|는|이|가)\s*[^<\n]{0,12}(온도|압력|유량|전압|두께)"]

RESULTS: list[tuple[str, str, str, str]] = []  # (scope, name, status, detail)


def record(scope: str, name: str, status: str, detail: str = "") -> bool:
    RESULTS.append((scope, name, status, detail))
    return status == "PASS"


def check(scope: str, name: str, ok: bool, detail: str = "") -> bool:
    return record(scope, name, "PASS" if ok else "FAIL", detail)


def warn_if(scope: str, name: str, ok: bool, detail: str = "") -> bool:
    return record(scope, name, "PASS" if ok else "WARN", detail)


def read(path: str) -> str:
    with io.open(path, encoding="utf-8") as f:
        return f.read()


# --------------------------------------------------------------------------- CSS


def defined_css_classes() -> set[str]:
    names: set[str] = set()
    for rel in ("assets/css/common.css", "assets/css/print.css"):
        path = os.path.join(BASE, rel)
        if not os.path.exists(path):
            continue
        text = re.sub(r"/\*.*?\*/", " ", read(path), flags=re.S)
        names.update(re.findall(r"\.(-?[A-Za-z_][A-Za-z0-9_-]*)", text))
    return names


def inline_style_classes(html: str) -> set[str]:
    names: set[str] = set()
    for block in re.findall(r"<style[^>]*>(.*?)</style>", html, flags=re.S | re.I):
        names.update(re.findall(r"\.(-?[A-Za-z_][A-Za-z0-9_-]*)", block))
    return names


def used_classes(html: str) -> set[str]:
    names: set[str] = set()
    for attr in re.findall(r'\sclass="([^"]*)"', html):
        names.update(tok for tok in attr.split() if tok)
    return names


# --------------------------------------------------------------------------- HTML


def check_html(scope: str, path: str, css_classes: set[str], week: int | None) -> None:
    rel = os.path.relpath(path, BASE).replace("\\", "/")
    if not os.path.exists(path):
        check(scope, f"{rel} 존재", False)
        return
    html = read(path)
    here = os.path.dirname(path)

    # 3. 상대경로 참조 대상 존재
    refs = re.findall(r'(?:href|src)="([^"#?][^"]*)"', html)
    # data-shot이 달린 <img>는 캡처를 기다리는 의도된 빈자리다(common.js가 점선 상자로 표시).
    # 파일이 없어도 깨진 경로가 아니라 "캡처 대기"로 따로 알린다.
    shot_srcs = set(re.findall(r'<img\b[^>]*\bsrc="([^"]+)"[^>]*\bdata-shot="', html, flags=re.S))
    pending = sorted(s for s in shot_srcs
                     if not os.path.exists(os.path.normpath(os.path.join(here, s.split("?")[0]))))
    warn_if(scope, f"{rel} 캡처 대기 이미지 없음", not pending,
            f"새 캡처 필요(점선 상자로 표시됨): {pending}" if pending else "")
    missing = []
    for ref in refs:
        if ref in shot_srcs:
            continue
        if ref.startswith(("http://", "https://", "mailto:", "data:", "//", "#")):
            continue
        target = os.path.normpath(os.path.join(here, ref.split("#")[0].split("?")[0]))
        if not os.path.exists(target):
            missing.append(ref)
    check(scope, f"{rel} 상대경로 참조 유효", not missing, f"없는 대상: {sorted(set(missing))[:8]}")

    # 4. class 정의 여부
    known = css_classes | inline_style_classes(html)
    unknown = sorted(c for c in used_classes(html) if c not in known)
    check(scope, f"{rel} class가 공통 CSS에 정의됨", not unknown,
          f"미정의 class: {unknown[:10]} — common.css의 기존 클래스만 쓴다(CLAUDE.md)")

    # 5. 주차 내비게이션
    if week is not None and rel.endswith("/index.html") and "week-nav" in html:
        nav = re.search(r'<nav class="week-nav">(.*?)</nav>', html, flags=re.S)
        if nav:
            links = re.findall(r'<a\s[^>]*href="\.\./week(\d{2})/index\.html"([^>]*)>', nav.group(1))
            weeks = [int(w) for w, _ in links]
            check(scope, f"{rel} week-nav 10차시 링크", weeks == list(range(1, 11)), f"실제: {weeks}")
            current = [int(w) for w, attrs in links if 'class="current"' in attrs]
            check(scope, f"{rel} week-nav current 표시", current == [week], f"실제 current: {current}")
        data_week = re.search(r'id="progressFill"\s+data-week="(\d+)"', html)
        check(scope, f"{rel} progressFill data-week 일치",
              bool(data_week) and int(data_week.group(1)) == week,
              f"실제: {data_week.group(1) if data_week else '없음'}")

    # 6. 참조 CSV 존재
    check_csv_refs(scope, rel, html)

    # 9. 표현 규칙
    check_wording(scope, rel, html, week)


def check_csv_refs(scope: str, rel: str, text: str) -> None:
    refs = set(re.findall(r'data/weekly/week\d{2}/[\w가-힣.\-]+\.csv', text.replace("\\", "/")))
    missing = [r for r in refs if not os.path.exists(os.path.join(BASE, r))]
    if refs:
        check(scope, f"{rel} 참조 주차 CSV 존재", not missing, f"없는 CSV: {sorted(missing)}")


def unguarded_causal_hits(body: str) -> list[str]:
    """인과 단정 표현 중 '단정하면 안 된다'는 반증 문맥이 없는 것만 돌려준다."""
    hits = []
    for pattern in CAUSAL_PATTERNS:
        for m in re.finditer(pattern, body):
            window = body[max(0, m.start() - CAUSAL_CONTEXT):m.end() + CAUSAL_CONTEXT]
            if not any(word in window for word in CAUSAL_SAFEGUARDS):
                hits.append(re.sub(r"\s+", " ", window).strip())
    return hits


def check_wording(scope: str, rel: str, text: str, week: int | None) -> None:
    body = re.sub(r"<script[^>]*>.*?</script>", " ", text, flags=re.S | re.I)
    if week is not None and week >= 8:
        hits = unguarded_causal_hits(body)
        warn_if(scope, f"{rel} 인과 단정 표현 없음", not hits,
                f"발견 {len(hits)}건 — 8~10차시는 '원인'이 아니라 '원인 후보'로 쓴다(CLAUDE.md). "
                f"첫 문맥: …{hits[0][:110]}…" if hits else "")
    live = [p for p in FAKE_LIVE_PATTERNS if re.search(p, body)]
    warn_if(scope, f"{rel} 가짜 실시간 표현 없음", not live,
            f"발견: {live} — 예시 일러스트는 '예시' 라벨 + .illustration-note 필요(docs/design-system.md)")
    sensor = [p for p in SENSOR_CLAIM_PATTERNS if re.search(p, body)]
    check(scope, f"{rel} fab.csv 센서 의미 단정 없음", not sensor,
          "Sensor0~589의 물리적 의미는 확인되지 않았으므로 단정 금지(CLAUDE.md)")


# --------------------------------------------------------------------------- quiz


def check_quiz(scope: str, path: str, week: int) -> None:
    rel = os.path.relpath(path, BASE).replace("\\", "/")
    if not check(scope, f"{rel} 존재", os.path.exists(path)):
        return
    try:
        quiz = json.loads(read(path))
    except Exception as exc:  # noqa: BLE001
        check(scope, f"{rel} JSON 파싱", False, str(exc))
        return
    check(scope, f"{rel} JSON 파싱", True)
    check(scope, f"{rel} week 번호 일치", quiz.get("week") == week, f"실제: {quiz.get('week')}")
    check(scope, f"{rel} title 존재", bool(quiz.get("title")))
    questions = quiz.get("questions") or []
    check(scope, f"{rel} 문항 8개 이상", len(questions) >= 8, f"실제: {len(questions)}")

    for i, q in enumerate(questions):
        tag = f"{rel} Q{i + 1}"
        qtype = q.get("type")
        if not check(scope, f"{tag} 알려진 type", qtype in QUIZ_REQUIRED_KEYS, f"실제: {qtype}"):
            continue
        missing = QUIZ_REQUIRED_KEYS[qtype] - set(q)
        check(scope, f"{tag} 필수 키", not missing, f"누락: {sorted(missing)}")
        if qtype in ("multiple_choice", "chart_choice") and isinstance(q.get("options"), list):
            answer = q.get("answer")
            check(scope, f"{tag} answer 인덱스 범위",
                  isinstance(answer, int) and 0 <= answer < len(q["options"]),
                  f"answer={answer}, 보기 {len(q['options'])}개")
        if qtype == "true_false":
            check(scope, f"{tag} answer 불리언", isinstance(q.get("answer"), bool), f"실제: {q.get('answer')!r}")
        if qtype == "term_matching":
            pairs = q.get("pairs") or []
            check(scope, f"{tag} pairs 구조",
                  bool(pairs) and all(isinstance(p, dict) and {"term", "definition"} <= set(p) for p in pairs))


# --------------------------------------------------------------------------- notebooks


def notebook_sources(path: str) -> tuple[list[str], list[str]]:
    nb = json.loads(read(path))
    code, md = [], []
    for cell in nb.get("cells", []):
        src = "".join(cell.get("source", []))
        (code if cell.get("cell_type") == "code" else md).append(src)
    return code, md


def step_titles(md_cells: list[str]) -> list[str]:
    titles = []
    for src in md_cells:
        for line in src.splitlines():
            m = re.match(r"^##\s+(\d+단계[.．]?\s*.*)$", line.strip())
            if m:
                titles.append(re.sub(r"\s+", " ", m.group(1)).strip())
    return titles


NO_NOTEBOOK_WEEKS = {10}   # 10차시 = 종합 실습(Orange3 + ChatGPT, 파이썬 필수 아님) — 노트북 없음(2026-11-24)
NO_WORKSHEET_WEEKS = {10}  # 10차시 = 시연형 종합 실습 — 실습지 없음(v3.2)


def check_notebooks(scope: str, week: int) -> None:
    if week in NO_NOTEBOOK_WEEKS:
        record(scope, f"week{week:02d} 노트북 없음(종합 실습)", "INFO", "10차시는 노트북을 두지 않는다 — 검사 건너뜀")
        for kind, suffix in (("student", "student"), ("solutions", "solution")):
            stale = os.path.join(BASE, "notebooks", kind, f"week{week:02d}_{suffix}.ipynb")
            check(scope, f"notebooks/{kind}/week{week:02d}_{suffix}.ipynb 없음(폐지)", not os.path.exists(stale))
        return
    paths = {
        "student": os.path.join(BASE, "notebooks", "student", f"week{week:02d}_student.ipynb"),
        "solutions": os.path.join(BASE, "notebooks", "solutions", f"week{week:02d}_solution.ipynb"),
    }
    present = {}
    for kind, path in paths.items():
        rel = os.path.relpath(path, BASE).replace("\\", "/")
        if check(scope, f"{rel} 존재", os.path.exists(path)):
            present[kind] = path

    for kind, path in present.items():
        rel = os.path.relpath(path, BASE).replace("\\", "/")
        try:
            code, md = notebook_sources(path)
        except Exception as exc:  # noqa: BLE001
            check(scope, f"{rel} JSON 파싱", False, str(exc))
            continue
        joined = "\n".join(code)
        has_todo = "TODO" in joined or "____" in joined
        if kind == "student":
            check(scope, f"{rel} 학생용 빈칸(TODO/____) 존재", has_todo,
                  "학생용은 핵심 코드가 비어 있어야 한다(README 9장)")
        else:
            # 정답 노트북의 '반도체 데이터 실습' 단계는 학생용과 같은 빈칸 형태(2026-11-07)
            nb_json = json.load(open(path, encoding="utf-8"))
            outside, inside, state = [], [], False
            for c in nb_json["cells"]:
                text = "".join(c["source"]) if isinstance(c["source"], list) else c["source"]
                if c["cell_type"] == "markdown" and re.search(r"^## \d+단계\. ", text, re.M):
                    state = bool(re.search(r"^## \d+단계\. 반도체 데이터 실습$", text, re.M))
                if c["cell_type"] == "code":
                    (inside if state else outside).append(text)
            out_joined = "\n".join(outside)
            check(scope, f"{rel} 실습 단계 밖 빈칸 잔존 없음", "TODO" not in out_joined and "____" not in out_joined,
                  "실습 단계 밖에 TODO/____가 남아 있다")
            check(scope, f"{rel} 실습 단계는 빈칸 형태", "TODO" in "\n".join(inside),
                  "정답 노트북의 반도체 데이터 실습 단계도 빈칸이어야 한다")
        check_csv_refs(scope, rel, joined)
        paths_in_code = set(re.findall(r'"(\.\./\.\./[^"]+)"', joined))
        missing = [p for p in paths_in_code if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(path), p)))]
        check(scope, f"{rel} 상대경로 대상 존재", not missing, f"없는 대상: {sorted(missing)[:6]}")

    # 세 노트북의 단계 제목이 모두 같아야 한다. 학생용/정답만 비교하면 강사용에서 단계가
    # 통째로 빠진 경우(그 번호를 강사 전용 내용이 차지한 경우)를 놓친다.
    if len(present) >= 2:
        titles = {kind: step_titles(notebook_sources(path)[1]) for kind, path in present.items()}
        base_kind = "student" if "student" in titles else sorted(titles)[0]
        base = titles[base_kind]
        for kind, other in sorted(titles.items()):
            if kind == base_kind:
                continue
            if len(base) != len(other):
                warn_if(scope, f"week{week:02d} 단계 수 일치 ({base_kind} vs {kind})", False,
                        f"{base_kind} {len(base)}개 vs {kind} {len(other)}개")
                continue
            diffs = [f"{i + 1}단계: {a!r} != {b!r}"
                     for i, (a, b) in enumerate(zip(base, other)) if a != b]
            warn_if(scope, f"week{week:02d} 단계 제목 일치 ({base_kind} vs {kind})", not diffs,
                    f"{len(diffs)}건 — " + " / ".join(diffs[:3]))


# --------------------------------------------------------------------------- data


def check_data(scope: str, week: int) -> None:
    folder = os.path.join(BASE, "data", "weekly", f"week{week:02d}")
    if not check(scope, f"data/weekly/week{week:02d}/ 존재", os.path.isdir(folder)):
        return
    csvs = sorted(f for f in os.listdir(folder) if f.endswith(".csv"))
    check(scope, f"week{week:02d} 주차 CSV 존재", bool(csvs))

    dict_path = os.path.join(BASE, "data", "data_dictionary", f"week{week:02d}_dictionary.md")
    rel_dict = os.path.relpath(dict_path, BASE).replace("\\", "/")
    has_dict = check(scope, f"{rel_dict} 존재", os.path.exists(dict_path))
    dict_text = read(dict_path) if has_dict else ""

    for name in csvs:
        path = os.path.join(folder, name)
        try:
            with io.open(path, encoding="utf-8-sig") as f:
                header = f.readline().strip()
        except Exception as exc:  # noqa: BLE001
            check(scope, f"{name} utf-8-sig 로드", False, str(exc))
            continue
        check(scope, f"{name} utf-8-sig 로드", True)
        columns = [c.strip().strip('"') for c in header.split(",") if c.strip()]
        check(scope, f"{name} 열 이름 존재", bool(columns))
        if has_dict:
            absent = [c for c in columns if c not in dict_text]
            warn_if(scope, f"{name} 모든 열이 데이터사전에 설명됨", not absent, f"누락: {absent}")


# --------------------------------------------------------------------------- week


EXC_RE = re.compile(r"\b([A-Z][A-Za-z]*(?:Error|Exception|Warning))\b")
FIGURE_RE = re.compile(r"(\d+(?:\.\d+)?%|\d+건)")
EXC_MSG_RE = re.compile(r"`([A-Z][A-Za-z]*(?:Error|Exception)): ([^`]{3,80})`")


def week_corpus(week: int) -> str:
    """해당 차시의 강의·실습지·노트북 2종을 한 덩어리 문자열로 모은다."""
    parts = []
    folder = os.path.join(BASE, "lectures", f"week{week:02d}")
    for name in ("index.html", "worksheet.html", "quiz.json"):
        p = os.path.join(folder, name)
        if os.path.exists(p):
            parts.append(read(p))
    for kind, suffix in (("student", "student"), ("solutions", "solution")):
        p = os.path.join(BASE, "notebooks", kind, f"week{week:02d}_{suffix}.ipynb")
        if os.path.exists(p):
            code, md = notebook_sources(p)
            parts.extend(code)
            parts.extend(md)
    p = os.path.join(BASE, "data", "data_dictionary", f"week{week:02d}_dictionary.md")
    if os.path.exists(p):
        parts.append(read(p))
    return "\n".join(parts)


def check_guide_claims(scope: str, rel_guide: str, text: str, week: int) -> None:
    """운영안이 단독으로 주장하는 오류 이름·수치를 잡는다.

    전 차시 감사(2026-09-23)에서 차단 18건 중 12건이 운영안 단독 오류였는데 기존 검사가
    한 건도 잡지 못했다. 강사는 이 파일을 보고 시연하므로, 여기 적힌 오류 이름과 수치가
    다른 산출물 어디에도 없다면 강의 중에 실제와 다른 것을 예고하게 된다.
    
    둘 다 WARN이다. 운영안이 강의 본문에 없는 오류까지 대비해 적어두는 것은 정상적인
    역할이라, 스크립트만으로는 "운영안에만 있지만 맞는 것"과 "운영안에만 있고 틀린 것"을
    구분할 수 없다(실제로 3·9·10차시의 TypeError·KeyError·NameError는 직접 실행해보니
    전부 맞는 서술이었다). 이 검사의 목적은 판정이 아니라 **사람이 직접 실행·재계산해봐야
    할 지점을 좁혀주는 것**이다. 확인해서 맞으면 그대로 두면 된다.
    """
    corpus = week_corpus(week)

    orphan_exc = sorted({m for m in EXC_RE.findall(text) if m not in corpus})
    warn_if(scope, f"{rel_guide} 인용 오류 이름이 다른 산출물에 존재", not orphan_exc,
            f"운영안에만 있는 예외: {orphan_exc} — 실제로 그 예외가 나는지 실행해 확인할 것"
            if orphan_exc else "")

    orphan_msg = sorted({f"{a}: {b}" for a, b in EXC_MSG_RE.findall(text)
                         if f"{a}: {b}" not in corpus})
    warn_if(scope, f"{rel_guide} 인용 오류 메시지가 다른 산출물에 존재", not orphan_msg,
            f"운영안에만 있는 오류 메시지: {orphan_msg} — 그 메시지가 실제로 그대로 나오는지"
            " 실행해 확인할 것(라이브러리 버전이 올라가 더 이상 나지 않는 경우가 있다)"
            if orphan_msg else "")

    orphan_fig = sorted({m for m in FIGURE_RE.findall(text) if m not in corpus})
    warn_if(scope, f"{rel_guide} 인용 수치가 다른 산출물에 존재", not orphan_fig,
            f"운영안에만 있는 수치: {orphan_fig} — 데이터로 재계산해 확인할 것"
            if orphan_fig else "")


# --------------------------------------------------------------------------- v3 (2026-10-23)
# v3 재설계(PART 1·2·3, Orange 본 활동, 찾아보기, 실습지 5문제) 규칙. 아직 다시 만들지 않은 차시까지 FAIL로
# 덮지 않도록, 강의에 id="part1"이 있으면 v3 차시로 보고 아래 검사를 적용하고 없으면 INFO("v3 미적용")만 남긴다.
# 단, .ows 이식성(sample-datasets 금지)·강의의 .ows 링크·start/done 짝은 차시와 관계없이 항상 검사한다.

OWS_FILE_QNAME = "Orange.widgets.data.owfile.OWFile"
TIME_RE = re.compile(r"\d+\s*분(?![석류야포위산리할의배모자])(?:\s*동안)?|\d+\s*시간(?!대|마다|\s*간격|\s*단위)|분\s*동안")
KOREAN_UNIT_RE = re.compile(r"[가-힣A-Za-z0-9]_(섭씨|원|개|초|잔|점수)(?![가-힣A-Za-z0-9_])")
WORKSHEET_PROBLEM_RE = re.compile(r"<h2[^>]*>\s*(?:문제\s*)?\d+[.\s]")
LOOKUP_BOX = '<b class="tag">찾아보기</b>'


def ows_file_props(path: str) -> list[bytes]:
    """.ows의 File 위젯 설정(pickle을 base64로 푼 바이트). Orange 없이 읽는다."""
    import base64
    import xml.etree.ElementTree as ET
    root = ET.parse(path).getroot()
    ids = {n.get("id") for n in root.iter("node") if n.get("qualified_name") == OWS_FILE_QNAME}
    out = []
    for prop in root.iter("properties"):
        if prop.get("node_id") in ids:
            text = prop.text or ""
            out.append(base64.decodebytes(text.encode("ascii")) if prop.get("format") == "pickle" else text.encode())
    return out


def check_ows(scope: str, week: int, v3: bool) -> None:
    folder = os.path.join(BASE, "orange3", scope)
    files = sorted(f for f in os.listdir(folder) if f.endswith(".ows")) if os.path.isdir(folder) else []
    for f in files:
        rel = f"orange3/{scope}/{f}"
        props = ows_file_props(os.path.join(folder, f))
        check(scope, f"{rel} 내장 데이터(sample-datasets) 경로 없음", not any(b"sample-datasets" in p for p in props))
        check(scope, f"{rel} File 경로가 basedir + orange/*.tab",
              bool(props) and all(b"basedir" in p and re.search(rb"/orange/[\w.-]+\.tab", p) for p in props))
    stems = {f[:-len("_start.ows")] for f in files if f.endswith("_start.ows")}
    stems |= {f[:-len("_done.ows")] for f in files if f.endswith("_done.ows")}
    for stem in sorted(stems):
        check(scope, f"orange3/{scope}/{stem} start/done 짝",
              f"{stem}_start.ows" in files and f"{stem}_done.ows" in files)
    if v3:
        warn_if(scope, f"orange3/{scope}/ .ows 4개(①·② × start/done)", len(files) == 4, f"{len(files)}개: {files}")
    else:
        record(scope, f"orange3/{scope}/ .ows {len(files)}개", "INFO", "v3 미적용 차시")


def text_of_notebook_markdown(path: str) -> str:
    _, md_cells = notebook_sources(path)
    return "\n".join(md_cells)


def check_v3(scope: str, week: int) -> None:
    folder = os.path.join(BASE, "lectures", scope)
    index_path = os.path.join(folder, "index.html")
    index = read(index_path) if os.path.exists(index_path) else ""
    v3 = 'id="part1"' in index

    # 강의의 .ows 링크(항상)
    for href in sorted(set(re.findall(r'href="([^"#?]+\.ows)"', index))):
        target = os.path.normpath(os.path.join(folder, href))
        check(scope, f"lectures/{scope}/index.html → {href} 존재", os.path.exists(target))
    check_ows(scope, week, v3)

    if not v3:
        record(scope, "v3 규칙(PART 앵커·실습지 5문제·찾아보기·시간 표기·반도체 이해 포인트)", "INFO",
               'v3 미적용 — 강의에 id="part1"이 없어 v3 검사를 건너뜀')
        return

    rel_index = f"lectures/{scope}/index.html"
    for part in ("part1", "part2", "part3"):
        n = len(re.findall(rf'id="{part}"', index))
        check(scope, f'{rel_index} id="{part}" 정확히 1개', n == 1, f"{n}개")

    worksheet = os.path.join(folder, "worksheet.html")
    if week not in NO_WORKSHEET_WEEKS and os.path.exists(worksheet):
        n = len(WORKSHEET_PROBLEM_RE.findall(read(worksheet)))
        expected = 4 if week == 9 else 5  # 9차시는 해석 문제(옛 문제 5) 제거, 2026-12-04
        warn_if(scope, f"lectures/{scope}/worksheet.html 문제 {expected}개", n == expected, f"{n}개")

    boxes = index.count(LOOKUP_BOX)
    warn_if(scope, f"{rel_index} 찾아보기 상자 3~6개", 3 <= boxes <= 6, f"{boxes}개")
    warn_if(scope, f"{rel_index} '오늘의 반도체 이해 포인트' 문장", "반도체 이해 포인트" in index)
    guide = os.path.join(folder, "instructor-guide.md")
    if os.path.exists(guide):
        gtext = read(guide)
        warn_if(scope, f"lectures/{scope}/instructor-guide.md '여기서 쉬기' 표시", "여기서 쉬기" in gtext)
        warn_if(scope, f"lectures/{scope}/instructor-guide.md 반도체 이해 포인트(수업 마무리 질문)",
                "반도체 이해 포인트" in gtext or "수업 마무리 질문" in gtext)

    # 시간 표기(시간 정보 제거 정책): 강의·실습지·퀴즈·운영안·노트북 마크다운
    targets = [(f"lectures/{scope}/{n}", os.path.join(folder, n))
               for n in ("index.html", "worksheet.html", "quiz.json", "instructor-guide.md")]
    for kind in ("student", "solutions"):
        nb = os.path.join(BASE, "notebooks", kind, f"{scope}_{'student' if kind == 'student' else 'solution'}.ipynb")
        targets.append((os.path.relpath(nb, BASE).replace("\\", "/"), nb))
    for rel, path in targets:
        if not os.path.exists(path):
            continue
        text = text_of_notebook_markdown(path) if path.endswith(".ipynb") else re.sub(r"<[^>]+>", " ", read(path))
        hits = sorted(set(m.group(0).strip() for m in TIME_RE.finditer(text)))
        warn_if(scope, f"{rel} 시간 표기 없음", not hits, f"검출: {hits[:8]}")
        units = sorted(set(m.group(0)[1:] for m in KOREAN_UNIT_RE.finditer(text)))
        warn_if(scope, f"{rel} 한국어 단위 접미사(_섭씨·_원·_개·_초·_잔·_점수) 없음", not units, f"검출: {units[:8]}")

    # 노트북 v3 구조(스펙 검증 6)
    student = os.path.join(BASE, "notebooks", "student", f"{scope}_student.ipynb")
    if os.path.exists(student) and week not in NO_NOTEBOOK_WEEKS:
        _, md_cells = notebook_sources(student)
        problems = len(re.findall(r"^### 문제 \d", "\n".join(md_cells), re.M))
        want = 2 if week == 9 else 3
        warn_if(scope, f"notebooks/student/{scope}_student.ipynb 반도체 실습 문제 {want}개", problems == want, f"{problems}개")
        warn_if(scope, f"notebooks/student/{scope}_student.ipynb 'AI에게 질문하며' 단계 없음",
                not any("AI에게 질문하며" in c for c in md_cells))


def check_week(week: int, css_classes: set[str]) -> None:
    scope = f"week{week:02d}"
    folder = os.path.join(BASE, "lectures", scope)
    guide = os.path.join(folder, "instructor-guide.md")
    rel_guide = os.path.relpath(guide, BASE).replace("\\", "/")

    check_html(scope, os.path.join(folder, "index.html"), css_classes, week)
    ws = os.path.join(folder, "worksheet.html")
    if week in NO_WORKSHEET_WEEKS:
        record(scope, f"lectures/{scope}/worksheet.html", "INFO", "실습지 없음(시연형 종합 실습)")
        check(scope, f"lectures/{scope}/worksheet.html 없음(폐지)", not os.path.exists(ws))
        index_path = os.path.join(folder, "index.html")
        index_text = read(index_path) if os.path.exists(index_path) else ""
        check(scope, f"lectures/{scope}/index.html에 worksheet.html 링크 없음",
              "worksheet.html" not in index_text)
    else:
        check_html(scope, ws, css_classes, week)
    check_quiz(scope, os.path.join(folder, "quiz.json"), week)
    if check(scope, f"{rel_guide} 존재", os.path.exists(guide)):
        text = read(guide)
        check_csv_refs(scope, rel_guide, text)
        check_wording(scope, rel_guide, text, week)
        check_guide_claims(scope, rel_guide, text, week)
        for heading in ("수업 흐름", "예상 오개념"):
            warn_if(scope, f"{rel_guide} '{heading}' 섹션", f"## {heading}" in text or heading in text)
    check_notebooks(scope, week)
    check_data(scope, week)
    check_v3(scope, week)


def check_landing(css_classes: set[str]) -> None:
    check_html("site", os.path.join(BASE, "index.html"), css_classes, None)
    for week in range(1, 11):
        link = f"lectures/week{week:02d}/index.html"
        warn_if("site", f"index.html에 {week}차시 링크", link in read(os.path.join(BASE, "index.html")))


# --------------------------------------------------------------------------- main


def main() -> int:
    parser = argparse.ArgumentParser(description="차시 산출물 교차 정합성 검사")
    parser.add_argument("--week", "-w", nargs="*", type=int, help="검사할 차시 번호(생략 시 1~10 전체)")
    parser.add_argument("--json", action="store_true", help="결과를 JSON으로 출력")
    parser.add_argument("--quiet", "-q", action="store_true", help="FAIL/WARN만 출력")
    args = parser.parse_args()

    weeks = args.week if args.week else list(range(1, 11))
    css_classes = defined_css_classes()
    if not css_classes:
        record("site", "assets/css/common.css 로드", "FAIL", "공통 CSS를 찾지 못해 class 검사를 건너뛴다")

    check_landing(css_classes)
    for week in weeks:
        check_week(week, css_classes)

    fails = [r for r in RESULTS if r[2] == "FAIL"]
    warns = [r for r in RESULTS if r[2] == "WARN"]
    infos = [r for r in RESULTS if r[2] == "INFO"]

    if args.json:
        print(json.dumps(
            {"total": len(RESULTS), "fail": len(fails), "warn": len(warns),
             "results": [{"scope": s, "check": n, "status": st, "detail": d} for s, n, st, d in RESULTS]},
            ensure_ascii=False, indent=2))
    else:
        for scope, name, status, detail in RESULTS:
            if args.quiet and status in ("PASS", "INFO"):
                continue
            suffix = f" — {detail}" if detail and status != "PASS" else ""
            print(f"[{status}] ({scope}) {name}{suffix}")
        print(f"\n검사 {len(RESULTS)}건 · PASS {len(RESULTS) - len(fails) - len(warns) - len(infos)} · "
              f"WARN {len(warns)} · FAIL {len(fails)} · INFO {len(infos)}")

    return 1 if fails else 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())
