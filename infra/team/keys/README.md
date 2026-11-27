# Team SSH public keys

One file per teammate: `<macos-username>.pub`, containing their **public** key (one line).
The file name becomes their account name on the host laptop, so use lowercase letters only (e.g. `alice.pub`).

Get your key with `infra/client/setup-teammate.sh <username>`; it prints the line to put here.

Only **public** keys (`.pub`) go here. Never commit a private key.
