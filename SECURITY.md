# Security policy

Please report a security problem privately through
[GitHub's private vulnerability reporting](https://github.com/Uno-Takashi/MiraBox-Claude-Monitor-Plugin/security/advisories/new)
instead of a public issue. Expect a first answer within a week. Claude Monitor is unofficial and not affiliated with
or endorsed by Anthropic: report problems in Claude Code itself to Anthropic.

The plugin runs locally, opens no network ports (it connects only to MiraBox Stream Dock's local WebSocket) and
makes no network requests. It reads only its own local inbox folder, where the status line bridge saves Claude
Code's status line input and the companion Claude Code mod writes plan usage and session state; neither reads
prompts, messages or project files, and nothing here reads Claude's sign-in or the macOS Keychain. The command line changes Claude Code's `settings.json` only when
you run `claude-monitor bridge install` or `uninstall` and agree to the change it shows, after a backup. Release
builds are made by GitHub Actions from tagged commits; each release lists the SHA-256 of its files and carries
build provenance attestations.
