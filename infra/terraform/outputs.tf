output "nodes" {
  description = "Nome, IP público e IP privado de cada VM (entrada do inventário do Ansible)"
  value = [for i, vm in mgc_virtual_machine_instances.node : {
    name       = vm.name
    public_ip  = mgc_network_public_ips.node[i].public_ip
    private_ip = vm.local_ipv4
  }]
}

output "volume_ids" {
  value = mgc_block_storage_volumes.osd[*].id
}
