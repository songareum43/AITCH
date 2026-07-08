output "instance_id" {
  description = "EC2 인스턴스 ID"
  value       = aws_instance.llm.id
}

output "public_ip" {
  description = "퍼블릭 IP (스팟 재기동 시 바뀔 수 있음)"
  value       = aws_instance.llm.public_ip
}

output "ollama_endpoint" {
  description = "Ollama API 엔드포인트"
  value       = var.expose_ollama_port ? "http://${aws_instance.llm.public_ip}:11434" : "(미개방) SSM/SSH 터널로 접근"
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
