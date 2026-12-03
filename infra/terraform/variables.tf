variable "api_key" {
  description = "API key da Magalu Cloud; só via TF_VAR_api_key, nunca em arquivo"
  type        = string
  sensitive   = true
}

variable "region" {
  description = "Região da Magalu Cloud (S-69)"
  type        = string
  default     = "br-se1"
}

variable "vpc_name" {
  description = "Nome da VPC dos IPs públicos; confirmado na T23 (S-60)"
  type        = string
  default     = "vpc_default"
}

variable "availability_zone" {
  description = "Confirmado no catálogo da br-se1 (S-69)"
  type        = string
  default     = "br-se1-a"
}

variable "machine_type" {
  description = "2 vCPU, 4096 MB, disco de 20 GB; confirmado na T23 (grupo B)"
  type        = string
  default     = "BV2-4-20"
}

variable "image" {
  description = "Confirmado na T23 (grupo B)"
  type        = string
  default     = "cloud-ubuntu-24.04 LTS"
}

variable "volume_type" {
  description = "NVMe, 1000 IOPS; confirmado na T23 (grupo B)"
  type        = string
  default     = "cloud_nvme1k"
}

variable "volume_size_gb" {
  type    = number
  default = 20
}

variable "ssh_public_key_path" {
  description = "Caminho da chave pública SSH do autor (a chave fica fora do repositório)"
  type        = string
}

variable "admin_cidr" {
  description = "IP do autor em /32, via TF_VAR_admin_cidr; único origem liberada para SSH (S-20)"
  type        = string
}
