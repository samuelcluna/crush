"""T24: checagens estáticas sobre o texto HCL do cluster do E4 (AC-8.1, AC-8.3, AC-8.4, S-19, S-20, S-29)."""

import re

from crushrepro import config

TF = config.REPO_ROOT / "infra" / "terraform"


def _text() -> str:
    files = ["versions.tf", "providers.tf", "variables.tf", "network.tf", "main.tf", "outputs.tf"]
    missing = [f for f in files if not (TF / f).is_file()]
    assert missing == [], f"arquivos ausentes: {missing}"
    return "\n".join((TF / f).read_text() for f in files)


def _blocks(text: str, kind: str, *labels: str) -> dict[tuple[str, ...], str]:
    """Blocos `kind "a" "b" { ... }` (casamento de chaves); chave = rótulos, valor = corpo."""
    out = {}
    pattern = re.compile(rf'^{kind}((?:\s+"[^"]+")*)\s*\{{', re.M)
    for match in pattern.finditer(text):
        found = tuple(re.findall(r'"([^"]+)"', match.group(1)))
        depth, i = 1, match.end()
        while depth:
            depth += {"{": 1, "}": -1}.get(text[i], 0)
            i += 1
        if found[: len(labels)] == labels:
            out[found] = text[match.end(): i - 1]
    return out


def _resource(text, rtype, name):
    blocks = _blocks(text, "resource", rtype, name)
    assert blocks, f"recurso {rtype}.{name} ausente"
    return next(iter(blocks.values()))


def test_api_key_variable_sensitive_without_default():
    body = _blocks(_text(), "variable", "api_key")[("api_key",)]
    assert re.search(r"sensitive\s*=\s*true", body)
    assert "default" not in body
    for path in TF.rglob("*"):
        if path.is_file() and ".terraform" not in path.parts and path.suffix in {".tf", ".example", ".tfvars"}:
            assert not re.search(r'api_key\s*=\s*"', path.read_text()), path


def test_no_allocate_public_ipv4():
    assert "allocate_public_ipv4" not in _text()


def test_provider_pinned_0_56_0():
    text = _text()
    assert re.search(r'source\s*=\s*"magalucloud/mgc"', text)
    assert re.search(r'version\s*=\s*"=\s*0\.56\.0"', text)
    body = _blocks(text, "provider", "mgc")[("mgc",)]
    assert re.search(r"api_key\s*=\s*var\.api_key", body) and re.search(r"region\s*=\s*var\.region", body)


def test_required_version_at_least_1_11():
    assert re.search(r'required_version\s*=\s*">=\s*1\.11"', _text())


def test_counts_3_nodes_6_volumes_6_attachments_3_ips():
    text = _text()
    expected = {("mgc_virtual_machine_instances", "node"): 3, ("mgc_block_storage_volumes", "osd"): 6,
                ("mgc_block_storage_volume_attachment", "osd"): 6, ("mgc_network_public_ips", "node"): 3,
                ("mgc_network_public_ips_attach", "node"): 3}
    for (rtype, name), count in expected.items():
        assert re.search(rf"\bcount\s*=\s*{count}\b", _resource(text, rtype, name)), (rtype, count)
    attach = _resource(text, "mgc_block_storage_volume_attachment", "osd")
    assert re.search(r"node\[floor\(count\.index\s*/\s*2\)\]\.id", attach)          # 2 volumes por VM
    volumes = _resource(text, "mgc_block_storage_volumes", "osd")
    assert re.search(r"size\s*=\s*var\.volume_size_gb", volumes) and re.search(r"type\s*=\s*var\.volume_type", volumes)


def test_ssh_rule_uses_admin_cidr_variable():
    body = _resource(_text(), "mgc_network_security_groups_rules", "ssh_admin")
    for pattern in (r'direction\s*=\s*"ingress"', r'ethertype\s*=\s*"IPv4"', r'protocol\s*=\s*"tcp"',
                    r"port_range_min\s*=\s*22\b", r"port_range_max\s*=\s*22\b",
                    r"remote_ip_prefix\s*=\s*var\.admin_cidr"):
        assert re.search(pattern, body), pattern
    admin = _blocks(_text(), "variable", "admin_cidr")[("admin_cidr",)]
    assert "default" not in admin


def test_security_group_disables_default_rules():
    body = _resource(_text(), "mgc_network_security_groups", "lab")
    assert re.search(r"disable_default_rules\s*=\s*true", body)


