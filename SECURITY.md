# Security and known limitations

- The local app uses scrypt password hashes, expiring random session tokens stored as digests, HTTP-only SameSite cookies and same-origin request checks. Set the Secure cookie flag behind HTTPS. Registration has no email verification or account recovery.
- Account-owned queries scope all book, item, attachment and task operations. A composite foreign key prevents cross-account filing. Deleting an account cascades across active rows. SQLite data, local copies and backups need filesystem access controls and a retention policy.
- Metadata fetching is disabled by default. Where enabled, it attempts public HTTPS on port 443, validates every resolved address, pins the connection to a validated IP, retains TLS hostname verification and rejects redirects. It checks robots policy and caps response size. Website images are fetched only from the page origin and verified for length and file signature. YouTube embeds use their fixed public hosts. A single worker polls the persistent queue. Production needs network-level egress rules, provider-specific policy review and distributed request quotas.
- Uploaded photos are size- and signature-checked, stored privately and served as images with MIME sniffing disabled. Full image decoding, pixel limits, re-encoding and malware scanning remain production work. Add a request body cap at the ingress before exposing a hosted service.
- Saved HTML is never rendered as markup. The frontend escapes saved text and uses a same-origin content security policy. The local excerpt engine executes no instructions from retrieved text. Optional models get bounded untrusted evidence, no tools, and server-validated citation IDs. Citation validation limits referenced IDs but does not prove every generated claim. Results and embeddings are cached per account.
- Per-process IP rate limits protect registration, login, capture and excerpt search. Hosted deployment needs trusted proxy configuration, persistent limits, abuse monitoring and demo account expiry. Demo users have separate accounts and inaccessible random credentials after sign-out.
- The optional Supabase runtime was verified on a disposable project. The release image defaults to SQLite, limits Host to loopback names, and ignores forwarded headers. Configure an exact host allowlist, TLS and Secure cookies on staging. Enable forwarded headers only for the known reverse proxy. Keep ingress body limits and network egress restrictions at the staging boundary.
- Platform imports transmit one-time user tokens only to fixed publisher endpoints over TLS. Keep import traffic off untrusted logging proxies. Hosted model settings are operator controlled and gated by explicit approval. SQLite and the worker are currently intended for a single application process.

## Release image advisory triage

