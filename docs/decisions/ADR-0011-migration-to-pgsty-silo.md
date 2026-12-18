# ADR-0011 — Migrate the object storage from pgsty/minio to PGSTY SILO

- **Status:** accepted and implemented (2026-12-16)
- **Partially supersedes:** ADR-0006 (choice of the MinIO community fork)

## Context

The platform used `pgsty/minio:RELEASE.2026-08-04T00-00-00Z`. On 2026-08-06 the project was
renamed **PGSTY SILO** (`pgsty/silo`). The `pgsty/minio` repository no longer receives releases
and does not redirect to the new one, so staying on it meant going without security fixes.

## Prior verification

| Aspect | Finding |
|---|---|
| Licence | AGPL-3.0-or-later, same as MinIO. No CLA; the project commits to not changing it. Internal use without modifications: no new obligations |
| Maintenance | Releases every 1–2 months (at most quarterly), public advisories for every security fix, SPDX SBOM and manifests signed with Sigstore |
| S3 compatibility | The S3 API, SigV4, the `.minio.sys` format, the `MINIO_*` variables, the `/minio/*` paths and the `arn:minio:*` ARNs are kept |
| Relevant changes | Strict JSON decoding of policies; deleting a version requires `s3:DeleteObjectVersion`; `mcli` client (aliased `mc`); native healthcheck `silo healthcheck ready` |
| Volume format | `xl-single`, mounted in place according to the official guide |

## Decision

- Use `pgsty/silo:RELEASE.2026-12-16T00-00-00Z` and `pgsty/mc:RELEASE.2026-12-16T00-00-00Z`,
  pinned by digest.
- Keep the service name (`minio`), the volume, the port and the credentials, so the other
  services are not affected.

## Procedure followed

1. Baseline inventory: buckets, versioning, lock, IAM and the SHA-256 of every object version.
2. Cold backup of the volume.
3. Rehearsal on a copy of the volume in an isolated Compose project:
   - identical inventory;
   - `minio-init` run twice;
   - 20 storage tests passed.
4. Cold backup right before the migration; stop; image change; start.
5. Verification: 78/78 identical objects and 63/63 platform tests passed.

## Consequences

- Continuous security fixes for the storage.
- Rolling back to an older version requires restoring the volume from the backup: SILO may update
  metadata that older versions do not accept.
- Compatibility with the original MinIO is "best effort": every SILO upgrade must be treated as a
  migration (read the release notes, rehearse and back up).
