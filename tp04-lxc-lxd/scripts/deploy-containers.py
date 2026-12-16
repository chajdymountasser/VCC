#!/usr/bin/env python3
"""Déploie des conteneurs LXD depuis un YAML et génère un inventaire Ansible.

Étapes : lecture (safe_load) -> validation complète -> pour chaque conteneur :
création si absent (init, user-data Cloud-Init, volumes, start) -> attente de
Cloud-Init -> collecte de l'IP -> écriture de l'inventaire Ansible par rôle.

Codes de sortie : 0 succès, 1 échec d'exécution, 2 configuration invalide.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

import yaml
from jinja2 import Environment, FileSystemLoader, StrictUndefined

ROOT = Path(__file__).resolve().parent.parent
POOL = "default"
NAME_RE = re.compile(r"^[a-z][a-z0-9-]{0,30}$")
REQUIRED = ("name", "image", "profile", "role")
ROLE_GROUPS = {
    "nginx": "webservers",
    "postgresql": "dbservers",
    "minio": "objectstorage",
    "base": "baseservers",
}


class DeployError(Exception):
    """Échec d'exécution (commande lxc, délai, Cloud-Init)."""


class ConfigError(DeployError):
    """Configuration invalide : rien n'a été créé."""


def lxc(*args, input_text=None, timeout=None):
    try:
        return subprocess.run(
            ["lxc", *args], input=input_text, text=True,
            check=True, capture_output=True, timeout=timeout,
        )
    except subprocess.CalledProcessError as exc:
        detail = (exc.stderr or exc.stdout or "").strip()
        raise DeployError(f"lxc {' '.join(args)} a échoué : {detail}") from exc
    except subprocess.TimeoutExpired as exc:
        raise DeployError(f"lxc {' '.join(args)} : délai dépassé") from exc


def lxc_json(*args):
    return json.loads(lxc(*args, "--format=json").stdout)


def load_containers(path):
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"lecture de {path} impossible : {exc}") from exc
    if not isinstance(data, dict) or not isinstance(data.get("containers"), list) \
            or not data["containers"]:
        raise ConfigError("le YAML doit contenir une liste 'containers' non vide")
    return data["containers"]


def validate(containers, profiles, volumes):
    errors, seen = [], set()
    for i, c in enumerate(containers, 1):
        if not isinstance(c, dict):
            errors.append(f"entrée #{i} : doit être un dictionnaire")
            continue
        label = c.get("name") if isinstance(c.get("name"), str) else f"#{i}"
        for field in REQUIRED:
            if not isinstance(c.get(field), str) or not c[field].strip():
                errors.append(f"{label} : champ '{field}' manquant ou vide")
        name = c.get("name")
        if isinstance(name, str) and name.strip():
            if not NAME_RE.match(name):
                errors.append(f"{label} : nom invalide (attendu {NAME_RE.pattern})")
            if name in seen:
                errors.append(f"{label} : nom en double")
            seen.add(name)
        profile = c.get("profile")
        if isinstance(profile, str) and profile and profile not in profiles:
            errors.append(f"{label} : profil inconnu '{profile}' (existants : {sorted(profiles)})")
        role = c.get("role")
        if isinstance(role, str) and role and role not in ROLE_GROUPS:
            errors.append(f"{label} : rôle inconnu '{role}' (autorisés : {sorted(ROLE_GROUPS)})")
        vols = c.get("volumes", [])
        if not isinstance(vols, list):
            errors.append(f"{label} : 'volumes' doit être une liste")
            continue
        for v in vols:
            if not isinstance(v, dict) or not v.get("name") or not str(v.get("path", "")).startswith("/"):
                errors.append(f"{label} : volume invalide (attendu name + path absolu) : {v}")
            elif v["name"] not in volumes:
                errors.append(f"{label} : volume '{v['name']}' absent du pool {POOL}")
    return errors


def read_public_key(path):
    try:
        key = Path(path).expanduser().read_text(encoding="utf-8").strip()
    except OSError as exc:
        raise ConfigError(f"clé publique illisible : {exc}") from exc
    if not key.startswith("ssh-"):
        raise ConfigError(f"{path} ne ressemble pas à une clé publique SSH")
    return key


