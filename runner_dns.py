"""Runner-only DNS recovery. No market, screening or calendar changes."""
import ipaddress
import json
import socket
import subprocess
import time

HOSTS = ("www.twse.com.tw", "www.tpex.org.tw", "api.finmindtrade.com")
RESOLVERS = (("cloudflare-dns.com", "1.1.1.1", "/dns-query"),
             ("dns.google", "8.8.8.8", "/resolve"))

def resolve_native(host):
    return sorted({r[4][0] for r in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)})

def parse_answer(payload):
    if payload.get("Status") != 0:
        raise ValueError("DNS response unsuccessful")
    values = []
    for answer in payload.get("Answer", []):
        if answer.get("type") == 1:
            address = ipaddress.IPv4Address(answer["data"])
            if not address.is_global:
                raise ValueError("Non-public DNS answer rejected")
            values.append(str(address))
    if not values:
        raise ValueError("No IPv4 DNS answer")
    return list(dict.fromkeys(values))

def doh(host):
    for server, ip, path in RESOLVERS:
        try:
            # Bootstrap the resolver without depending on the broken system DNS.
            result = subprocess.run(["curl", "--fail", "--silent", "--show-error",
                "--connect-timeout", "10", "--max-time", "20", "--noproxy", "*",
                "--resolve", f"{server}:443:{ip}", "-H", "accept: application/dns-json",
                f"https://{server}{path}?name={host}&type=A"],
                check=True, capture_output=True, text=True)
            return parse_answer(json.loads(result.stdout))
        except (subprocess.SubprocessError, ValueError) as exc:
            print(f"DNS fallback {server}: {type(exc).__name__}", flush=True)
    raise RuntimeError(f"All DNS resolvers failed for {host}")

def main():
    for host in HOSTS:
        for attempt in range(3):
            try:
                addresses = resolve_native(host)
                print(f"System DNS OK: {host}", flush=True)
                break
            except socket.gaierror:
                if attempt < 2:
                    time.sleep(2)
        else:
            addresses = doh(host)
            # Ephemeral GitHub-hosted runner only; certificate and hostname checks remain enabled.
            subprocess.run(["sudo", "tee", "-a", "/etc/hosts"],
                           input="\n" + "\n".join(f"{ip} {host}" for ip in addresses) + "\n",
                           text=True, check=True)
            resolve_native(host)
            print(f"DNS recovered for this runner: {host}", flush=True)

if __name__ == "__main__":
    main()
