# Security

This is a developer preview. Do not rely on it to protect sensitive data.

## Reporting a problem

Please report privately: open the repository's **Security** tab and choose **Report a vulnerability**. If that button is not shown, open an issue asking for a private contact and leave the details out of it. Never include real keys, personal files or recordings in a report.

## What the design enforces

- The broker listens on loopback only and requires an authenticated session.
- The interface never receives provider keys or other secrets.
- Hermes runs with its built-in tools switched off; the broker grants each tool.
- Files are read only inside a folder you choose, and written only after you approve.
- Screen capture and microphone use are opt-in, with visible indicators and a global Stop.
- Paid inference is refused.

## Known limits

- Conversation history is stored as plain text in your Windows profile.
- No sandbox exists for project code. Test-driven repair is off unless you set `REPAIR_TESTS_ENABLED=true`, and then it runs that code with your permissions.
- A hostile program already listening on the local model port could imitate the model.
- One local voice environment has unresolved dependency advisories and is disabled by default. See [docs/security](docs/security/QWEN_REMEDIATION.md).

Review records for recent work are in [docs/PHASE7_SECURITY_REVIEW.md](docs/PHASE7_SECURITY_REVIEW.md).
