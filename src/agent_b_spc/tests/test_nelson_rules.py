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
