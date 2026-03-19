"""
질병 온톨로지 시스템
==================
검사(Test) → 진단(Diagnosis) → 처방(Prescription) 워크플로우

처방 간에는 선후관계(순서 경로)가 존재합니다.
"""

from dataclasses import dataclass, field
from typing import Optional
from collections import deque


# ──────────────────────────────────────────────
# 데이터 모델
# ──────────────────────────────────────────────

@dataclass
class Test:
    """검사"""
    id: str
    name: str
    description: str = ""
    category: str = ""          # 예: "혈액검사", "영상검사", "기능검사"
    unit: str = ""              # 결과 단위
    normal_range: str = ""      # 정상 범위

    def __hash__(self):
        return hash(self.id)


@dataclass
class Diagnosis:
    """진단"""
    id: str
    name: str
    icd_code: str = ""          # ICD-10 코드
    description: str = ""
    severity: str = ""          # "경증", "중등증", "중증"

    def __hash__(self):
        return hash(self.id)


@dataclass
class Prescription:
    """처방"""
    id: str
    name: str
    type: str = ""              # "약물", "시술", "생활습관", "추가검사"
    dosage: str = ""
    duration: str = ""
    description: str = ""

    def __hash__(self):
        return hash(self.id)


# ──────────────────────────────────────────────
# 처방 경로 (선후관계 DAG)
# ──────────────────────────────────────────────

class PrescriptionPath:
    """처방 간 선후관계를 DAG(방향 비순환 그래프)로 관리"""

    def __init__(self):
        self._adj: dict[str, list[str]] = {}       # 선행 → [후행]
        self._prescriptions: dict[str, Prescription] = {}

    def add_prescription(self, rx: Prescription):
        self._prescriptions[rx.id] = rx
        self._adj.setdefault(rx.id, [])

    def add_order(self, before_id: str, after_id: str):
        """선후관계 추가: before → after"""
        if before_id not in self._prescriptions or after_id not in self._prescriptions:
            raise ValueError("등록되지 않은 처방 ID입니다")
        if self._would_cycle(before_id, after_id):
            raise ValueError(f"순환이 발생합니다: {before_id} → {after_id}")
        self._adj[before_id].append(after_id)

    def _would_cycle(self, src: str, dst: str) -> bool:
        """dst → src 경로가 있으면 순환"""
        visited = set()
        queue = deque([dst])
        while queue:
            node = queue.popleft()
            if node == src:
                return True
            if node in visited:
                continue
            visited.add(node)
            queue.extend(self._adj.get(node, []))
        # src가 dst의 후손이면 순환 — 위에서 이미 체크
        # 반대로 dst→src 경로 확인을 위해 src==dst 체크도 필요
        return False

    def get_ordered_sequence(self) -> list[Prescription]:
        """위상 정렬로 처방 실행 순서 반환"""
        in_degree: dict[str, int] = {pid: 0 for pid in self._prescriptions}
        for src, targets in self._adj.items():
            for t in targets:
                in_degree[t] += 1

        queue = deque([pid for pid, deg in in_degree.items() if deg == 0])
        result = []
        while queue:
            node = queue.popleft()
            result.append(self._prescriptions[node])
            for neighbor in self._adj.get(node, []):
                in_degree[neighbor] -= 1
                if in_degree[neighbor] == 0:
                    queue.append(neighbor)

        if len(result) != len(self._prescriptions):
            raise RuntimeError("순환이 존재하여 정렬 불가")
        return result

    def get_next(self, rx_id: str) -> list[Prescription]:
        """특정 처방 이후에 해야 할 처방 목록"""
        return [self._prescriptions[pid] for pid in self._adj.get(rx_id, [])]

    def get_all_paths(self, start_id: str) -> list[list[Prescription]]:
        """시작 처방부터 끝까지 가능한 모든 경로"""
        paths = []

        def dfs(current: str, path: list[Prescription]):
            nexts = self._adj.get(current, [])
            if not nexts:
                paths.append(list(path))
                return
            for nid in nexts:
                path.append(self._prescriptions[nid])
                dfs(nid, path)
                path.pop()

        path = [self._prescriptions[start_id]]
        dfs(start_id, path)
        return paths


# ──────────────────────────────────────────────
# 질병 온톨로지
# ──────────────────────────────────────────────