def render_user_data(public_key):
    env = Environment(
        loader=FileSystemLoader(str(ROOT / "cloud-init" / "templates")),
        undefined=StrictUndefined, keep_trailing_newline=True,
    )
    return env.get_template("user-data.yml.j2").render(ssh_public_key=public_key)


def wait_ready(name, timeout=300):
    deadline = time.time() + timeout
    while True:
        try:
            lxc("exec", name, "--", "true", timeout=30)
            break
        except DeployError:
            if time.time() > deadline:
                raise DeployError(f"{name} : instance injoignable après {timeout}s")
            time.sleep(2)
    remaining = max(30, int(deadline - time.time()))
    lxc("exec", name, "--", "cloud-init", "status", "--wait", timeout=remaining)


def global_ipv4(info):
    network = ((info.get("state") or {}).get("network") or {})
    for iface, data in network.items():
        if iface == "lo":
            continue
        for addr in data.get("addresses", []):
            if addr["family"] == "inet" and addr["scope"] == "global":
                return addr["address"]
    return None


def get_ip(name, timeout=120):
    deadline = time.time() + timeout
    while time.time() < deadline:
        for info in lxc_json("list", f"^{name}$"):
            if info["name"] == name and global_ipv4(info):
                return global_ipv4(info)
        time.sleep(2)
    raise DeployError(f"{name} : aucune IPv4 après {timeout}s")


def deploy_one(c, user_data, existing):
    name = c["name"]
    if name in existing:
        status = "exists"
        if existing[name]["status"] != "Running":
            lxc("start", name)
    else:
        status = "created"
        try:
            lxc("init", c["image"], name, "-p", "default", "-p", c["profile"])
            lxc("config", "set", name, "cloud-init.user-data", "-", input_text=user_data)
            for v in c.get("volumes", []):
                lxc("storage", "volume", "attach", POOL, v["name"], name, v["path"])
            lxc("start", name)
        except DeployError:
            subprocess.run(["lxc", "delete", "--force", name], capture_output=True)
            raise
    wait_ready(name)
    return {"name": name, "role": c["role"], "status": status, "ip": get_ip(name)}


def build_inventory(results):
    children = {}
    for r in results:
        group = ROLE_GROUPS[r["role"]]
        children.setdefault(group, {"hosts": {}})["hosts"][r["name"]] = {"ansible_host": r["ip"]}
    return {"all": {"vars": {"ansible_user": "clouduser"}, "children": children}}


def load_catalog(path):
    try:
        data = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConfigError(f"catalogue illisible : {exc}") from exc
    products = data.get("products") if isinstance(data, dict) else None
    if not isinstance(products, dict) or not products:
        raise ConfigError("le catalogue doit contenir une section 'products'")
    return products


def run_ansible(name, inventory, vault_file):
    vault = Path(vault_file).expanduser()
    if not vault.is_file():
        raise DeployError(f"fichier de mot de passe Vault introuvable : {vault}")
    steps = (("configuration", "ansible/site.yml"), ("tests", "tests/test-services.yml"))
    for label, playbook in steps:
        print(f"[{name}] Ansible : {label}...", flush=True)
        proc = subprocess.run(
            ["ansible-playbook", playbook, "-i", str(inventory), "--limit", name,
             "--vault-password-file", str(vault)],
            cwd=ROOT, text=True, capture_output=True,
        )
        log = ROOT / "docs" / f"request-{name}-{label}.log"
        log.write_text(proc.stdout + proc.stderr, encoding="utf-8")
        if proc.returncode != 0:
            raise DeployError(f"Ansible ({label}) a échoué, voir {log}")


