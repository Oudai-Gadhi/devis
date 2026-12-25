terraform {
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
}

provider "aws" {
  region = "eu-west-3"
}

variable "image" {
  description = "Image published by the pipeline on GHCR"
  type        = string
  default     = "ghcr.io/oudai-gadhi/devis-app:15540cf484779c575188f4c62ef2252e1c0a8349"
}

variable "certificate_arn" {
  description = "HTTPS certificate of the domain name, created in AWS"
  type        = string
}

variable "zones" {
  description = "The two availability zones we use"
  type        = list(string)
  default     = ["eu-west-3a", "eu-west-3b"]
}

