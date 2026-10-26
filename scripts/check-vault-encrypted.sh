#!/usr/bin/env bash
# Fails if any of the given files are not encrypted with Ansible Vault.
# Only reads the header of each file, used by the pre-commit hooks in `.pre-commit-config.yaml` and `Configuration/.pre-commit-config.yaml`
status=0
for file in "$@"; do
  if [ "$(head -c 14 "$file")" != '$ANSIBLE_VAULT' ]; then
    echo "Not encrypted with Ansible Vault: $file (encrypt it with: ansible-vault encrypt \"$file\")" >&2
    status=1
  fi
done
exit $status
