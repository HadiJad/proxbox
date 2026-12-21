cd ~/proxbox
./install.sh              # normal install (downloads free sources)
./install.sh --offline    # no internet: uses seeds/providers + existing ./venv

# after install (from any directory):
proxychains4 -f runtime/proxychains/task1-eu.conf curl https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl https://api.ipify.org
proxbox configs      # every config + current node + latency (ms)
proxbox protocols    # per-protocol nodes + fastest ms (Reality included)
proxbox layers       # Tor / DNS tunnel / V2Ray status
proxbox discover --apply   # free Shadowsocks / V2Ray servers (<=650ms)
./proxbox-cli setup --offline   # rebuild runtime/ without network
./update.sh          # update ProxBox itself (settings are preserved)