@dataclass
class DiseaseEntry:
    """하나의 질병에 대한 온톨로지 항목"""
    diagnosis: Diagnosis
    tests: list[Test] = field(default_factory=list)
    prescription_path: PrescriptionPath = field(default_factory=PrescriptionPath)


class DiseaseOntology:
    """
    질병 온톨로지 메인 클래스

    워크플로우: 검사 → 진단 → 처방 (처방 간 선후관계)
    """

    def __init__(self):
        self._entries: dict[str, DiseaseEntry] = {}  # diagnosis_id → DiseaseEntry

    def add_disease(self, diagnosis: Diagnosis, tests: list[Test],
                    prescriptions: list[Prescription],
                    prescription_orders: Optional[list[tuple[str, str]]] = None) -> DiseaseEntry:
        """
        질병 등록

        Args:
            diagnosis: 진단 정보
            tests: 이 질병을 진단하기 위한 검사 목록
            prescriptions: 처방 목록
            prescription_orders: 처방 간 선후관계 [(선행ID, 후행ID), ...]
        """
        entry = DiseaseEntry(diagnosis=diagnosis, tests=tests)

        for rx in prescriptions:
            entry.prescription_path.add_prescription(rx)

        if prescription_orders:
            for before_id, after_id in prescription_orders:
                entry.prescription_path.add_order(before_id, after_id)

        self._entries[diagnosis.id] = entry
        return entry

    def get_disease(self, diagnosis_id: str) -> Optional[DiseaseEntry]:
        return self._entries.get(diagnosis_id)

    def get_all_diseases(self) -> list[DiseaseEntry]:
        return list(self._entries.values())

    def find_by_test(self, test_id: str) -> list[DiseaseEntry]:
        """특정 검사로 진단 가능한 질병 목록"""
        return [e for e in self._entries.values()
                if any(t.id == test_id for t in e.tests)]

    def find_by_symptom_keyword(self, keyword: str) -> list[DiseaseEntry]:
        """키워드로 질병 검색 (진단명, 설명)"""
        keyword = keyword.lower()
        return [e for e in self._entries.values()
                if keyword in e.diagnosis.name.lower()
                or keyword in e.diagnosis.description.lower()]

    def get_workflow(self, diagnosis_id: str) -> Optional[dict]:
        """
        질병의 전체 워크플로우 반환

        Returns:
            {
                "진단": Diagnosis,
                "검사": [Test, ...],
                "처방_순서": [Prescription, ...],  # 위상정렬된 순서
                "처방_경로": [[Prescription, ...], ...]  # 가능한 모든 경로
            }
        """
        entry = self._entries.get(diagnosis_id)
        if not entry:
            return None

        ordered = entry.prescription_path.get_ordered_sequence()

        # 시작 처방(선행 없는 것) 찾기
        all_afters = set()
        for targets in entry.prescription_path._adj.values():
            all_afters.update(targets)
        starts = [rx for rx in ordered if rx.id not in all_afters]

        all_paths = []
        for start in starts:
            all_paths.extend(entry.prescription_path.get_all_paths(start.id))

        return {
            "진단": entry.diagnosis,
            "검사": entry.tests,
            "처방_순서": ordered,
            "처방_경로": all_paths,
        }

    def print_workflow(self, diagnosis_id: str):
        """워크플로우를 보기 좋게 출력"""
        wf = self.get_workflow(diagnosis_id)
        if not wf:
            print(f"질병 '{diagnosis_id}'를 찾을 수 없습니다.")
            return

        diag = wf["진단"]
        print(f"\n{'='*60}")
        print(f"  질병: {diag.name} ({diag.icd_code})")
        print(f"  설명: {diag.description}")
        print(f"  중증도: {diag.severity}")
        print(f"{'='*60}")

        print(f"\n[1단계: 검사]")
        for i, t in enumerate(wf["검사"], 1):
            print(f"  {i}. {t.name} ({t.category})")
            if t.normal_range:
                print(f"     정상범위: {t.normal_range} {t.unit}")

        print(f"\n  ──── 검사 결과 기반 ────▶  진단: {diag.name}")

        print(f"\n[2단계: 처방 순서]")
        for i, rx in enumerate(wf["처방_순서"], 1):
            print(f"  {i}. [{rx.type}] {rx.name}")
            if rx.dosage:
                print(f"     용량: {rx.dosage}")
            if rx.duration:
                print(f"     기간: {rx.duration}")

        if wf["처방_경로"]:
            print(f"\n[처방 경로 (선후관계)]")
            for i, path in enumerate(wf["처방_경로"], 1):
                names = [rx.name for rx in path]
                print(f"  경로 {i}: {' → '.join(names)}")

        print()


