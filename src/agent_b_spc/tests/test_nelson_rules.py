"""Nelson 룰 순수 함수 유닛테스트 (B3-1 DoD 8/8)."""
from src.agent_b_spc.nelson_rules import Zones, rule_n1

# 표준 zones: center=0, σ=1 → s1=±1, s2=±2, s3=±3
Z = Zones.from_limit(center=0.0, sigma=1.0)


def test_n1_beyond_3sigma_fires():
    assert rule_n1([3.5], Z) is True      # +3σ 밖
    assert rule_n1([-3.5], Z) is True     # -3σ 밖


def test_n1_within_returns_false():
    assert rule_n1([2.9], Z) is False


def test_n1_exact_boundary_is_strict_false():
    assert rule_n1([3.0], Z) is False     # 정확히 s3p → 위반 아님(strict)


def test_n1_empty_returns_false():
    assert rule_n1([], Z) is False


from src.agent_b_spc.nelson_rules import rule_n2, rule_n3


def test_n2_nine_same_side_fires():
    assert rule_n2([0.5] * 9, Z) is True       # 9점 전부 center 위
    assert rule_n2([-0.5] * 9, Z) is True


def test_n2_eight_only_false():
    assert rule_n2([0.5] * 8, Z) is False


def test_n2_middle_opposite_breaks():
    assert rule_n2([0.5, 0.5, 0.5, 0.5, -0.5, 0.5, 0.5, 0.5, 0.5], Z) is False


def test_n2_middle_equals_center_breaks():
    # ==center는 위도 아래도 아님 → run 단절 (일관성 잠금)
    assert rule_n2([0.5, 0.5, 0.5, 0.5, 0.0, 0.5, 0.5, 0.5, 0.5], Z) is False


def test_n3_six_monotonic_up_fires():
    assert rule_n3([1, 2, 3, 4, 5, 6], Z) is True
    assert rule_n3([6, 5, 4, 3, 2, 1], Z) is True


def test_n3_tie_breaks_strict():
    assert rule_n3([1, 2, 3, 3, 4, 5], Z) is False   # 동점 → strict 단절
