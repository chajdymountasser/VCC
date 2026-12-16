# Images LXD

| Alias | Base | Contenu | Création |
|---|---|---|---|
| bd2c-ubuntu | ubuntu:24.04 | python3, curl, git, openssh-server | `scripts/create-image.sh` |

Procédure : lancer ct-template, installer les paquets, nettoyer (Cloud-Init,
clés d'hôte SSH, machine-id, historiques, clés SSH, caches, journaux),
arrêter, puis `lxc publish ct-template --alias bd2c-ubuntu`.

Aucun secret n'est présent dans l'image. Test : `lxc launch bd2c-ubuntu NOM`.
Les archives exportées (.tar.gz) ne sont pas versionnées.