# ──────────────────────────────────────────────
# 샘플 데이터 구축
# ──────────────────────────────────────────────

def build_sample_ontology() -> DiseaseOntology:
    """샘플 질병 온톨로지 생성"""
    ontology = DiseaseOntology()

    # ── 1. 제2형 당뇨병 ──────────────────────────
    ontology.add_disease(
        diagnosis=Diagnosis(
            id="DM2", name="제2형 당뇨병",
            icd_code="E11", severity="중등증",
            description="인슐린 저항성으로 인한 만성 고혈당 상태"
        ),
        tests=[
            Test(id="T_FBS", name="공복혈당검사", category="혈액검사",
                 unit="mg/dL", normal_range="70-100"),
            Test(id="T_HBA1C", name="당화혈색소(HbA1c)", category="혈액검사",
                 unit="%", normal_range="4.0-5.6"),
            Test(id="T_OGTT", name="경구당부하검사", category="기능검사",
                 unit="mg/dL", normal_range="<140 (2시간)"),
        ],
        prescriptions=[
            Prescription(id="RX_DM_LIFE", name="생활습관 개선", type="생활습관",
                         description="식이요법, 운동요법"),
            Prescription(id="RX_DM_MET", name="메트포르민 투여", type="약물",
                         dosage="500mg 1일 2회", duration="지속"),
            Prescription(id="RX_DM_SULF", name="설포닐유레아 추가", type="약물",
                         dosage="글리메피리드 1mg", duration="혈당 미조절 시"),
            Prescription(id="RX_DM_INS", name="인슐린 요법", type="약물",
                         dosage="기저 인슐린 10단위", duration="경구약 실패 시"),
            Prescription(id="RX_DM_MONITOR", name="자가혈당 모니터링", type="추가검사",
                         description="하루 2-4회 혈당 측정"),
        ],
        prescription_orders=[
            ("RX_DM_LIFE", "RX_DM_MET"),       # 생활습관 → 메트포르민
            ("RX_DM_MET", "RX_DM_SULF"),       # 메트포르민 → 설포닐유레아
            ("RX_DM_MET", "RX_DM_INS"),        # 메트포르민 → 인슐린 (분기)
            ("RX_DM_LIFE", "RX_DM_MONITOR"),   # 생활습관 → 모니터링
        ]
    )

    # ── 2. 고혈압 ────────────────────────────────
    ontology.add_disease(
        diagnosis=Diagnosis(
            id="HTN", name="본태성 고혈압",
            icd_code="I10", severity="중등증",
            description="원인 불명의 지속적 혈압 상승"
        ),
        tests=[
            Test(id="T_BP", name="혈압 측정", category="기능검사",
                 unit="mmHg", normal_range="<120/80"),
            Test(id="T_ECG", name="심전도(ECG)", category="기능검사",
                 normal_range="정상 동리듬"),
            Test(id="T_CREAT", name="혈청 크레아티닌", category="혈액검사",
                 unit="mg/dL", normal_range="0.6-1.2"),
            Test(id="T_LIPID", name="지질 패널", category="혈액검사",
                 unit="mg/dL", normal_range="총콜레스테롤 <200"),
        ],
        prescriptions=[
            Prescription(id="RX_HTN_LIFE", name="생활습관 교정", type="생활습관",
                         description="저염식, 체중감량, 금연, 절주"),
            Prescription(id="RX_HTN_ACE", name="ACE 억제제", type="약물",
                         dosage="라미프릴 5mg", duration="지속"),
            Prescription(id="RX_HTN_ARB", name="ARB 투여", type="약물",
                         dosage="발사르탄 80mg", duration="ACE 부작용 시"),
            Prescription(id="RX_HTN_CCB", name="칼슘채널차단제 추가", type="약물",
                         dosage="암로디핀 5mg", duration="병용요법"),
            Prescription(id="RX_HTN_DIUR", name="이뇨제 추가", type="약물",
                         dosage="히드로클로로티아지드 12.5mg", duration="3제 병용"),
        ],
        prescription_orders=[
            ("RX_HTN_LIFE", "RX_HTN_ACE"),    # 생활습관 → ACE억제제
            ("RX_HTN_LIFE", "RX_HTN_ARB"),    # 생활습관 → ARB (ACE 대안)
            ("RX_HTN_ACE", "RX_HTN_CCB"),     # ACE → 칼슘채널차단제
            ("RX_HTN_ARB", "RX_HTN_CCB"),     # ARB → 칼슘채널차단제
            ("RX_HTN_CCB", "RX_HTN_DIUR"),    # 칼슘채널차단제 → 이뇨제
        ]
    )

    # ── 3. 폐렴 ──────────────────────────────────
    ontology.add_disease(
        diagnosis=Diagnosis(
            id="PNEU", name="지역사회획득 폐렴",
            icd_code="J18.9", severity="중등증",
            description="폐 실질의 급성 감염성 염증"
        ),
        tests=[
            Test(id="T_CXR", name="흉부 X선", category="영상검사",
                 normal_range="침윤 음영 없음"),
            Test(id="T_CBC", name="일반혈액검사(CBC)", category="혈액검사",
                 unit="cells/μL", normal_range="WBC 4,000-10,000"),
            Test(id="T_CRP", name="C-반응성 단백(CRP)", category="혈액검사",
                 unit="mg/L", normal_range="<10"),
            Test(id="T_SPUTUM", name="객담 배양검사", category="미생물검사",
                 normal_range="정상 상재균"),
            Test(id="T_PCT", name="프로칼시토닌", category="혈액검사",
                 unit="ng/mL", normal_range="<0.1"),
        ],
        prescriptions=[
            Prescription(id="RX_PN_AMOX", name="아목시실린 투여", type="약물",
                         dosage="1g 1일 3회", duration="7-10일"),
            Prescription(id="RX_PN_MACRO", name="마크로라이드 병용", type="약물",
                         dosage="아지스로마이신 500mg", duration="3-5일"),
            Prescription(id="RX_PN_RESP", name="호흡기 플루오로퀴놀론", type="약물",
                         dosage="레보플록사신 750mg", duration="5-7일",
                         description="페니실린 알레르기 시 대안"),
            Prescription(id="RX_PN_FEVER", name="해열진통제", type="약물",
                         dosage="아세트아미노펜 500mg", duration="증상 조절"),
            Prescription(id="RX_PN_FU", name="추적 흉부 X선", type="추가검사",
                         description="치료 4-6주 후 확인"),
        ],
        prescription_orders=[
            ("RX_PN_AMOX", "RX_PN_MACRO"),   # 아목시실린 → 마크로라이드 병용
            ("RX_PN_AMOX", "RX_PN_FU"),      # 아목시실린 → 추적검사
            ("RX_PN_MACRO", "RX_PN_FU"),     # 마크로라이드 → 추적검사
            ("RX_PN_FEVER", "RX_PN_FU"),     # 해열제 → 추적검사
        ]
    )

    # ── 4. 위식도역류질환(GERD) ──────────────────
    ontology.add_disease(
        diagnosis=Diagnosis(
            id="GERD", name="위식도역류질환",
            icd_code="K21", severity="경증",
            description="위산이 식도로 역류하여 발생하는 증상 및 합병증"
        ),
        tests=[
            Test(id="T_EGD", name="상부위장관내시경", category="내시경검사",
                 normal_range="정상 식도점막"),
            Test(id="T_PH24", name="24시간 식도 pH 모니터링", category="기능검사",
                 normal_range="DeMeester 점수 <14.72"),
            Test(id="T_MANOMETRY", name="식도내압검사", category="기능검사",
                 normal_range="LES 압력 10-35mmHg"),
        ],
        prescriptions=[
            Prescription(id="RX_GD_LIFE", name="생활습관 교정", type="생활습관",
                         description="취침 전 음식 제한, 상체 거상, 체중감량"),
            Prescription(id="RX_GD_PPI", name="PPI 투여", type="약물",
                         dosage="오메프라졸 20mg 1일 1회", duration="8주"),
            Prescription(id="RX_GD_H2RA", name="H2RA 투여", type="약물",
                         dosage="라니티딘 150mg 1일 2회", duration="야간증상"),
            Prescription(id="RX_GD_SURG", name="항역류 수술", type="시술",
                         description="니센 위저추벽성형술 (약물 불응 시)"),
        ],
        prescription_orders=[
            ("RX_GD_LIFE", "RX_GD_PPI"),     # 생활습관 → PPI
            ("RX_GD_LIFE", "RX_GD_H2RA"),    # 생활습관 → H2RA
            ("RX_GD_PPI", "RX_GD_SURG"),     # PPI → 수술
        ]
    )

    # ── 5. 갑상선기능저하증 ──────────────────────
    ontology.add_disease(
        diagnosis=Diagnosis(
            id="HYPO_THYROID", name="갑상선기능저하증",
            icd_code="E03.9", severity="중등증",
            description="갑상선 호르몬 분비 부족으로 인한 대사 저하"
        ),
        tests=[
            Test(id="T_TSH", name="갑상선자극호르몬(TSH)", category="혈액검사",
                 unit="mIU/L", normal_range="0.4-4.0"),
            Test(id="T_FT4", name="유리T4", category="혈액검사",
                 unit="ng/dL", normal_range="0.8-1.8"),
            Test(id="T_FT3", name="유리T3", category="혈액검사",
                 unit="pg/mL", normal_range="2.3-4.2"),
            Test(id="T_TPO", name="항TPO 항체", category="혈액검사",
                 unit="IU/mL", normal_range="<35"),
        ],
        prescriptions=[
            Prescription(id="RX_TH_LEVO", name="레보티록신 투여", type="약물",
                         dosage="25-50mcg 초기, 점진적 증량", duration="평생 복용"),
            Prescription(id="RX_TH_MONITOR", name="TSH 추적검사", type="추가검사",
                         description="6-8주 간격 TSH 확인 후 용량 조절"),
            Prescription(id="RX_TH_DOSE_ADJ", name="용량 조절", type="약물",
                         description="TSH 정상화까지 4-6주 간격 용량 조절"),
            Prescription(id="RX_TH_ANNUAL", name="연간 정기검진", type="추가검사",
                         description="안정화 후 6-12개월 간격 추적"),
        ],
        prescription_orders=[
            ("RX_TH_LEVO", "RX_TH_MONITOR"),      # 레보티록신 → TSH 추적
            ("RX_TH_MONITOR", "RX_TH_DOSE_ADJ"),  # TSH 추적 → 용량 조절
            ("RX_TH_DOSE_ADJ", "RX_TH_ANNUAL"),   # 용량 조절 → 연간 정기검진
        ]
    )

    return ontology


