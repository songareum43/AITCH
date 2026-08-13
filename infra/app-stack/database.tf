# ============================================================================
# RDS PostgreSQL — **정본만** 관리형으로 (설계 §0 원칙 1)
#
# 티어가 아니라 "잃으면 복구 불가능한가" 로 갈랐다. 정본은 PG 하나다 —
# 승인 이력(approval_records)·감사·관리선·LangGraph 체크포인터. Kafka(휘발)·Qdrant(재적재
# 가능)는 관리형을 살 이유가 없어 노드 안 컨테이너로 남는다.
#
# Multi-AZ 를 켜지 않는 이유: 데모 규모에 과잉이다. 잃는 것은 몇 분의 가용성이고,
# 지키려는 것은 무결성인데 그건 단일 인스턴스 + 자동 백업으로 선다.
# ============================================================================

# 최종 스냅샷 이름은 계정 안에서 **유일**해야 한다. 이름을 고정하면
# 「만들고 → 확인하고 → 지운다」를 두 번째 돌 때 `DBSnapshotAlreadyExists` 로 **destroy 가
# 실패한다** — 지우려는 순간에, 그것도 처음이 아니라 두 번째에 터지는 자리다.
# state 수명당 한 번 뽑히므로 apply 를 반복해도 이름이 흔들리지 않는다.
resource "random_id" "snapshot" {
  count = var.enable_rds ? 1 : 0

  byte_length = 4
}

resource "aws_db_subnet_group" "main" {
  count = var.enable_rds ? 1 : 0

  name       = "${var.name}-db-subnet-group"
  subnet_ids = aws_subnet.private[*].id

  tags = { Name = "${var.name}-db-subnet-group" }
}

# `sslmode` 전 서비스 점검(설계 §7 B2 ⓒ)의 서버 쪽 절반.
# rds.force_ssl=1 이면 평문 접속이 **연결 단계에서 거부**되므로, 붙는 순간 알게 된다 —
# "붙긴 붙는데 평문" 으로 흘러가는 것보다 낫다.
resource "aws_db_parameter_group" "main" {
  count = var.enable_rds ? 1 : 0

  # ⚠️ `name` 이 아니라 `name_prefix` 다. 파라미터를 바꾸면 이 리소스는 **교체**되는데,
  #    create_before_destroy 와 고정 이름이 만나면 "같은 이름을 먼저 만들려다" 실패한다.
  name_prefix = "${var.name}-pg${var.db_engine_version}-"
  family      = "postgres${var.db_engine_version}"

  parameter {
    name  = "rds.force_ssl"
    value = "1"
  }

  # 서비스 10종 × 커넥션 풀 합계가 인스턴스 기본 max_connections 안인지 확인해야 한다
  # (설계 §7 B2 ⓑ). 기본값 계산식은 인스턴스 클래스 메모리에 비례하므로 여기서 못박지
  # 않고, 스모크에서 `SELECT count(*) FROM pg_stat_activity` 로 실측해 필요하면 올린다.

  lifecycle {
    create_before_destroy = true
  }
}

resource "aws_db_instance" "main" {
  count = var.enable_rds ? 1 : 0

  identifier     = "${var.name}-postgres"
  engine         = "postgres"
  engine_version = var.db_engine_version
  instance_class = var.db_instance_class

  allocated_storage = var.db_allocated_storage
  storage_type      = "gp3"
  storage_encrypted = true

  db_name  = var.db_name
  username = var.db_username
  password = random_password.db[0].result
  port     = 5432

  db_subnet_group_name   = aws_db_subnet_group.main[0].name
  vpc_security_group_ids = [aws_security_group.rds.id]
  parameter_group_name   = aws_db_parameter_group.main[0].name

  # 프라이빗 서브넷 + publicly_accessible=false. 노트북에서 직접 psql 은 불가하고,
  # 앱 노드를 통해서만 닿는다(SSM 포트포워딩으로 임시 터널은 가능).
  publicly_accessible = false
  multi_az            = false

  backup_retention_period = var.db_backup_retention_days
  skip_final_snapshot     = var.db_skip_final_snapshot
  final_snapshot_identifier = var.db_skip_final_snapshot ? null : format(
    "%s-final-%s", var.name, random_id.snapshot[0].hex
  )

  # 마이너 버전 자동 업그레이드는 켠다(보안 패치). 메이저는 engine_version 으로만.
  auto_minor_version_upgrade = true

  # 발표 주간에 유지보수 창이 열리면 곤란하다 — 한국시간 새벽으로 밀어둔다(UTC 표기).
  maintenance_window           = "mon:17:00-mon:18:00" # KST 화 02:00~03:00
  backup_window                = "16:00-16:30"         # KST 화 01:00~01:30
  copy_tags_to_snapshot        = true
  deletion_protection          = false # 「만들고 → 확인하고 → 지운다」 운용이라 끈다
  performance_insights_enabled = false

  tags = { Name = "${var.name}-postgres" }
}
