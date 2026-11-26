provider "mgc" {
  api_key = var.api_key # só via TF_VAR_api_key (NFR-4)
  region  = var.region
}
