# T23: confirma os nomes do catálogo da Magalu Cloud antes de qualquer apply (S-19, grupo B).
# Só data sources e outputs: `terraform plan` lê o catálogo e não cria nenhum recurso.
# A API key entra só por TF_VAR_api_key (NFR-4). Rode com `make infra-catalog`.

terraform {
  required_version = ">= 1.11"
  required_providers {
    mgc = {
      source  = "magalucloud/mgc"
      version = "= 0.56.0"
    }
  }
}

variable "api_key" {
  type      = string
  sensitive = true
}

variable "region" {
  type    = string
  default = "br-se1"
}

provider "mgc" {
  api_key = var.api_key
  region  = var.region
}

data "mgc_virtual_machine_types" "all" {}
data "mgc_virtual_machine_images" "all" {}
data "mgc_block_storage_volume_types" "all" {}
data "mgc_availability_zones" "all" {}
data "mgc_network_vpcs" "all" {}
data "mgc_network_security_groups" "all" {}

locals {
  default_security_group = one([for sg in data.mgc_network_security_groups.all.items : sg if sg.is_default])
}

data "mgc_network_security_group" "default" {
  id = local.default_security_group.id
}

# Grupo B, item 1: machine types com 2 vCPU (procure BV2-4-20; ram e disk na unidade da API)
output "machine_types_2_vcpu" {
  value = [for t in data.mgc_virtual_machine_types.all.machine_types :
    { name = t.name, id = t.id, vcpu = t.vcpu, ram = t.ram, disk = t.disk, availability_zones = t.availability_zones }
  if t.vcpu == 2]
}

# Grupo B, item 3: imagens Ubuntu 24.04 (procure "cloud-ubuntu-24.04 LTS")
output "ubuntu_24_04_images" {
  value = [for i in data.mgc_virtual_machine_images.all.images :
    { name = i.name, id = i.id, availability_zones = i.availability_zones }
  if strcontains(lower(i.name), "ubuntu") && strcontains(i.name, "24.04")]
}

# Grupo B, item 2: tipos de volume (procure cloud_nvme1k)
output "volume_types" {
  value = [for v in data.mgc_block_storage_volume_types.all.volume_types :
    { name = v.name, id = v.id, disk_type = v.disk_type, iops = v.iops, status = v.status, availability_zones = v.availability_zones }
  ]
}

# Grupo B, item 3: zonas da região (procure br-se1-a; S-69)
output "availability_zones" {
  value = data.mgc_availability_zones.all.regions
}

# Grupo B, item 3: VPC padrão (o vpc_id do security group padrão)
output "vpcs" {
  value = data.mgc_network_vpcs.all.items
}

output "default_security_group" {
  value = {
    id     = local.default_security_group.id
    name   = local.default_security_group.name
    vpc_id = local.default_security_group.vpc_id
  }
}

# Regras do security group padrão, para o registro (S-29)
output "default_security_group_rules" {
  value = [for r in data.mgc_network_security_group.default.rules :
    { direction = r.direction, ethertype = r.ethertype, protocol = r.protocol, port_range_min = r.port_range_min,
    port_range_max = r.port_range_max, remote_ip_prefix = r.remote_ip_prefix }
  ]
}
