terraform {
  required_version = ">= 1.5"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 5.0"
    }
    random = {
      source  = "hashicorp/random"
      version = "~> 3.6"
    }
  }
}

provider "aws" {
  region = var.region

  # Ephemeral=true 는 llm-ec2-experiment 와 같은 표기다 — "발표 주간이 끝나면 지운다".
  # 비용 대시보드에서 Project 태그로 GPU 노드와 앱 스택을 분리해 볼 수 있게 이름을 다르게 둔다.
  default_tags {
    tags = {
      Project   = "aitch-app-stack"
      ManagedBy = "terraform"
      Ephemeral = "true"
    }
  }
}
