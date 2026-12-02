#!/bin/bash
# The startup script of a GCP box (its startup-script metadata; gcp_api.create_command): Compute Engine runs it as root
# at every boot. Every box script works as root in /root, as on vast.ai, so it puts the public key of the instance's
# spar-root-key metadata alone into /root/.ssh/authorized_keys and lets sshd take root by key. It reads the key from
# the metadata server, never from a file of the image, and writes nothing else.
set -euo pipefail
key=$(curl -fsS -H 'Metadata-Flavor: Google' \
  http://metadata.google.internal/computeMetadata/v1/instance/attributes/spar-root-key)
if ! printf '%s\n' "$key" | grep -Eq '^(ssh-ed25519|ssh-rsa|ecdsa-sha2-nistp[0-9]+) [A-Za-z0-9+/=]+$'; then
  echo "spar-root-key is not one ssh public key: root gets no key" >&2
  exit 1
fi
umask 077
install -d -m 700 /root/.ssh
printf '%s\n' "$key" > /root/.ssh/authorized_keys.new
mv /root/.ssh/authorized_keys.new /root/.ssh/authorized_keys
# Ubuntu's sshd_config includes sshd_config.d/*.conf before its own lines, and sshd keeps the first value it reads
printf 'PermitRootLogin prohibit-password\n' > /etc/ssh/sshd_config.d/00-spar-root.conf
chmod 644 /etc/ssh/sshd_config.d/00-spar-root.conf
systemctl reload ssh 2> /dev/null || systemctl reload sshd 2> /dev/null || true
echo "root's key installed"
