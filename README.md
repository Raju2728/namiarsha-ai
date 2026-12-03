# Namiarsha

Namiarsha is a local-first Windows desktop companion in development. It includes a standalone graphical chat and control center in a light cyan, violet, and navy theme, plus a native 2D desktop pet. Chat starts in mock mode and supports opt-in replies from installed local Ollama models.

## Run on Windows

From the checkout root in PowerShell, with Python 3.13 available:

```powershell
python -m venv .venv
$NamiarshaPython = '.\.venv\Scripts\python.exe'
& $NamiarshaPython -m pip install -r requirements-dev.lock
& $NamiarshaPython -m pip install --no-index --no-build-isolation --no-deps -e .
& $NamiarshaPython -m namiarsha --config configs/mock.toml
```

The command prints `Namiarsha foundation ready (mode: mock).` Running without `--config` uses the same mode. Invalid or unreadable configuration exits with code 2. Startup does not contact Ollama.

## Open graphical chat

After setup, double-click `.venv\Scripts\namiarsha-chat.exe` to open the app without a terminal. `python -m namiarsha --chat` opens the same window.

Press Enter or click **Send** to add a message. Replies appear in the scrolling conversation. **Cancel** keeps your draft, and **New chat** clears the current conversation. Up to 64 completed messages stay in memory for the current session.

The welcome screen offers **Plan my day** and **Draft a message**. Either button fills an empty draft for you to edit or send. The public checkout shows the original desktop robot mark. A branded checkout with the approved image at `assets/branding/namiarsha-logo.png` displays that logo in Chat and Control Center.

To use a local model, start your existing Ollama service at `127.0.0.1:11434` and choose an installed tag under **Model…**. Chat sends the current message and shows the server-reported token counts. Choose **Mock replies** to return to offline mock mode. Use `python -m namiarsha --list-local-models` to list installed local tags without loading a model.

Send `/status` to preview the mock assistant status using zero model tokens. With a local model selected, `/propose Open Calculator` previews the model’s tool suggestion and local policy decision. Mock execution and approval are available separately in the pet session’s **Tools** tab.

## Try the native desktop pet

```powershell
& $NamiarshaPython -m namiarsha --pet
```

Drag the robot to reposition it. Right-click the robot or its tray icon for size, sleep, focus, gaming, reduced motion and quit. Gaming mode hides the pet when it can be restored from the tray. The pet does not contact Ollama. Physical mixed-DPI drag and Windows tray keyboard verification are pending for this preview.

Click the pet, choose **Open assistant** from its menu, or press **Ctrl+Shift+F10** while the app is running. Enter sends a mock message, Cancel keeps the draft, and Escape closes the panel. The shortcut is released in gaming mode and at exit. If another app has claimed it, use the pet or tray menu.

The **Control center** menu item opens live pet and assistant status and shared appearance settings. In mock mode the assistant echoes local text. The **System** tab takes an on-demand Windows CPU, memory, and Windows-volume storage snapshot.

The **Actions** tab reviews fixed launch targets for Calculator, Notepad, Microsoft Edge, and Visual Studio Code when installed in supported locations. It also previews UTF-8 `.txt` files up to 4 KiB or exclusively creates empty `.txt` files in a local folder you select. Each action has a separate exact-target review and honors Emergency Stop. Chat model proposals and the Tools tab continue to use preview or mock behavior.

In **Diagnostics**, choose **Refresh evidence** to read a bounded 24-hour count of Windows System warnings, errors, and critical events, alongside local network adapter counts. The **Evidence assessment** distinguishes limited or unavailable readings and adds the latest timestamped System snapshot after you refresh it. The view links to the evidence sources. Use `python -m namiarsha --system-events` for the aggregate event count alone.

In **Control center → Tools**, preview assistant status or review a Calculator dry run. The prompt shows the exact tool, arguments, simulated effect and expiry. **Emergency stop** revokes open reviews and blocks previews until reset. The SQLite audit stays under per-user application data and retains the latest 100 events, each with a UTC timestamp, an allowlisted tool ID when applicable, and a fixed outcome.

For a runtime-only setup, install the `.[pet]` extra. See the [PySide6 Essentials dependency and license information](https://pypi.org/project/PySide6-Essentials/6.10.2/).

## Verify

```powershell
& $NamiarshaPython -m pytest
& $NamiarshaPython -m ruff check .
& $NamiarshaPython -m mypy
```

The optional benchmark uses synthetic prompts and reports routing accuracy, latency, and residency for installed local Ollama models. It requires an idle service on loopback and does not execute proposed actions.

```powershell
& $NamiarshaPython scripts/benchmark_ollama.py gemma3:4b
```

See [the architecture notes](docs/architecture.md) for the local transport, proposal validation, and mock consent flow.
