# Phone Keyboard

Type on your phone and have the text appear at the cursor on your Windows PC, in whatever app has focus.

## Why I Built This

I can't type Myanmar font on my PC and I'm slow at typing there, so I built this to use my phone's keyboard to type much faster directly onto my PC—supporting English, Myanmar (Unicode), and Japanese without needing extra keyboard layouts on Windows.

## Requirements

- Windows 10 or 11
- Python 3.10+
- Phone and PC on the same Wi-Fi network

## Setup

1. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
2. Start the server:
   ```powershell
   python server.py
   ```
3. Scan the QR code shown in the terminal with your phone's camera (or open the printed URL).
4. Click into any Windows app (e.g., Notepad or a browser) and type on your phone.

### CLI Options

- `--port <port>`: Change the listening port (default: `8765`).
- `--host-ip <ip>`: Override the detected LAN IP address if a VPN or virtual adapter causes the wrong IP to be printed.

Example:
```powershell
python server.py --port 9000 --host-ip 192.168.1.50
```

## Security

- Use only on trusted Wi-Fi, because HTTP is not encrypted.
- A random token is generated on every server start and required on every API call.

## Known Limits

- Windows blocks input into apps running as administrator unless the server also runs as administrator.
- Apps differ in how Backspace deletes Myanmar combined characters. Use **Send** mode if **Live** mode goes wrong.
- If you click elsewhere on the PC, tap **Clear box** before editing on the phone.
- Allow Python through Windows Firewall on private networks only.

## Running Tests

```powershell
python -m unittest discover -s tests
```
