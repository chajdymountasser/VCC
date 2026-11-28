# TP3 – Automatisation avec Ansible

**Formation :** Master Big Data & Cloud Computing (BD2C)  
**Année universitaire :** 2026/2027  
**Établissement :** Faculté des Sciences Aïn Chock – Université Hassan II Casablanca

## 1. Présentation

Ce projet consiste à automatiser le déploiement et la configuration d'une infrastructure multi-serveurs à l'aide d'Ansible.

## 2. Environnement technique

- Ubuntu
- Ansible
- KVM / Libvirt
- YAML
- Jinja2
- Nginx
- PostgreSQL
- MinIO

## 3. Infrastructure

L'infrastructure comprend trois machines virtuelles :

| Machine | Fonction |
|---|---|
| web01 | Serveur Web Nginx |
| db01 | Serveur PostgreSQL |
| s301 | Stockage objet MinIO |

## 4. Organisation du projet

- `inventory/` : inventaire et variables des machines.
- `playbooks/` : playbooks des exercices.
- `roles/` : rôles Ansible réutilisables.
- `templates/` : modèles de configuration Jinja2.
- `site.yml` : playbook principal.
- `ansible.cfg` : configuration Ansible.
- `requirements.yml` : dépendances Ansible.

## 5. Rôles développés

- **common** : configuration commune des serveurs.
- **nginx** : installation et configuration du serveur Web.
- **postgresql** : installation et configuration de la base de données.
- **minio** : installation et configuration du stockage objet compatible S3.

## 6. Déploiement

Vérifier la connectivité :

```bash
ansible all -m ping --ask-vault-pass
cat > README.md <<'EOF'
# TP3 – Automatisation avec Ansible

**Formation :** Master Big Data & Cloud Computing (BD2C)  
**Année universitaire :** 2026/2027  
**Établissement :** Faculté des Sciences Aïn Chock – Université Hassan II Casablanca

## 1. Présentation

Ce projet consiste à automatiser le déploiement et la configuration d'une infrastructure multi-serveurs à l'aide d'Ansible.

## 2. Environnement technique

- Ubuntu
- Ansible
- KVM / Libvirt
- YAML
- Jinja2
- Nginx
- PostgreSQL
- MinIO

## 3. Infrastructure

L'infrastructure comprend trois machines virtuelles :

| Machine | Fonction |
|---|---|
| web01 | Serveur Web Nginx |
| db01 | Serveur PostgreSQL |
| s301 | Stockage objet MinIO |

## 4. Organisation du projet

- `inventory/` : inventaire et variables des machines.
- `playbooks/` : playbooks des exercices.
- `roles/` : rôles Ansible réutilisables.
- `templates/` : modèles de configuration Jinja2.
- `site.yml` : playbook principal.
- `ansible.cfg` : configuration Ansible.
- `requirements.yml` : dépendances Ansible.

## 5. Rôles développés

- **common** : configuration commune des serveurs.
- **nginx** : installation et configuration du serveur Web.
- **postgresql** : installation et configuration de la base de données.
- **minio** : installation et configuration du stockage objet compatible S3.

## 6. Déploiement

Vérifier la connectivité :

```bash
ansible all -m ping --ask-vault-pass