def test_egress_rules_cover_ipv4_and_ipv6():
    text = _text()
    body = _resource(text, "mgc_network_security_groups_rules", "egress")
    assert re.search(r'direction\s*=\s*"egress"', body)
    pairs = set(re.findall(r'ethertype\s*=\s*"(IPv[46])",\s*protocol\s*=\s*"(\w+)",\s*remote_ip_prefix\s*=\s*"([^"]+)"',
                           text))
    assert pairs == {("IPv4", "tcp", "0.0.0.0/0"), ("IPv4", "udp", "0.0.0.0/0"), ("IPv4", "icmp", "0.0.0.0/0"),
                     ("IPv6", "tcp", "::/0"), ("IPv6", "udp", "::/0")}


def test_vms_depend_on_egress_rules():
    body = _resource(_text(), "mgc_virtual_machine_instances", "node")
    assert re.search(r"depends_on\s*=\s*\[[^\]]*mgc_network_security_groups_rules\.egress", body)
    assert re.search(r"creation_security_groups\s*=\s*\[\s*mgc_network_security_groups\.lab\.id\s*\]", body)
    assert re.search(r'name\s*=\s*"crush-ceph-\$\{count\.index \+ 1\}"', body)


def test_ceph_ports_only_from_node_private_ips():
    text = _text()
    body = _resource(text, "mgc_network_security_groups_rules", "ceph_internal")
    assert re.search(r'direction\s*=\s*"ingress"', body)
    assert re.search(r'remote_ip_prefix\s*=\s*"\$\{mgc_virtual_machine_instances\.node\[[^\]]+\]\.local_ipv4\}/32"', body)
    ports = set(re.findall(r"\{\s*min\s*=\s*(\d+),\s*max\s*=\s*(\d+)\s*\}", text))
    assert ports == {("22", "22"), ("3300", "3300"), ("6789", "6789"), ("6800", "7300")}
    # nenhuma regra de entrada aberta para o mundo
    for name, rule in _blocks(text, "resource", "mgc_network_security_groups_rules").items():
        if re.search(r'direction\s*=\s*"ingress"', rule):
            assert "0.0.0.0/0" not in rule and "::/0" not in rule, name


def test_outputs_expose_public_and_private_ips():
    outputs = _blocks(_text(), "output")
    nodes = outputs[("nodes",)]
    for key in ("name", "public_ip", "private_ip"):
        assert re.search(rf"\b{key}\s*=", nodes), key
    assert "mgc_network_public_ips.node" in nodes and "local_ipv4" in nodes
    assert ("volume_ids",) in outputs


def test_tfvars_example_has_no_secret_and_lockfile_versioned():
    example = (TF / "terraform.tfvars.example").read_text()
    assert "api_key" not in example.replace("TF_VAR_api_key", "")
    assert (TF / ".terraform.lock.hcl").is_file()
    assert 'provider "registry.terraform.io/magalucloud/mgc"' in (TF / ".terraform.lock.hcl").read_text()


def test_public_ips_vpc_from_vpcs_data_source_by_name():
    """S-60: o vpc_id do security group padrão vem zerado; a VPC sai de mgc_network_vpcs pelo nome."""
    text = _text()
    assert _blocks(text, "data", "mgc_network_vpcs"), "data source mgc_network_vpcs ausente"
    assert re.search(r'one\(\s*\[\s*for\s+\w+\s+in\s+data\.mgc_network_vpcs\.\w+\.items\s*:\s*\w+\.id\s+if\s+\w+\.name\s*==\s*'
                     r'var\.vpc_name\s*\]\s*\)', text)
    vpc_name = _blocks(text, "variable", "vpc_name")[("vpc_name",)]
    assert re.search(r'default\s*=\s*"vpc_default"', vpc_name)
    ips = _resource(text, "mgc_network_public_ips", "node")
    assert re.search(r"vpc_id\s*=\s*local\.vpc_id", ips)
    # nada do vpc_id do security group padrão, e nenhum id de conta no código
    assert "is_default" not in text and "mgc_network_security_groups\" \"all\"" not in text
    assert not re.search(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", text)


def test_region_and_zone_defaults_are_br_se1():
    """S-69: o E4 roda na br-se1, zona br-se1-a."""
    variables = _blocks(_text(), "variable")
    assert re.search(r'default\s*=\s*"br-se1"', variables[("region",)])
    assert re.search(r'default\s*=\s*"br-se1-a"', variables[("availability_zone",)])
    assert "br-ne1" not in _text()
