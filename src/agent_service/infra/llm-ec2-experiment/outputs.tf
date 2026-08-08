output "instance_id" {
  description = "EC2 인스턴스 ID"
  value       = aws_instance.llm.id
}

output "public_ip" {
  description = "퍼블릭 IP (스팟 재기동 시 바뀔 수 있음)"
  value       = aws_instance.llm.public_ip
}

output "purchase_mode" {
  description = "구매 모드 — 측정 라운드를 돌리기 전에 이 값이 on-demand 인지 확인한다"
  value = var.use_spot ? (
    "spot ⚠️ 언제든 2분 예고 후 회수됨 — 결과가 버려지면 안 되는 작업이면 -var use_spot 을 빼라(기본=온디맨드)"
  ) : "on-demand ✅ 회수 없음 (기본값)"
}

output "ollama_endpoint" {
  description = "Ollama API 엔드포인트"
  value       = var.expose_ollama_port ? "http://${aws_instance.llm.public_ip}:11434" : "(미개방) SSM/SSH 터널로 접근"
}

output "vllm_endpoint" {
  # ⚠️ /v1 을 붙이지 않는다 — 앱(app/llm/vllm.py)이 base_url 에 "/v1/chat/completions" 를 붙이므로
  #    여기서 /v1 을 주면 http://ip:8000/v1/v1/chat/completions 가 되어 404. 이 값이 곧
  #    AGENT_LLM_BASE_URL (.env) 이다. 사람이 curl 로 찔러볼 땐 아래 vllm_test_command 사용.
  description = "vLLM 서버 주소 = AGENT_LLM_BASE_URL 에 그대로 넣는 값 (serving_engine = vllm | both)"
  value = var.serving_engine == "ollama" ? "(미사용) serving_engine=ollama" : (
    var.expose_vllm_port
    ? "http://${aws_instance.llm.public_ip}:${var.vllm_port}"
    : "(미개방) SSM/SSH 터널로 접근"
  )
}

output "vllm_test_command" {
  description = "vLLM 준비 확인 curl (모델 로딩에 수 분 — 뜨면 모델 id 가 나온다)"
  value       = "curl -s http://${aws_instance.llm.public_ip}:${var.vllm_port}/v1/models"
}

output "engine_switch_hint" {
  description = "both 모드에서 엔진 전환 (VRAM 공유 → 순차 비교)"
  value       = var.serving_engine == "both" ? "SSM 접속 후: sudo use_vllm.sh  /  sudo use_ollama.sh" : "(단일 엔진 모드)"
}

output "ssh_command" {
  description = "SSH 접속 명령 (key_pair_name 설정 시)"
  value       = var.key_pair_name == null ? "(키페어 없음) SSM으로 접속: aws ssm start-session --target ${aws_instance.llm.id} --region ${var.region}" : "ssh ubuntu@${aws_instance.llm.public_ip}"
}

output "test_command" {
  description = "생성 테스트 curl"
  value       = "curl http://${aws_instance.llm.public_ip}:11434/api/generate -d '{\"model\":\"${var.ollama_model_name}\",\"prompt\":\"hello\",\"stream\":false}'"
}

output "bootstrap_log_hint" {
  description = "부팅 로그 확인"
  value       = "SSM/SSH 접속 후: sudo tail -f /var/log/llm-bootstrap.log"
}
