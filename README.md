# Quant-to-Report AI Agent System

영상의학 장비에서 자동 측정된 정량값을 입력받아 표준화된 **한국어 영상의학 보고서 초안**을 생성하는 AI 에이전트 시스템입니다.

---

## 개요

병원/검진센터에서 CT, 초음파 등의 장비가 자동으로 측정한 수치(CAC Score, IMT, 전립선 부피, 체지방 등)를 받아 다음 과정을 자동화합니다:

```
정량값 입력 → 추출 → 전문 분류 → 검증 → 한국어 보고서 초안 생성
```

신뢰도가 낮은 경우 자동으로 인간 검토 단계로 라우팅되어, **전문의가 직접 검토해야 하는 케이스를 놓치지 않습니다.**

---

## 시스템 구조

```
quant_to_report/
├── main.py                  # FastAPI 서버 + CLI 진입점
├── graph.py                 # LangGraph 워크플로 정의
├── state.py                 # 전체 상태(WorkflowState) 타입 정의
├── agents/
│   ├── router.py            # 입력 유형 / 검사 유형 분류
│   ├── extraction/
│   │   ├── dicom_sr_parser.py   # DICOM SR 파일 파싱
│   │   ├── ocr_extractor.py     # 이미지 OCR 추출
│   │   └── text_parser.py       # 텍스트/딕셔너리 파싱
│   ├── specialists/
│   │   ├── cac_agent.py         # 관상동맥 칼슘 점수
│   │   ├── imt_agent.py         # 경동맥 내중막 두께
│   │   ├── prostate_agent.py    # 전립선 부피
│   │   └── body_fat_agent.py    # 체지방 (VAT/SAT)
│   ├── validation_agent.py  # 최종 검증 및 신뢰도 판정
│   └── report_composer.py   # Claude API로 한국어 보고서 생성
├── guidelines/              # 의학 기준값 JSON (코드 수정 없이 업데이트 가능)
├── templates/               # 보고서 스타일 템플릿
└── tests/                   # 단위 테스트 + 통합 테스트
```

---

## 워크플로 다이어그램

```
[입력]
  │
  ▼
router ─────────────────────────────────────────────
  │ dicom_sr          │ image          │ text/dict
  ▼                   ▼                ▼
dicom_sr_parser   ocr_extractor   text_parser
  │                   │                │
  └───────────────────┴────────────────┘
                       │
              (exam_type에 따라 분기)
                       │
        ┌──────────────┼──────────────┐──────────────┐
        ▼              ▼              ▼               ▼
    cac_agent     imt_agent    prostate_agent  body_fat_agent
        │              │              │               │
        └──────────────┴──────────────┴───────────────┘
                                │
                         validation_agent
                                │
                   ┌────────────┴────────────┐
             HIGH/MEDIUM                    LOW
                   │                         │
           report_composer          human_review_gate
                   │                         │
                 [END]                     [END]
```

---

## 핵심 설계 원칙

### 1. 수치 계산은 100% 결정론적 Python
LLM은 **언어 생성에만** 사용합니다. 의학적 수치 계산(전립선 부피 공식, CAC 합산, IMT 평균 등)은 모두 순수 Python으로 처리합니다. LLM이 수치를 만들어내거나 바꾸는 일은 없습니다.

### 2. 신뢰도 기반 라우팅 (Confidence Gate)
각 전문 에이전트는 입력 데이터 품질을 평가해 `HIGH / MEDIUM / LOW` 신뢰도를 반환합니다.

| 신뢰도 | 의미 | 처리 |
|--------|------|------|
| HIGH | 모든 데이터 정상 | 자동으로 보고서 생성 |
| MEDIUM | 일부 데이터 누락/불확실 | 보고서 생성 + `[검토 필요]` 태그 추가 |
| LOW | 심각한 불일치 또는 필수 데이터 누락 | 인간 검토 게이트로 라우팅, 보고서 생성 안 함 |

