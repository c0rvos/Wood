# Computer control

Install the dependencies in `requirements.txt` with the project’s Python 3.14 environment and restart WOOD. On Windows, **Tools → Computer control** and the WOOD helper’s right-click menu open the same panel. Enabling the helper is optional.

## Pair a media remote

1. Connect both devices to the same trusted private network. Open **Remote** on the PC and select its Wi-Fi or Ethernet IPv4 address.
2. Choose **Start pairing**. Scan the QR code with your phone or type the displayed HTTPS address into its browser. If the address is unreachable, check the selected network, guest Wi-Fi isolation and your firewall. Keep the main WOOD servers on loopback. If the browser warns about the self-signed certificate, compare its SHA-256 fingerprint with the fingerprint shown on the PC before continuing; do not continue if they differ.
3. Tap **Request pairing** on the other device. Enter its six-digit code on the PC and choose **Approve pairing**. Stop the session if you see an unexpected device.
4. Request play/pause, mute/unmute, volume up or volume down. Choose **Allow once** or **Decline** on the PC. Requests expire after 30 seconds. Only one can wait at a time.
5. Choose **Stop** on the PC, **Disconnect** on the phone or leave the Remote tab. A lost PC connection expires within 20 seconds. Pairing expires after two minutes or three incorrect codes. A paired session lasts at most 15 minutes. Pair again after a disconnect or reload.

The temporary page uses **HTTPS only**, with a short-lived self-signed certificate and a SHA-256 fingerprint displayed on the PC and phone page. There is no plaintext HTTP fallback. The certificate warning is expected until the fingerprint is compared; never disable certificate verification permanently. Only use this on a network you trust. Never forward the port to the internet. No firewall rules are changed automatically.

The temporary listener binds a single private IPv4 address and random port. It serves a fixed page and accepts only pairing, session and media requests. It checks the host, request origin, peer address and session token. The code and token live in memory. The PC approval references one pending request ID; the backend consumes that request before sending the Windows media command. The phone never receives the WOOD API token, Supabase session, screen, file contents or chat history.

## Local controls

- **Desktop:** Windows app shortcuts in Advanced settings control the launcher and window list. Launching or changing a window asks for confirmation. WOOD checks the process and window handle again before changing the window. The list displays app names and window numbers, omitting document titles. Local media buttons send a Windows media command directly. The active media player determines the effect.
- **Screen:** browser screen selection uses a single video frame with audio disabled. The stream stops after capture. If the picker is unavailable, choose a PNG or JPEG up to 12 MB. WOOD scales the preview to at most 2,560 pixels on the longer edge. **Analyze locally** sends the preview to the loopback API. Windows OCR uses installed languages. The response includes up to 8,000 text characters, image dimensions and a palette. No screenshot is written to disk by WOOD. Check recognition accuracy and remove sensitive details before inserting text.
- **Files:** `.wood/files-local/` or `.wood/files-<owner UUID>/` holds unencrypted UTF-8 `.txt`, `.md`, `.json` and `.csv` files up to 128 KiB. Archive moves a file into `Archive/`. Keep separate backups. The workspace accepts single file names, blocks links and reserved names, checks versions before changes and refuses to overwrite a copy or rename destination. Save edits before copying or renaming. Credential detection is best effort.
- **Browser:** install Edge or Chrome. Playwright opens a separate visible session with a fresh profile and downloads disabled. Searches and navigation contact the selected public documentation site. Only HTTPS GET requests on the supported hosts are allowed by the automation layer. WOOD presents up to 25 links and the first 6,000 characters of page text. **Read** refreshes the extracted text. **End**, leaving the Browser tab or five minutes of inactivity closes the session. Avoid entering personal information in this temporary browser.

Computer controls are separate from the AI tool list. A model reply or website cannot approve a request. Text enters a chat only through **Insert into draft** and your normal send action. Local inference and chat storage are separate choices; cloud history sync can include text you send.

## Owner API

The existing authenticated loopback bridge exposes the following routes under `/api/v1/computer`. These routes are unavailable on the temporary phone listener.

| Route | Methods | Purpose |
| --- | --- | --- |
| `/windows` | GET, POST | List supported windows; minimize, restore or maximize a matching handle and process ID |
| `/media` | POST | Send a confirmed media command |
| `/analyze` | POST | Analyze one base64 PNG or JPEG frame |
| `/files` | GET, POST | List workspace and archive entries; read or confirm changes |
| `/browser` | POST | Start a search, follow a returned link, scroll, read, go back or close a session |
| `/remote` | GET, POST | List private addresses; start, check, pair, approve, reject or stop a session |

Run `.\.venv-win\Scripts\python.exe -m pytest -q tests/test_control.py` to check the control boundaries. The remote test binds loopback and replaces Windows media output with a test adapter.