# ──────────────────────────────────────────────
# 실행
# ──────────────────────────────────────────────

if __name__ == "__main__":
    onto = build_sample_ontology()

    print("╔══════════════════════════════════════════════════════════╗")
    print("║          질병 온톨로지 시스템 (Disease Ontology)          ║")
    print("║     검사 → 진단 → 처방 (처방 간 선후관계 포함)            ║")
    print("╚══════════════════════════════════════════════════════════╝")

    # 전체 질병 워크플로우 출력
    for entry in onto.get_all_diseases():
        onto.print_workflow(entry.diagnosis.id)

    # 검사로 질병 찾기 예시
    print("\n" + "="*60)
    print("  [검사 기반 질병 탐색 예시]")
    print("="*60)
    results = onto.find_by_test("T_FBS")
    print(f"\n  '공복혈당검사(T_FBS)'로 진단 가능한 질병:")
    for r in results:
        print(f"    - {r.diagnosis.name} ({r.diagnosis.icd_code})")

    results = onto.find_by_test("T_CBC")
    print(f"\n  '일반혈액검사(T_CBC)'로 진단 가능한 질병:")
    for r in results:
        print(f"    - {r.diagnosis.name} ({r.diagnosis.icd_code})")

    # 키워드 검색 예시
    print(f"\n  '혈당' 키워드로 검색:")
    results = onto.find_by_symptom_keyword("혈당")
    for r in results:
        print(f"    - {r.diagnosis.name}: {r.diagnosis.description}")
