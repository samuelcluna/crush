# Cluster do E4: 3 VMs, 2 volumes de 20 GB por VM (6 OSDs) e 3 IPs públicos gerenciados (S-17, S-19, S-20).

resource "mgc_ssh_keys" "lab" {
  name = "crush-lab"
  key  = file(pathexpand(var.ssh_public_key_path))
}

resource "mgc_virtual_machine_instances" "node" {
  count                    = 3
  name                     = "crush-ceph-${count.index + 1}"
  machine_type             = var.machine_type
  image                    = var.image
  ssh_key_name             = mgc_ssh_keys.lab.name
  availability_zone        = var.availability_zone
  creation_security_groups = [mgc_network_security_groups.lab.id]
  # sem IP público automático na criação: ele não seria apagado no destroy (S-20)
  depends_on = [mgc_network_security_groups_rules.egress]
}

resource "mgc_block_storage_volumes" "osd" {
  count             = 6
  name              = "crush-osd-${count.index}"
  size              = var.volume_size_gb
  type              = var.volume_type
  availability_zone = var.availability_zone
}

resource "mgc_block_storage_volume_attachment" "osd" {
  count              = 6
  block_storage_id   = mgc_block_storage_volumes.osd[count.index].id
  virtual_machine_id = mgc_virtual_machine_instances.node[floor(count.index / 2)].id
}
