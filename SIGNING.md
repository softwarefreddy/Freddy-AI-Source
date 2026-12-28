# Signing and release policy

This repository is for review of the Freddy-owned Windows application
source and installer recipe. It is not a claim of SignPath Foundation
approval or a digitally signed release. The previous proprietary bootstrap
and binary verifier were not recovered and are deliberately not reused.

The candidate is built from an exact source commit, with pinned Python
package versions and SHA-256 hashes, reviewed source-only exceptions, and
a verified official Python/NSIS toolchain. The build and all changes must
be independently reviewable. Preserve a commit ID, build logs, hash
manifest, dependency inventory and final installer checksum. Only submit
the produced artifact through an approved signing process after full
source/third-party licence review and native functional testing.

The legacy signed update verifier is retained in source for transparency,
but applying an update is deliberately refused in this candidate, including
when an archive carries a valid old signature. Do not replace this refusal
with an unsigned or hash-only update. A replacement update mechanism must
authenticate the publisher, validate exact signed manifests and content
hashes, reject rollback, enforce safe filenames and install only after
owner consent. No signing key or old verifier executable is included.

No kernel drivers or security bypasses are in scope. Windows virtual audio
kernel drivers require their own legitimate Microsoft signing and testing
process, separate from desktop installer signing. No certificates, paid
subscriptions or billing changes are part of this source review.

No automatic GitHub publishing or release workflow is included. Publish
installer binaries only after all release gates have passed and the
owner has approved the tested artifact.
