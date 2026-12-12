# Screenshot tool

Looks at the real running app in a real (headless) browser, because unit tests cannot tell you whether a screen looks right.
Built from the official Node image plus Alpine's own `chromium` package; nothing is installed on the host.

```bash
docker build -t mailroom-shots tools/screenshots
# two throwaway accounts: a normal one and one with a temporary password (delete them afterwards)
docker compose exec -T api python -m mailroom create-admin shotsok            # prompts for a password
docker compose exec -T api python -m mailroom create-admin shotstemp --temporary   # prints a one-time password
docker run --rm --network mailroom_default -v "$PWD/shots:/out" -e BASE=http://api:8000 \
  -e USER_OK=shotsok -e PASS_OK=... -e USER_TEMP=shotstemp -e PASS_TEMP=... mailroom-shots
```
It writes numbered PNGs (phone, desktop, dark mode) and prints console errors, failed requests and Content-Security-Policy
violations it saw. A clean run prints "No console errors, failed requests or CSP violations."

## Design review shots

`design.mjs` logs in as the demo account (see `tools/demo/`) and saves the main screens on a phone and a desktop, in light and
dark, for reviewing the design and for the README:

```bash
docker run --rm --network mailroom_default -v /tmp/shots:/out -v "$PWD/tools/screenshots:/shots/scripts" \
  -e BASE=http://api:8000 -e USER=demo -e PASS=... -e SET=phone-light,desktop-light mailroom-shots node /shots/scripts/design.mjs
```
