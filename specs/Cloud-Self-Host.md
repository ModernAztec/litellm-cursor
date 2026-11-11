# Self-Hosted Cloud Storage: Encrypted File Share + Cold Cloud Storage

Research on self-hosted alternatives to Google Drive that support **bring-your-own-key (BYOK) encryption** and storage in **cold cloud tiers** (S3 Glacier, GCS Archive, B2 lifecycle, etc.).

**Last updated:** June 2026. Pricing, product maturity, and E2EE app status change—verify on each project's official docs before committing.

---

## Core Constraint

**“Google Drive–like” and “cold cloud storage” pull in opposite directions.**

| Need | Implication |
|------|-------------|
| Drive-like UX | Fast random access, browsing, mobile sync, sharing |
| Cold storage (Glacier, Archive) | Minutes-to-hours restore, per-GB retrieval fees, minimum storage duration |

Most workable setups use **tiering** (hot cache + cold archive) or treat cold storage as **backup**, not primary sync.

---

## Architecture Patterns

```mermaid
flowchart LR
  subgraph client [Your devices]
    A[Cryptomator / Peergos / E2EE client]
  end
  subgraph selfhosted [Self-hosted layer]
    B[Nextcloud / Seafile / WebDAV / S3 gateway]
  end
  subgraph cloud [Cloud storage]
    C[Hot: S3 Standard / B2]
    D[Cold: Glacier / GCS Archive]
  end
  A -->|ciphertext only| B
  B --> C
  C -->|lifecycle / tiering| D
```

---

## Option 1: Cryptomator or rclone crypt + Any Backend

**Best if:** you want real BYOK (zero-knowledge) and are fine layering tools.

