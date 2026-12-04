# Reverse-engineering scripts

Tools used once to learn how an app talks to its server. Kept as the record of how
the API notes beside them were obtained; nothing runs them.

| Script | What it does | Runs |
|---|---|---|
| `extract_token.sh` | Pulls the auth token out of a React Native APK's JavaScript bundle, without Frida or an emulator | hand |
| `jp_intercept.js` | A Frida script for Jornada Perfecta's app: bypasses its TLS pinning and logs each HTTP request and response | hand |
