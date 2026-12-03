# Security group do laboratório com as regras padrão desligadas e todas as regras no código (S-29).

data "mgc_network_vpcs" "all" {}

locals {
  # mgc_network_public_ips exige vpc_id. A VPC vem pelo nome (S-60): na T23, o vpc_id do
  # security group padrão veio zerado. one() falha no plan se não houver exatamente uma.
  vpc_id = one([for vpc in data.mgc_network_vpcs.all.items : vpc.id if vpc.name == var.vpc_name])

  # Sem egress para 0.0.0.0/0 a instância não sobe (documentação da Magalu)
  egress_rules = {
    ipv4-tcp  = { ethertype = "IPv4", protocol = "tcp", remote_ip_prefix = "0.0.0.0/0" }
    ipv4-udp  = { ethertype = "IPv4", protocol = "udp", remote_ip_prefix = "0.0.0.0/0" }
    ipv4-icmp = { ethertype = "IPv4", protocol = "icmp", remote_ip_prefix = "0.0.0.0/0" }
    ipv6-tcp  = { ethertype = "IPv6", protocol = "tcp", remote_ip_prefix = "::/0" }
    ipv6-udp  = { ethertype = "IPv6", protocol = "udp", remote_ip_prefix = "::/0" }
  }

  # Portas do Ceph e do cephadm, liberadas só entre os IPs privados dos nós
  ceph_ports = {
    ssh     = { min = 22, max = 22 }
    mon-v2  = { min = 3300, max = 3300 }
    mon-v1  = { min = 6789, max = 6789 }
    daemons = { min = 6800, max = 7300 }
  }
  ceph_internal_rules = {
    for pair in setproduct(range(3), keys(local.ceph_ports)) :
    "node${pair[0] + 1}-${pair[1]}" => { node = pair[0], ports = local.ceph_ports[pair[1]] }
  }
}

resource "mgc_network_security_groups" "lab" {
  name                  = "crush-lab"
  description           = "Laboratorio CRUSH (E4): regras explicitas"
  disable_default_rules = true
}

resource "mgc_network_security_groups_rules" "egress" {
  for_each          = local.egress_rules
  description       = "egress ${each.key}"
  direction         = "egress"
  ethertype         = each.value.ethertype
  protocol          = each.value.protocol
  remote_ip_prefix  = each.value.remote_ip_prefix
  security_group_id = mgc_network_security_groups.lab.id
}

resource "mgc_network_security_groups_rules" "ssh_admin" {
  description       = "SSH so do IP do autor"
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = 22
  port_range_max    = 22
  remote_ip_prefix  = var.admin_cidr
  security_group_id = mgc_network_security_groups.lab.id
}

resource "mgc_network_security_groups_rules" "ceph_internal" {
  for_each          = local.ceph_internal_rules
  description       = "ceph ${each.key}"
  direction         = "ingress"
  ethertype         = "IPv4"
  protocol          = "tcp"
  port_range_min    = each.value.ports.min
  port_range_max    = each.value.ports.max
  remote_ip_prefix  = "${mgc_virtual_machine_instances.node[each.value.node].local_ipv4}/32"
  security_group_id = mgc_network_security_groups.lab.id
}

resource "mgc_network_public_ips" "node" {
  count       = 3
  vpc_id      = local.vpc_id
  description = "crush-ceph-${count.index + 1}"
}

resource "mgc_network_public_ips_attach" "node" {
  count        = 3
  public_ip_id = mgc_network_public_ips.node[count.index].id
  interface_id = one([for ni in mgc_virtual_machine_instances.node[count.index].network_interfaces : ni.id if ni.primary])
}
