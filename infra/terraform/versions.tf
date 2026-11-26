terraform {
  # argumentos write-only do provider (creation_security_groups) exigem 1.11+
  required_version = ">= 1.11"
  required_providers {
    mgc = {
      source  = "magalucloud/mgc"
      version = "= 0.56.0"
    }
  }
}
