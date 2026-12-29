# WOOD for Android 3.1

## Connect your PC

1. Start the updated Windows app using `run.bat` with local SQLite storage. Install `WOOD-Android.apk` on Android 8 or newer with an up-to-date Android System WebView. For a source checkout, [build the APK](#build-and-test) first.
2. On the same trusted private Wi-Fi, open **Pair phone** on Windows. Select the PC address and choose **Create pairing QR**. If Windows asks for firewall access, allow it on the private network only.
3. Tap **Scan QR** or **Open a QR image** on Android. Enter the phone's six digits on the PC within three minutes. Only approve your own device. A wrong code closes pairing.
4. Allow Android notifications. The Android app opens the shared workspace after pairing. The PC shows **Synced** when both devices acknowledge the same revision. To disconnect, use **Settings → Account → Disconnect phone** or disconnect on the PC.

The PC hosts the conversation and personal SQLite databases for both devices. Keep WOOD running and reachable over Wi-Fi. One phone can connect for up to eight hours or until WOOD exits. Re-pair after the session expires. There is no offline write queue: check the latest data before retrying an interrupted save. With simultaneous changes to a chat, WOOD checks the conversation revision.

## Use the app

- **Talk** uses the same interface and saved conversations as Windows. Use the job picker for chat, images, documents, spreadsheets and presentations. Choose a location in Android's file picker to save a download. Use the paperclip to select files. Auto analyzes attachments locally on the PC. Sharing excerpts or resized images with a manually selected hosted model requires confirmation.
- **Tasks and Calendar** share changes directly. In Talk, try “Make a task to call Lee tomorrow at 3 pm”, “Schedule lunch on Friday at noon” or “Remind me to stretch in 20 minutes”. Explicit requests save immediately. Use the bell to snooze or dismiss alerts. Times use the PC's time zone.
- **Alerts:** Android schedules reminders received while the workspace is open, including after the app goes into the background. Android power management can delay delivery. Reopen the connected app to pick up edits, completions or cancellations made on Windows. A disconnected phone may still show previously received alerts. Disconnect from the phone to clear its copy.
- **Tools** includes tasks, focus, memory, routines and the Android **Code Lab** scratchpad. On the pairing screen, **Use Code Lab offline** runs syntax checks on the phone for JavaScript, TypeScript, Python, JSON, HTML and CSS. The temporary editor can open UTF-8 source up to 64 KB. Copy changes before closing. **Ask Dr. WOOD for a review** sends up to 8,000 characters to your paired PC and can use a local or free hosted model. It does not execute code.
- **Voice input** uses Android dictation to fill a draft. Android may use a network speech provider. Review the text before sending.
- **Android actions:** With WOOD open on the phone, choose **Synced → Android actions** on the PC. The phone can display the camera, calculator, calendar, Wi-Fi settings or share sheet. Each request needs **Allow once** on the phone within 60 seconds. You can decline or cancel it.

## Privacy and limits

Treat the phone as a trusted device. It can read, create, edit and delete shared data, including notes, personal facts, tasks and calendar entries. It can review agent runs and manage routines. Inference uses local or eligible free models on the PC. Check the phone's model, search and memory-sharing preferences before sending private content. Provider credentials, Windows controls, project access and backups remain on the PC.

The APK bundles the WOOD interface and loads it from app assets. The Android bridge checks the PC's certificate fingerprint and IP before sending the single-use pairing ticket. The separate private HTTPS listener requires the approved session token, rejects browser origins and allows only specific routes and methods. Database files and API keys are never transferred. Android stores connection details and alarm titles, times and delivery receipts in private app storage with device backups disabled. Device preferences stay local.

## Build and test

On Windows use JDK 17, Android SDK platform 36, build-tools 36.0.0, installed frontend dependencies, a local Gradle distribution cache for the Apache license and ZXing Core 3.5.3 in the Gradle cache or `ZXING_JAR`. After [Windows setup](../README.md#quick-start), run `.\.venv-win\Scripts\python.exe -m deployment.android` from the project root. The build compiles the React workspace, bundles the syntax checker and verifies the signature of `releases/WOOD-Android.apk`. The first build creates private signing material under `.wood/android-signing/`. Back it up securely outside the project. Android requires the same signing certificate for an in-place upgrade.

Run `python -m pytest -q tests/test_mobile.py tests/test_personal.py tests/test_intelligence.py` for shared data, access controls and reminders. `python -m tests.mobile_smoke` needs the APK installed on a disposable `WoodTest` emulator on port 5586 and a matching frontend build. It clears the test app's data. Physical camera scanning, router settings and OS notification timing require device testing.