The first release run retained counts and advisory IDs. It did not retain raw Trivy package rows. Matching the 15 IDs to Debian's advisory data and the scanned linux/amd64 Python base image's `dpkg` inventory reproduced all 56 high-severity package/advisory rows. The base index digest was `sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016`. All 56 rows map to Debian packages inherited from the runtime base. The Python dependency installation and frontend build contributed no matches to this set. [Actions run](https://github.com/Luvish6/CLEO-Notes/actions/runs/48534952295) · [Debian Security Tracker](https://security-tracker.debian.org/tracker/)

| Advisory | Inherited Debian binaries | Installed version | Trixie security fix | Rows |
| --- | --- | --- | --- | ---: |
| [CVE-2025-69720](https://security-tracker.debian.org/tracker/CVE-2025-69720) | `libncursesw6`, `libtinfo6`, `ncurses-base`, `ncurses-bin` | `6.5+20250216-2` | Unavailable | 4 |
| [CVE-2026-107494](https://security-tracker.debian.org/tracker/CVE-2026-107494) | `libssl3t64`, `openssl`, `openssl-provider-legacy` | `3.5.9-1~deb13u1` | `3.5.10-1~deb13u1` | 3 |
| [CVE-2026-119373](https://security-tracker.debian.org/tracker/CVE-2026-119373) | `libsqlite3-0` | `3.46.1-7+deb13u2` | Unavailable | 1 |
| [CVE-2026-119374](https://security-tracker.debian.org/tracker/CVE-2026-119374) | `libsqlite3-0` | `3.46.1-7+deb13u2` | Unavailable | 1 |
| [CVE-2026-119379](https://security-tracker.debian.org/tracker/CVE-2026-119379) | `libsqlite3-0` | `3.46.1-7+deb13u2` | Unavailable | 1 |
| [CVE-2026-124709](https://security-tracker.debian.org/tracker/CVE-2026-124709) | `libssl3t64`, `openssl`, `openssl-provider-legacy` | `3.5.9-1~deb13u1` | `3.5.10-1~deb13u1` | 3 |
| [CVE-2026-124851](https://security-tracker.debian.org/tracker/CVE-2026-124851) | `libzstd1` | `1.5.7+dfsg-1` | `1.5.7+dfsg-1+deb13u1` | 1 |
| [CVE-2026-136270](https://security-tracker.debian.org/tracker/CVE-2026-136270) | `libc-bin`, `libc6` | `2.41-12+deb13u5` | `2.41-12+deb13u6` | 2 |
| [CVE-2026-16742](https://security-tracker.debian.org/tracker/CVE-2026-16742) | `libsystemd0`, `libudev1` | `257.13-1~deb13u1` | Unavailable | 2 |
| [CVE-2026-54369](https://security-tracker.debian.org/tracker/CVE-2026-54369) | `libacl1` | `2.3.2-2+b1` | Unavailable | 1 |
| [CVE-2026-76642](https://security-tracker.debian.org/tracker/CVE-2026-76642) | util-linux group below | Group versions below | Unavailable | 9 |
| [CVE-2026-78408](https://security-tracker.debian.org/tracker/CVE-2026-78408) | util-linux group below | Group versions below | Unavailable | 9 |
| [CVE-2026-78409](https://security-tracker.debian.org/tracker/CVE-2026-78409) | util-linux group below | Group versions below | Unavailable | 9 |
| [CVE-2026-78410](https://security-tracker.debian.org/tracker/CVE-2026-78410) | util-linux group below | Group versions below | Unavailable | 9 |
| [CVE-2026-9538](https://security-tracker.debian.org/tracker/CVE-2026-9538) | `perl-base` | `5.40.1-6+deb13u1` | Unavailable | 1 |

Each util-linux advisory matched these nine binaries:

| Binaries | Installed version |
| --- | --- |
| `bsdutils` | `1:2.41.5-0+deb13u1` |
| `login` | `1:4.16.0-2+really2.41.5-0+deb13u1` |
| `libblkid1`, `liblastlog2-2`, `libmount1`, `libsmartcols1`, `libuuid1`, `mount`, `util-linux` | `2.41.5-0+deb13u1` |

The Dockerfile selects supported Debian Trixie explicitly and upgrades six binaries to the verified security minimums. The packages cover nine historical findings. It purges the unneeded `mount` executable package, which had no installed reverse dependencies and accounted for four more rows. Essential packages and required libraries remain. The candidate therefore targets 13 of the historical rows. The other 43 had no Trixie fix at triage time. These are projections until the new image is built and rescanned. [Debian Trixie support](https://www.debian.org/releases/trixie/)

The hardened image scan confirmed that all 13 targeted rows disappeared. The 43 remaining high findings are Debian OS packages across 11 advisories. Trivy marked 42 rows affected and one fix deferred, with no fixed Trixie versions reported. The scan found zero new high or critical advisory/package pairs and zero credential matches. The CI security gate failed as designed. [Hardened run](https://github.com/Luvish6/CLEO-Notes/actions/runs/48539299810) · [Raw report artifact](https://github.com/Luvish6/CLEO-Notes/actions/runs/48539299810/artifacts/16402277736)

The unresolved SQLite reports concern FTS5 and changeset APIs absent from the application workflows. SQLite 3.54.0 is the upstream fixed release. The image runs FastAPI as UID 10001 and has no application paths invoking the affected terminal, mount, namespace, ACL or Perl archive utilities. The systemd advisory concerns `systemd-homed`, which the inherited package inventory lacks. Local privileges or container misconfiguration can change exposure to inherited system utilities. The open reports still block the image audit. No advisories are suppressed.

### Supported alternatives and exposure

- Official `python:3.12-slim-bookworm` remains a glibc-based candidate. Debian marks the four historical util-linux advisories as not affecting Bookworm. Its SQLite, ncurses, systemd, ACL and Perl reports were still open at review, and Bookworm receives LTS through June 2028. Its exact package footprint and scan need verification. [Debian Bookworm LTS](https://www.debian.org/News/2026/20260712) · [Debian util-linux advisory](https://security-tracker.debian.org/tracker/CVE-2026-78410)
- Official `python:3.12-alpine3.25` is another candidate. The Alpine 3.25 amd64 repository lists SQLite `3.54.1-r0` and util-linux `2.42.4-r3`. It uses musl, and the tested Pillow and psycopg-binary versions publish CPython 3.12 x86-64 musllinux wheels. Check the packages actually copied into the image and repeat PDF, PostgreSQL TLS, private Storage, SQLite backup and browser workflows before switching. No alternative image was built in this run. [Alpine support](https://www.alpinelinux.org/releases/) · [Pillow wheels](https://pypi.org/project/pillow/13.0.0/#files) · [psycopg wheels](https://pypi.org/project/psycopg-binary/3.3.10/#files)
- Keep production gated on the image scan. In isolated staging, test `--security-opt no-new-privileges=true`, dropped capabilities and a read-only root with explicit writable SQLite and temporary paths. Keep the container unprivileged and avoid host devices or the Docker socket. Accept only trusted SQLite backups and maintain the existing restriction on accepting SQLite files, FTS operations and changesets from requests. Containment reduces local privilege exposure while package fixes are evaluated. [Docker runtime controls](https://docs.docker.com/reference/cli/docker/container/run/)
