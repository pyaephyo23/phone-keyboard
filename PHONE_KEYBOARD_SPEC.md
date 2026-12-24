# Phone Keyboard: build specification

## Instructions for the AI agent
- Build the project described here, one milestone at a time (see Milestones).
- After each milestone, stop, tell me how to test it, and wait for my reply.
- Do not add frameworks, cloud services, accounts or a database.
- If something here is unclear or impossible, ask me. Do not guess.

## Goal
I type on my phone, and the text appears at the cursor on my Windows PC, in whatever app has focus.

## Scope
- PC: Windows 10 or 11
- Phone: any modern mobile browser, no app install
- Network: same Wi-Fi only
- Languages: English, Myanmar (Unicode, not Zawgyi), Japanese
- Extras: QR code to connect, Enter and arrow key buttons

## Tech stack
- Python 3.10+
- `http.server.ThreadingHTTPServer` (standard library)
- `pynput` for keystrokes
- `qrcode[pil]` for the QR code
- Plain HTML, CSS and JavaScript, with no build step and no CDN

## File structure
```
phone-keyboard/
  server.py          # HTTP server, token, startup
  typer.py           # all keyboard injection
  static/index.html
  static/app.js
  static/style.css
  tests/test_server.py
  requirements.txt
  README.md
```

## Server
1. Listen on port 8765. Allow changing it with `--port`.
2. On each start, create a random token with `secrets.token_urlsafe(16)`.
3. Find the PC's LAN IP. Allow overriding it with `--host-ip`, because VPN or virtual adapters can give the wrong one.
4. Print the URL `http://<ip>:<port>/?token=<token>` and show it as a QR code in the terminal. Set stdout to UTF-8 first. If the terminal cannot draw it, open the QR as an image.
5. Serve only the three static files by exact name. Never build a file path from user input.

### API
All API calls are `POST`, JSON, with the header `X-Token`.

| Path | Body | Action |
|---|---|---|
| `/api/type` | `{"client": "abc", "seq": 1, "back": 0, "text": "hello"}` | Press Backspace `back` times, then type `text` |
| `/api/key` | `{"client": "abc", "seq": 2, "key": "enter"}` | Press one key |

- Allowed keys: `enter`, `backspace`, `tab`, `left`, `right`, `up`, `down`.
- Success: `204`. Wrong token: `403`. Invalid body: `400`. Body over 16 KB: `413`.
- `back` must be an integer from 0 to 2000.
- `client` is a random ID made on page load. If `seq` was already handled for that client, return `204` without typing again. This stops retries from typing twice.
- Use one lock so keystrokes from different requests never mix.
- Never log or save the typed text.

## Typing on Windows
- Use `pynput.keyboard.Controller().type(text)`, which sends Unicode characters, so the PC does not need a Myanmar or Japanese keyboard layout.
- Do not use the clipboard, so my copied content is not overwritten.
- `\n` must press Enter.

## Phone page

### Layout
- Top: connection status
- Middle: mode switch (Live / Send), then a large text box
- Bottom: buttons for left, up, down, right, Backspace, Enter, and "Clear box"
- Buttons are at least 48px tall, and tapping one must not close the phone keyboard
- Light and dark mode
- The page must stay usable when the phone keyboard is open

### Live mode (default)
- Keep `sent`, the text already typed on the PC.
- On each change, compare the box with `sent`, find the common start (by code point, using `Array.from`), then send the number of characters to delete and the new text.
- Only one request in flight at a time. Keep the order of all text and key actions.
- While composing Japanese (composition text contains hiragana or katakana), wait for `compositionend`. Do not wait for English composition, because many Android keyboards compose every word.

### Send mode
- Nothing is sent while typing. A "Send" button types the whole box, then clears it.
- This is the fallback for Myanmar text if Live mode deletes the wrong amount.

### Key buttons
- Before pressing a key, finish sending pending text.
- After Enter or an arrow, clear the box and reset `sent`, because the PC cursor has moved.
- The Backspace button: if the box has text, delete from the box (Live mode then mirrors it). If it is empty, send the `backspace` key.
- "Clear box" clears only the phone, not the PC.

### Errors
- On network failure, keep the unsent action, retry every 2 seconds with the same `seq`, and show "Not connected. Check the PC app."
- On `403`, stop retrying and show "Scan the new QR code on your PC."

## Security
- Token is required on every API call.
- The page reads the token from the URL and sends it in `X-Token`.
- README must say: use only on trusted Wi-Fi, because HTTP is not encrypted.

## Known limits (put these in README)
- Windows blocks input into apps running as administrator unless the server also runs as administrator.
- Apps differ in how Backspace deletes Myanmar combined characters. Use Send mode if Live mode goes wrong.
- If you click elsewhere on the PC, tap "Clear box" before editing on the phone.
- Allow Python through Windows Firewall on private networks only.

## Milestones
1. Server, token, and typing English in Live mode.
2. QR code and `--host-ip`, `--port`.
3. Key buttons, retries and `seq` handling.
4. Myanmar and Japanese support, and Send mode.
5. Tests (mock the keyboard) and README with setup steps.

## Done when
- [ ] Scanning the QR code opens the page and shows "Connected"
- [ ] English typing and deleting appear correctly in Notepad
- [ ] `မင်္ဂလာပါ` appears correctly in Notepad and in a browser
- [ ] `こんにちは` and `日本語` appear correctly
- [ ] Enter and arrow buttons work
- [ ] Turning Wi-Fi off and on loses no text and repeats none
- [ ] A request with a wrong token types nothing
- [ ] All tests pass