### 3. Append-only 감사 로그
`audit_log`와 `validation_log`는 `operator.add` 리듀서를 사용해 각 노드가 자신의 항목을 추가만 할 수 있습니다. 이전 노드의 기록을 덮어쓰거나 삭제할 수 없어 완전한 추적이 가능합니다.

### 4. 의학 기준값은 JSON으로 분리
`guidelines/*.json` 파일에 모든 임상 기준값(정상 범위, 위험도 분류 기준 등)이 저장됩니다. 의학 지침이 바뀌어도 **코드 배포 없이** JSON만 수정하면 됩니다.

---

## 지원 검사 유형

### CAC (관상동맥 칼슘 점수)
- **입력값**: `total_score`, `LAD`, `LCX`, `RCA`
- **처리**: 혈관별 합산 검증, Agatston 위험도 분류
- **위험도 분류**:
  - 0점 → None (매우 낮은 위험)
  - 1–99점 → Minimal (경미한 관상동맥 질환)
  - 100–399점 → Moderate (중등도)
  - 400점 이상 → Extensive (고위험)
- **LOW 트리거**: 합산 불일치(±1.0 초과), 생리학적 범위 초과

### IMT (경동맥 내중막 두께)
- **입력값**: `right_imt`, `left_imt` (mm 단위)
- **처리**: 양측 평균 계산, 단위 자동 보정(mm×10으로 입력 시 자동 변환)
- **위험도 분류**:
  - 평균 ≤ 0.9mm → Normal
  - 평균 ≤ 1.5mm → Borderline
  - 평균 > 1.5mm → Abnormal
- **LOW 트리거**: 한쪽만 측정, 제공된 평균값과 계산값 불일치(±0.05mm 초과)

### PROSTATE (전립선 부피)
- **입력값**: `length`, `height`, `width` (cm 단위), `psa` (선택)
- **처리**: 타원체 공식으로 부피 계산 → `π/6 × L × H × W`
  - 예: L=4.5, H=4.0, W=3.5 → **32.99 mL**
- **보험 기준**: 30 mL 초과 시 `insurance_threshold_met = True`
- **LOW 트리거**: 제공 부피와 계산 부피 차이 5% 초과
- **MEDIUM 트리거**: 치수 중 하나라도 누락

### BODY FAT (체지방)
- **입력값**: `vat_area` (cm², 필수), `sat_area` (cm², 선택), `hu_value` (HU, 선택)
- **처리**: VAT 기준 비만 판정, 지방 조직 HU 범위 검증
- **비만 기준**: VAT > 100 cm²
- **정상 HU 범위**: -190 ~ -30 HU (지방 조직)
- **LOW 트리거**: `vat_area` 누락, HU 범위 이탈

---

## 입력 형식

시스템은 세 가지 입력 형식을 자동으로 감지합니다:

### text (딕셔너리/JSON) — 가장 간단
```json
{
  "input_type": "text",
  "exam_type": "CAC",
  "raw_input": {
    "total_score": 300,
    "LAD": 150,
    "LCX": 100,
    "RCA": 50
  },
  "reporting_style": "hospital"
}
```

### dicom_sr
DICOM SR 파일의 바이트 데이터를 전달합니다. `ContentSequence`를 재귀 탐색해 수치 항목(ValueType=NUM)을 추출합니다. Secondary Capture SOP 클래스인 경우 자동으로 OCR 경로로 전환됩니다.

### image
PIL Image, numpy 배열, 또는 이미지 바이트를 전달합니다. EasyOCR(한국어+영어)로 텍스트를 추출한 뒤 text_parser로 넘깁니다.

---

## API 사용법

서버 실행:
```bash
cd /home/jwkim/agent
source venv/bin/activate
cd quant_to_report
uvicorn main:app --reload
```

