# Source/security review — release gates

## Scope and provenance

65 recovered Freddy AI app filenames are retained. The earlier private
dependency-fixed Windows CI build compiled an unsigned installer from
the new NSIS recipe and pinned dependency locks. The build did not
certify installation, native GUI, microphone/speaker, real model inference,
LAN security, hardware, licence compliance or signing.

Public staging replaces the older original artwork files (Freddy.png,
Freddy.ico and cohost_assets.js) with original simple geometric placeholders;
six host names/metadata and the UI configuration remain. Unconfirmed
older artwork and third-party model/media files stay private/out of scope.
The signed updater application remains disabled, and optional unpinned
model downloads and bundled legacy Studio executable launch are now
explicitly blocked. The public tree must be independently rebuilt and
tested. The original private project remains unchanged.

## Findings relevant to signing review

* PC Help: static local diagnostics collect system/device/service
  metadata using a fixed PowerShell command. The action allowlist opens
  specific Windows Settings pages/Task Manager and allows a user-confirmed
  DNS cache flush or a DNS lookup for example.com. No arbitrary
  model-generated shell commands, authentication attacks, active port
  scans, vulnerability scanners or exploitation workflows were found.
  This is source review, not a runtime guarantee.
* SEO Centre: bounded read-only HTML website auditing. It checks public
  DNS resolution and redirects, limits time, data and requests, respects
  crawl policy, excludes account/admin/state-changing routes and does not
  scan ports, passwords or security vulnerabilities. It still makes
  network requests on user instruction.
* Owner tools: deterministic fixed panel/action parser. It can save
  notes/tasks, open tools or prepare approved operations. The source
  does not accept arbitrary shell commands from the model and there is
  no vulnerability-exploitation feature in this reviewed subset.
* Network: Windows desktop loopback only; requests use exact Host and
  token/Origin validation. Opt-in LAN mode requires a private IPv4
  address, TLS and owner password; paired device operations use
  specific bearer credentials. The code retains private network CIDR
  allowlists, not a real home or server address. Credential-at-rest
  hardening, local process threat model and connector authorization
  need further review. No production LAN deployment is recommended.
* Microphone: first-launch native opt-in, saved choice, visible toggle
  and stop on app close; browser mic requires consent/permission.
  Actual OS permission flows and physical capture still need tests.
* Source scan: no confirmed hardcoded private usernames, emails,
  access keys, password tokens or personal IP addresses. Some generic
  public links, private CIDR standards and example mounted paths
  are present. Original embedded artwork is excluded. Runtime data
  stores credentials/history locally; it must never be committed.
* Update trust: old public verifier logic is kept for audit but update
  application refuses every archive in this build; there is no accepted
  signature-bypass path. Only approved future signed installers should
  replace the candidate. Optional companion install is unavailable.
* Optional software and model installer routes are blocked while their
  exact dependencies, enabling permissions and redistribution terms
  are unreviewed. Models are obtained separately by users when legally
  permitted; this repository does not host weights or voice data.

## Third-party review still required

Dependency locks pin 44 runtime packages and two build packages.
Their hashes establish exact downloaded content, not safety or licence
compliance. All dependencies, transitive native binaries and
redistribution obligations must be reviewed. Relevant examples:
pywebview/Proxy-tools, Piper (recent upstream GPL-family terms),
ONNX Runtime, CTranslate2, Vosk, FFmpeg (actual build options and
licensing obligations), PortAudio, Microsoft WebView2 and media/model
engines. Verify each exact release's licence and notices. Proxy-tools
0.1.0 and srt 3.5.3 are the only permitted source-only exceptions;
document their source/licences before binary distribution. The earlier
srt archive SHA-256 and setup script were reviewed; it is MIT upstream.
No application licence applies to these independent components.

## Required before signed binary release

* Verify complete code authorship/permissions and asset provenance.
* Complete full source audit, third-party inventory/SBOM, licence notices
  and required source offers, if applicable.
* Rebuild this exact public source commit using verified tools and locks.
* Test installation and uninstall/reinstall, default/custom folders,
  native WebView2, local model, real mic/speaker/capture, privacy controls,
  GUI, optional disabled states, Windows security protections, signed
  update refusal, preservation of user data and rollback/repair.
* Determine whether the signing provider accepts the exact reviewed
  project and build policy; its approval is not assumed.
* Publish signed binaries only if the user approves after testing.

No signing request or public repository change is part of this review.
