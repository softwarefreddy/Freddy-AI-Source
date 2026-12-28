# Privacy and deployment boundaries

Freddy AI is designed for a single owner on a trusted computer. A native
Windows session uses a loopback-only web server and a separate local Ollama
process. Local chat history, workspaces, preferences, application logs,
media, paired-device metadata and any user-entered service credentials
are written under the installation's data directory. Do not share this
directory or upload it to source control. The local process is not an
isolation boundary against other programs running as the same Windows user.

The microphone is opt-in at first launch; the saved preference controls
wake-word processing while Freddy is running, including when minimized.
It can be disabled in the UI and capture stops when the desktop closes.
Microphone and speaker support require compatible local assets and physical
testing. No media or voice fallback that silently records or uploads is
provided by this source bundle.

Optional services (e.g., YouTube search, live-stream connectors, Alexa,
the read-only website audit, model downloads and user-selected web links)
may transmit information to their respective providers when explicitly used.
Local-only mode does not imply that every optional feature is offline.
Do not enable optional connectors without understanding their scope.

The recovered server also has an opt-in LAN mode requiring a private IPv4
address, TLS certificate/key, a 12+ character password, exact Host validation,
Origin validation and a random request token. Passwords/credentials are
stored in owner data, and their storage and LAN authentication require a full
security review. **Do not deploy this review candidate over a LAN or expose it
to the internet.** Existing credential storage is not production hardened.
The Windows desktop defaults to loopback; no firewall or OS security
settings are automatically changed.