### POST /api/v1/workflow/run
```bash
# CAC 검사
curl -X POST http://localhost:8000/api/v1/workflow/run \
  -H "Content-Type: application/json" \
  -d '{
    "input_type": "text",
    "exam_type": "CAC",
    "raw_input": {"total_score": 300, "LAD": 150, "LCX": 100, "RCA": 50},
    "reporting_style": "hospital"
  }'

# 전립선 검사
curl -X POST http://localhost:8000/api/v1/workflow/run \
  -H "Content-Type: application/json" \
  -d '{
    "input_type": "text",
    "exam_type": "PROSTATE",
    "raw_input": {"length": 4.5, "height": 4.0, "width": 3.5, "psa": 4.2}
  }'
```

### 응답 형식
```json
{
  "draft_report": "## 소견\n관상동맥 석회화 검사 결과...",
  "confidence": "HIGH",
  "human_review_flag": false,
  "specialist_result": {
    "total_score": 300.0,
    "risk_category": "Moderate",
    "computed_sum": 300.0
  },
  "validation_log": [
    {"rule": "cac_score_present", "passed": true, "severity": "HIGH", "message": "CAC score present"},
    {"rule": "cac_sum_consistency", "passed": true, "severity": "HIGH", "message": "Sum diff=0.00"}
  ],
  "audit_log": [
    {"node": "router", "action": "classify", "details": {...}},
    {"node": "text_parser", "action": "parse", "details": {...}},
    {"node": "cac_agent", "action": "classify", "details": {...}},
    {"node": "validation_agent", "action": "validate", "details": {...}},
    {"node": "report_composer", "action": "generate", "details": {...}}
  ]
}
```

### GET /api/v1/health
```bash
curl http://localhost:8000/api/v1/health
# {"status": "ok", "model": "claude-sonnet-4-6"}
```

### Swagger UI
브라우저에서 `http://localhost:8000/docs` 접속 시 대화형 API 문서를 확인할 수 있습니다.

---

## 보고서 스타일

### hospital (병원용)
- 공식 FINDINGS / IMPRESSION 구조
- 전문 의학 용어 + 영문 병기
- KCD/ICD-10 코드 필드 포함
- 전문의 서명란 포함

### screening_center (검진센터용)
- 요약 먼저, 환자 친화적 한국어
- 의학 용어 사용 시 괄호 안에 설명
- ICD/KCD 코드 생략
- 생활 습관 개선 권고 포함

---

## 환경 변수

```bash
export ANTHROPIC_API_KEY="your-api-key"
```

`report_composer` 노드에서만 사용됩니다. LOW 신뢰도로 `human_review_gate`로 라우팅된 경우 Claude API는 호출되지 않습니다.

---

## 테스트

```bash
# 전체 테스트
pytest tests/ -v

# 통합 테스트만
pytest tests/test_validation.py -v -k "integration"

# 특정 검사 유형만
pytest tests/test_prostate.py -v
```

총 41개 테스트:
- 각 전문 에이전트 단위 테스트 (신뢰도 분기, 수치 계산 검증)
- 전체 그래프 통합 테스트 4개 (Claude API는 mock 처리)

---

## 주요 설계 결정

| 결정 | 이유 |
|------|------|
| LangGraph StateGraph | 조건부 라우팅, 체크포인팅, 상태 지속성 내장 |
| `operator.add` 리듀서 | Append-only 감사 추적 — 노드가 서로의 기록을 덮어쓸 수 없음 |
| 노드가 부분 상태만 반환 | LangGraph 패턴 — 변경된 키만 반환해 상태 병합 |
| 기준값을 JSON으로 분리 | 의학 기준 변경 시 코드 배포 없이 JSON만 수정 |
| 워크플로당 Claude API 1회 호출 | 비용 제어, 지연 시간 예측 가능, 수치 결정 경로에 LLM 없음 |
| EasyOCR 모듈 수준 싱글톤 | Reader 초기화 5~10초 소요 — 싱글톤으로 재초기화 방지 |
