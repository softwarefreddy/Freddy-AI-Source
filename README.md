# Freddy AI

Freddy AI is an independently developed, local-first voice assistant and
creative dashboard from British Columbia, Canada. The project is intended
to let people work with their own AI models, voice input, saved work,
creative tools and customizable livestream co-hosts.

## Source review candidate — not a public installer release

This tree contains the recovered Freddy AI application source and a new
Windows installer recipe. It is not the original proprietary bootstrap:
its source was unavailable and no legacy executable is reused. The source
candidate is deliberately separate from existing stable downloads.
A preceding private dependency-fixed build completed on a Windows CI
runner, but this public-source tree contains additional review changes
and has not itself passed Windows CI or physical device testing.

Core UI, local chat, workspace and co-host configuration source is
retained. This review uses simple geometric placeholder images instead of
unverified older artwork. An approved model and voice assets are required
for actual offline AI and speech; no model files are distributed in this
repository. Some optional tools are deliberately unavailable: the
Kokoro/Alexa/Song Studio install paths, the unpinned model bootstrap,
bundled Stream Studio execution and legacy update application fail closed.
Additional media stacks are not included. Native GUI, voice, overlays and
hardware compatibility are not certified. This is not the combined
Freddy AI + Stream Studio installer.

## Developer build (Windows 10/11 x64)

1. Use an isolated Windows x64 build host, a clean checkout of this
   source commit, official CPython **3.12.10 x64** with Python Launcher
   and official **NSIS 3.10**. Verify both toolchain sources, publisher
   signatures/checksums and record hashes before proceeding. Do not
   substitute untrusted or differently versioned files.
2. Install official Microsoft Edge WebView2 Runtime and official Ollama
   on the separate test machine. There is no automatic vendor installer
   download or unsigned driver installation.
3. In this repository root, run PowerShell:

   ```powershell
   .\build.ps1 -Python 'C:\Path\To\Python312\python.exe' -MakeNsis 'C:\Path\To\NSIS\makensis.exe'
   ```

   The build uses the checked-in SHA-256-pinned Python runtime and build
   dependency locks, allows only the two locked source-only distributions
   proxy-tools 0.1.0 and srt 3.5.3, and fails on missing/mismatched hashes.
   It downloads a fresh offline wheelhouse and emits
   `dist/Freddy AI Source Candidate.exe` plus a SHA-256 in the console.
   No signature or official release is produced. Toolchain executable
   hashes and source commit must be recorded for a reproducible audit;
   a bit-identical artifact has not been established.
4. Install the unsigned test candidate in a clean, local Windows test
   environment, using an empty custom folder. The Python runtime
   dependencies are installed from the bundled offline wheelhouse. If
   the trusted user-installed Ollama executable is not on PATH, set its
   verified full path in the new install's `ollama-path.txt`; Freddy uses
   its local data directory for models. Run the Start menu shortcut.
5. After testing, use the included uninstall option; user data is
   deliberately retained. Repair, rollback and silent custom-path
   behavior are not release-qualified. Do not overwrite the current
   working public installer.

Do not expose the review candidate's web service to a LAN or the Internet.
See [Privacy](PRIVACY.md), [Security review](SECURITY-REVIEW.md) and
[Signing policy](SIGNING.md) for what is known, what is disabled, and the
remaining review gates. Source-only departures and the earlier CI build
are described in the review. The MIT licence applies only to Freddy-owned
source and new project materials; all third-party components retain
their licence terms as described in [NOTICE](NOTICE).

Community support: https://ko-fi.com/freddyai
