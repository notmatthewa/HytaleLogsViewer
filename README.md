# Hytale Log Viewer

A desktop log viewer for streaming Hytale client and server logs in real time.

## Features

- Tabbed interface for client and server logs
- Real-time log file tailing (auto-detects the latest `.log`/`.txt` file)
- Text filtering with regex and case-sensitivity options
- Search with match navigation
- Dark theme UI
- Persistent configuration (paths, filters, window size)

## Requirements

- Python 3.10+
- Tkinter (included with most Python installations)

## Usage

```
python logs_viewer.py
```

By default the viewer looks for logs in:

- **Client:** `%APPDATA%\Hytale\UserData\Logs`
- **Server:** `%APPDATA%\Hytale\UserData\Saves\test world\logs`

Paths can be changed via the UI and are saved between sessions.