| Piece | Role |
|-------|------|
| [Cryptomator](https://cryptomator.org/) | Client-side encryption vault; syncs ciphertext via WebDAV, desktop sync, etc. |
| [rclone `crypt` remote](https://rclone.org/crypt/) | Same idea, scriptable; can mount as a drive or feed into other services |
| **Backend** | S3, B2, Wasabi, R2, or a self-hosted S3 gateway |

**Cold storage:** point the backend at S3 with a **lifecycle rule** (Standard → Glacier IR / Flexible / Deep Archive), or use **rclone tiering** / **SeaweedFS Cloud Drive** so recently used data stays hot and older blobs move cold.

**Pros:** true E2EE; works with Nextcloud, plain WebDAV, or direct S3; you own the key.

**Cons:** no server-side search/preview of encrypted files; sharing means sharing keys or using Cryptomator’s share feature; cold tier = slow opens and restore costs.

**Example rclone crypt remote:**

```ini
[encrypted-s3]
type = crypt
remote = s3:your-bucket
password = your-encryption-password
```

---

## Option 2: Nextcloud or Seafile (Drive-Like UI) + Client Encryption

**Best if:** you want folders, sharing, mobile apps, and a familiar UI.

### Nextcloud

- **Server-side encryption (SSE):** encrypts at rest on disk/S3, but **the server holds keys** — not true BYOK against a compromised admin. See [Nextcloud SSE docs](https://docs.nextcloud.com/server/stable/admin_manual/configuration_files/encryption_configuration.html).
- **E2EE app:** client-side encryption, but the app is **limited and often criticized** (sharing, web UI, maturity).
- **Practical BYOK pattern:** Nextcloud for UI/sync + **Cryptomator vault inside Nextcloud** (via WebDAV). Server only sees encrypted blobs.

Backends: native **S3 primary storage** or external mount (e.g. rclone → encrypted S3 bucket).

### Seafile

- Fast block-level sync; optional **encrypted libraries** (password per library).
- Encryption is **weaker than Peergos/Cryptomator**: metadata (names, sizes, structure) is often visible to the server; web access to encrypted libs is awkward.
- Good performance; not the strongest zero-knowledge story.

**Cold storage:** same as Option 1 — S3 lifecycle on the bucket Seafile/Nextcloud writes to, or a tiering gateway in front.

---

## Option 3: Peergos (Strongest Zero-Knowledge, Self-Hostable)

**Best if:** privacy is the top priority and you accept fewer “Drive” features.

- **Client-side E2EE** with **metadata protection** (filenames, sizes, sharing graph hidden from server).
- Post-quantum crypto; independently audited.
- Built on **IPFS** — encrypted chunks, capability-based sharing.
- Self-hostable; identity is portable across servers.

Site: [peergos.org](https://peergos.org/)

**Cold storage:** not a natural fit. Peergos is P2P/IPFS-oriented, not “mount S3 Glacier as primary store.” You’d pin/cache locally and optionally replicate ciphertext elsewhere yourself.

**Pros:** only self-hosted option that seriously hides metadata from the operator.

**Cons:** heavier (JVM), smaller ecosystem, weaker office/collab than Nextcloud, not designed for Glacier-style cold tiers.

---

## Option 4: S3-Compatible Gateway with Tiering (Server-Side Encryption)

**Best if:** you control the whole stack and want automatic hot→cold migration, accepting that encryption is **at-rest on the gateway**, not client-side BYOK.

| Project | Notes |
|---------|-------|
| [MinIO](https://min.io/) | Self-hosted S3; lifecycle policies to remote Glacier; SSE-S3/SSE-KMS |
| [SeaweedFS](https://github.com/seaweedfs/seaweedfs) | Filer + S3 API; **Cloud Drive** tiering to S3; AES-256-GCM at rest |
| [VaultS3](https://github.com/eniz1806/VaultS3) | Lightweight S3 server; SSE with static key or Vault KMS; built-in hot/cold tiering |

Pair with **Cryptomator/rclone crypt on clients** if you still want BYOK — gateway then only sees ciphertext.

---

## Option 5: Backup Tools (Encrypted Archive, Not Live Drive)

**Best if:** “store encrypted copies in cold cloud” matters more than instant file browsing.

| Tool | E2EE | Cold storage |
|------|------|--------------|
| [rustic](https://rustic.cli.rs/) (restic fork) | Yes | **Native split repo**: metadata in hot bucket, data packs in cold (Glacier, etc.) + warmup scripts |
| [restic](https://restic.net/) | Yes | Poor fit for Glacier — metadata and data intermixed; restore latency breaks normal use |
| Borg / Kopia | Yes | Usually hot storage; cold possible with care |

rustic cold-storage docs: [rustic.cli.rs/docs/commands/init/cold_storage.html](https://rustic.cli.rs/docs/commands/init/cold_storage.html)

This is ideal for **archives and disaster recovery**, not daily Drive-style sync.

---

## Option 6: Syncthing (+ Optional Cryptomator)

**Best if:** you want device-to-device sync without a central “cloud” server.

- **Syncthing:** P2P, encrypted in transit; **not** encrypted at rest on disk unless you use Cryptomator or filesystem encryption.
- To get **cold cloud**: sync encrypted vault to a VPS or use **rclone bisync** from one node to S3/Glacier.

No web UI or sharing links out of the box; more “sync” than “Drive.”

---

## Cold Storage Backends to Pair With Any Stack

| Provider | Tier | Tradeoff |
|----------|------|----------|
| **AWS S3 Glacier Instant Retrieval** | “Warm cold” | ms retrieval; good for tiered backup |
| **Glacier Flexible / Deep Archive** | True cold | Hours restore; very cheap storage, expensive retrieval |
| **Backblaze B2** + lifecycle | Archive tier | Simple pricing; lifecycle to cold |
| **GCS Coldline / Archive** | Cold | Similar lifecycle model |
| **Cloudflare R2** | Hot-ish | No egress fees; not really “cold” but cheap |
| **Wasabi** | Hot | Flat $/TB; no Glacier-style delay |

---

## Recommended Stacks by Goal

### “Drive-like, my key, data in cheap cold cloud”

```
Cryptomator (BYOK) → Nextcloud or WebDAV → rclone/MinIO → S3 Standard → lifecycle → Glacier
```

Keep a **hot cache** (local NAS or S3 Standard) for files you touch often; let lifecycle push old ciphertext to cold.

### “Maximum privacy, self-hosted”

**Peergos** (self-host), accept IPFS/P2P model and weaker office features.

### “Cheapest long-term encrypted archive”

**rustic** with split hot/cold repos → Glacier Deep Archive. Not a file browser.

### “Fast sync, I trust my server but want encryption at rest in S3”

**Seafile** or **Nextcloud** → S3 backend + server-side encryption or bucket SSE. Add Cryptomator if you don’t trust the server.

---

## Important Caveats

1. **BYOK vs server-side encryption:** only client-side tools (Cryptomator, rclone crypt, Peergos, mature E2EE) keep the server/cloud from reading files. S3 SSE, Nextcloud SSE, and Seafile server encryption protect against disk theft, not a malicious admin.

2. **Sharing + E2EE:** sharing encrypted folders usually means key distribution or a product-specific sharing protocol (Peergos, Cryptomator). Nextcloud E2EE sharing is still painful.

3. **Cold storage UX:** opening a file in Glacier may cost money and take minutes. Design for **write-once, read-rarely** archives, or use **Glacier IR** / hot cache for anything you browse regularly.

4. **Key loss = data loss:** with true BYOK, there is no recovery without your key/password.

---

## Quick Comparison

| Solution | BYOK | Drive-like | Cold cloud | Maturity |
|----------|------|------------|------------|----------|
| Cryptomator + Nextcloud/S3 | ✅ | ✅ | ✅ (via lifecycle) | High |
| Peergos | ✅ | Partial | ❌ (not primary design) | Medium |
| Nextcloud E2EE | ✅ | Partial | ✅ | Low |
| Seafile encrypted libs | Partial | ✅ | ✅ | Medium |
| rustic + Glacier | ✅ | ❌ (backup) | ✅✅ | High |
| SeaweedFS/MinIO + client crypt | ✅* | Via S3 API | ✅ | Medium–High |

\*BYOK only if you add a client encryption layer.

---

## Peergos vs Nextcloud vs Seafile (Feature Matrix)

| Feature | Peergos | Nextcloud | Seafile |
|---------|---------|-----------|---------|
| Encryption model | Client-side E2E, always | Optional E2E | Server-side only (optional encrypted libs) |
| Server sees your data | Never | If E2E disabled | Always (unless encrypted lib mode) |
| Metadata privacy | Yes (hidden) | No | No |
| Decentralized | Yes (IPFS) | No | No |
| Collaborative editing | No | Yes (OnlyOffice/Collabora) | No |
| Mobile sync apps | Limited | Excellent | Good |
| Plugin ecosystem | Minimal | Extensive | Moderate |
| RAM requirement | ~1–2 GB | 2–4 GB | 1–2 GB |

---

## Related Client-Side Encryption Tools

| Tool | Notes |
|------|-------|
| **Cryptomator** | Transparent vault; WebDAV; mobile/desktop clients |
| **rclone crypt** | Scriptable; pairs with any rclone backend |
| **gocryptfs** | FUSE mount; encrypts a directory tree |
| **Cryfs** | Block-based encrypted filesystem; higher overhead for many small files |

Reference: [Solène on cryptomator, gocryptfs, cryfs, and rclone](https://dataswamp.org/~solene/index-full.html) (comparison of client-side encryption approaches).
