# Exercice 04 : Réseau des conteneurs

## Configuration du bridge

- `lxdbr0` : bridge géré, `10.10.10.1/24`, `ipv4.nat: "true"`, IPv6 désactivé.
- LXD fournit DHCP, DNS (dnsmasq) et NAT sur ce réseau.

## 4.1 Paramètres de ct01

| Élément | Valeur |
|---|---|
| IP / préfixe | 10.10.10.228/24 (dynamique, DHCP) |
| Passerelle | 10.10.10.1 |
| Routes | default via 10.10.10.1 ; 10.10.10.0/24 dev eth0 |
| DNS | 127.0.0.53 (systemd-resolved), search lxd |
| Résolution | `getent hosts ubuntu.com` : adresses IPv6 renvoyées ; ping : 185.125.190.20 |

ct02 : 10.10.10.71/24.

## 4.2 Tests de connectivité

| Test | Résultat |
|---|---|
| ct01 -> ct02 (10.10.10.71) | 3/3, 0 % perte, TTL 64 |
| ct02 -> ct01 (10.10.10.228) | 3/3, 0 % perte, TTL 64 |
| ct01 -> passerelle (10.10.10.1) | 3/3, 0 % perte |
| ct01 -> 8.8.8.8 | 3/3, 0 % perte, TTL 127 |
| ct01 -> ubuntu.com | résolu (185.125.190.20), 3/3, 0 % perte |

Diagnostic : on teste dans l'ordre voisin, passerelle, Internet par IP, puis
par nom. Si `8.8.8.8` répond mais pas `ubuntu.com`, la panne est DNS. Si
`8.8.8.8` échoue, la panne est une route ou le NAT.

## 4.3 Chemin des paquets

```
conteneur (eth0, 10.10.10.228)
   |  paire veth
   v
bridge lxdbr0 (10.10.10.1)  <- DHCP, DNS (dnsmasq), passerelle
   |
   v
hôte : routage + NAT (nftables, chaîne pstrt.lxdbr0)
   |  masquerade : source 10.10.10.x -> IP de l'hôte (192.168.112.181)
   v
ens33 -> réseau VMware (192.168.112.2) -> Internet
```

Règle NAT relevée :

```
chain pstrt.lxdbr0 {
    type nat hook postrouting priority srcnat; policy accept;
    ip saddr 10.10.10.0/24 ip daddr != 10.10.10.0/24 oifname != "lxdbr0" masquerade
}
```

Rôle du NAT : les adresses 10.10.10.x sont privées. Le masquerade remplace
l'adresse source par celle de l'hôte et mémorise la correspondance pour
renvoyer les réponses au bon conteneur. Sans NAT, aucune réponse ne
reviendrait.

Les échanges entre conteneurs ne passent que par le bridge (TTL 64, pas de
NAT). La règle 192.168.122.0/24 visible dans nft appartient à libvirt (virbr0).

## Sorties brutes

Voir les commandes : `lxc network show lxdbr0`, `lxc exec ct01 -- ip addr show eth0`,
`ip route`, `ping`, `sudo nft list ruleset`.