def run_request(args):
    try:
        catalog = load_catalog(args.catalog)
        try:
            req = yaml.safe_load(Path(args.request).read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as exc:
            raise ConfigError(f"lecture de {args.request} impossible : {exc}") from exc
        if not isinstance(req, dict):
            raise ConfigError("la demande doit être un dictionnaire YAML")
        errors = []
        extra = sorted(set(req) - {"product", "name", "profile", "image"})
        if extra:
            errors.append(f"champs non autorisés : {extra}")
        product = req.get("product") if isinstance(req.get("product"), str) else ""
        if not product:
            errors.append("champ 'product' manquant ou vide")
        elif product not in catalog:
            errors.append(f"produit inconnu '{product}' (catalogue : {sorted(catalog)})")
        spec = catalog.get(product) or {}
        name = req.get("name") if isinstance(req.get("name"), str) else ""
        container = {
            "name": name, "image": req.get("image"), "profile": req.get("profile"),
            "role": spec.get("role", "base"),
            "volumes": [{"name": f"{name}-{v['suffix']}", "path": v["path"]}
                        for v in spec.get("volumes", [])],
        }
        profiles = {p["name"] for p in lxc_json("profile", "list")}
        volumes = {v["name"] for v in lxc_json("storage", "volume", "list", POOL)
                   if v.get("type") == "custom"}
        wanted = {v["name"] for v in container["volumes"]}
        errors += validate([container], profiles, volumes | wanted)
        if errors:
            raise ConfigError("\n  - ".join(["demande invalide :", *errors]))

        user_data = render_user_data(read_public_key(args.ssh_key))
        for vol in sorted(wanted - volumes):
            lxc("storage", "volume", "create", POOL, vol)
        existing = {i["name"]: i for i in lxc_json("list")}
        result = deploy_one(container, user_data, existing)

        inventory = ROOT / "inventory" / f"{name}.yml"
        inventory.write_text(yaml.safe_dump(build_inventory([result]), sort_keys=False),
                             encoding="utf-8")
        if not args.no_ansible:
            run_ansible(name, inventory, args.vault_password_file)
        report = {"status": "success", "product": product, "name": name,
                  "instance": result["status"], "ip": result["ip"],
                  "ansible": "skipped" if args.no_ansible else "ok",
                  "access": f"ssh clouduser@{result['ip']}"}
        print(json.dumps(report, indent=2, ensure_ascii=False))
        return 0
    except ConfigError as exc:
        print(f"ERREUR : {exc}", file=sys.stderr)
        print(json.dumps({"status": "invalid_request"}, ensure_ascii=False))
        return 2
    except DeployError as exc:
        print(f"ERREUR : {exc}", file=sys.stderr)
        print(json.dumps({"status": "failed"}, ensure_ascii=False))
        return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--config", default=str(ROOT / "config" / "containers.yml"))
    parser.add_argument("--inventory", default=str(ROOT / "inventory" / "hosts.yml"))
    parser.add_argument("--ssh-key", default="~/.ssh/id_ed25519.pub")
    parser.add_argument("--request", help="demande YAML d'un produit du catalogue")
    parser.add_argument("--catalog", default=str(ROOT / "config" / "products.yml"))
    parser.add_argument("--vault-password-file", default="~/.vault_pass")
    parser.add_argument("--no-ansible", action="store_true",
                        help="ne pas lancer Ansible ni les tests")
    args = parser.parse_args()
    if args.request:
        return run_request(args)

    try:
        containers = load_containers(args.config)
        profiles = {p["name"] for p in lxc_json("profile", "list")}
        volumes = {v["name"] for v in lxc_json("storage", "volume", "list", POOL)
                   if v.get("type") == "custom"}
        errors = validate(containers, profiles, volumes)
        if errors:
            raise ConfigError("\n  - ".join(["configuration invalide :", *errors]))
        user_data = render_user_data(read_public_key(args.ssh_key))
        existing = {i["name"]: i for i in lxc_json("list")}
    except ConfigError as exc:
        print(f"ERREUR : {exc}", file=sys.stderr)
        return 2
    except DeployError as exc:
        print(f"ERREUR : {exc}", file=sys.stderr)
        return 1

    results, failures = [], []
    for c in containers:
        try:
            print(f"[{c['name']}] déploiement...", flush=True)
            results.append(deploy_one(c, user_data, existing))
        except DeployError as exc:
            failures.append(c["name"])
            print(f"[{c['name']}] ÉCHEC : {exc}", file=sys.stderr)

    if results:
        inventory = Path(args.inventory)
        inventory.parent.mkdir(parents=True, exist_ok=True)
        inventory.write_text(yaml.safe_dump(build_inventory(results), sort_keys=False),
                             encoding="utf-8")
        print(f"inventaire écrit : {inventory}")

    print(f"\n{'NOM':<12}{'ÉTAT':<10}{'RÔLE':<12}IP")
    for r in results:
        print(f"{r['name']:<12}{r['status']:<10}{r['role']:<12}{r['ip']}")
    if failures:
        print(f"\nÉchecs : {', '.join(failures)}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
