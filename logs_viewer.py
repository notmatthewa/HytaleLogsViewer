"""
Hytale Log Viewer - A Python UI for streaming client and server logs
"""

import tkinter as tk
from tkinter import ttk, scrolledtext, filedialog, messagebox
import os
import json
import threading
import time
import re
from pathlib import Path
from datetime import datetime

# Config file path
CONFIG_FILE = Path(__file__).parent / "hytale_log_viewer_config.json"

# Default paths using environment variables
DEFAULT_CLIENT_PATH = os.path.expandvars(r"%APPDATA%\Hytale\UserData\Logs")
DEFAULT_SERVER_PATH = os.path.expandvars(r"%APPDATA%\Hytale\UserData\Saves\test world\logs")


def load_config() -> dict:
    """Load configuration from JSON file"""
    default_config = {
        "client": {
            "path": DEFAULT_CLIENT_PATH,
            "filter": "",
            "search": ""
        },
        "server": {
            "path": DEFAULT_SERVER_PATH,
            "filter": "",
            "search": ""
        },
        "window": {
            "width": 1200,
            "height": 800
        }
    }

    if CONFIG_FILE.exists():
        try:
            with open(CONFIG_FILE, 'r', encoding='utf-8') as f:
                saved_config = json.load(f)
                # Merge with defaults to handle new config keys
                for key in default_config:
                    if key not in saved_config:
                        saved_config[key] = default_config[key]
                    elif isinstance(default_config[key], dict):
                        for subkey in default_config[key]:
                            if subkey not in saved_config[key]:
                                saved_config[key][subkey] = default_config[key][subkey]
                return saved_config
        except Exception as e:
            print(f"Error loading config: {e}")

    return default_config


def save_config(config: dict):
    """Save configuration to JSON file"""
    try:
        with open(CONFIG_FILE, 'w', encoding='utf-8') as f:
            json.dump(config, f, indent=2)
    except Exception as e:
        print(f"Error saving config: {e}")


class LogTab:
    """Handles log streaming for a single tab/directory"""

    def __init__(self, parent, tab_key: str, tab_name: str, config: dict, save_callback):
        self.tab_key = tab_key
        self.tab_name = tab_name
        self.config = config
        self.save_callback = save_callback
        self.log_dir = Path(config[tab_key]["path"])
        self.current_file = None
        self.file_handle = None
        self.running = False
        self.last_position = 0
        self.all_lines = []  # Store all lines for filtering/searching
        self.search_matches = []  # Store search match positions
        self.current_search_index = -1

        # Create frame
        self.frame = ttk.Frame(parent)

        # Status bar at top
        self.status_frame = ttk.Frame(self.frame)
        self.status_frame.pack(fill=tk.X, padx=5, pady=2)

        self.status_label = ttk.Label(self.status_frame, text="Status: Waiting...")
        self.status_label.pack(side=tk.LEFT)

        self.file_label = ttk.Label(self.status_frame, text="No file loaded")
        self.file_label.pack(side=tk.RIGHT)

        # Path settings frame
        self.path_frame = ttk.LabelFrame(self.frame, text="Log Directory")
        self.path_frame.pack(fill=tk.X, padx=5, pady=2)

        self.path_var = tk.StringVar(value=config[tab_key]["path"])
        self.path_entry = ttk.Entry(self.path_frame, textvariable=self.path_var)
        self.path_entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(5, 2), pady=3)
        self.path_entry.bind('<Return>', self._on_path_change)
        self.path_entry.bind('<FocusOut>', self._on_path_change)

        self.browse_btn = ttk.Button(self.path_frame, text="Browse...", command=self._browse_path)
        self.browse_btn.pack(side=tk.LEFT, padx=(2, 5), pady=3)

        # Filter and Search frame
        self.filter_search_frame = ttk.Frame(self.frame)
        self.filter_search_frame.pack(fill=tk.X, padx=5, pady=2)

        # Filter
        ttk.Label(self.filter_search_frame, text="Filter:").pack(side=tk.LEFT, padx=(0, 5))
        self.filter_var = tk.StringVar(value=config[tab_key]["filter"])
        self.filter_entry = ttk.Entry(self.filter_search_frame, textvariable=self.filter_var, width=30)
        self.filter_entry.pack(side=tk.LEFT, padx=(0, 5))
        self.filter_entry.bind('<Return>', self._on_filter_change)
        self.filter_entry.bind('<KeyRelease>', self._on_filter_change_delayed)

        self.filter_regex_var = tk.BooleanVar(value=False)
        self.filter_regex_cb = ttk.Checkbutton(
            self.filter_search_frame,
            text="Regex",
            variable=self.filter_regex_var,
            command=self._apply_filter
        )
        self.filter_regex_cb.pack(side=tk.LEFT, padx=(0, 15))

        self.filter_case_var = tk.BooleanVar(value=False)
        self.filter_case_cb = ttk.Checkbutton(
            self.filter_search_frame,
            text="Case Sensitive",
            variable=self.filter_case_var,
            command=self._apply_filter
        )
        self.filter_case_cb.pack(side=tk.LEFT, padx=(0, 20))

        # Search
        ttk.Label(self.filter_search_frame, text="Search:").pack(side=tk.LEFT, padx=(0, 5))
        self.search_var = tk.StringVar(value=config[tab_key]["search"])
        self.search_entry = ttk.Entry(self.filter_search_frame, textvariable=self.search_var, width=25)
        self.search_entry.pack(side=tk.LEFT, padx=(0, 5))
        self.search_entry.bind('<Return>', self._search_next)
        self.search_entry.bind('<KeyRelease>', self._on_search_change)

        self.search_prev_btn = ttk.Button(self.filter_search_frame, text="<", width=3, command=self._search_prev)
        self.search_prev_btn.pack(side=tk.LEFT, padx=1)

        self.search_next_btn = ttk.Button(self.filter_search_frame, text=">", width=3, command=self._search_next)
        self.search_next_btn.pack(side=tk.LEFT, padx=1)

        self.search_count_label = ttk.Label(self.filter_search_frame, text="0/0")
        self.search_count_label.pack(side=tk.LEFT, padx=5)

        # Log text area
        self.text_area = scrolledtext.ScrolledText(
            self.frame,
            wrap=tk.WORD,
            font=("Consolas", 10),
            bg="#1e1e1e",
            fg="#d4d4d4",
            insertbackground="white"
        )
        self.text_area.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.text_area.config(state=tk.DISABLED)

        # Configure tags for colored output
        self.text_area.tag_configure("error", foreground="#f44747")
        self.text_area.tag_configure("warning", foreground="#cca700")
        self.text_area.tag_configure("info", foreground="#3794ff")
        self.text_area.tag_configure("debug", foreground="#808080")
        self.text_area.tag_configure("timestamp", foreground="#569cd6")
        self.text_area.tag_configure("search_highlight", background="#515c6a")
        self.text_area.tag_configure("search_current", background="#613214")

        # Button frame
        self.button_frame = ttk.Frame(self.frame)
        self.button_frame.pack(fill=tk.X, padx=5, pady=2)

        self.clear_btn = ttk.Button(self.button_frame, text="Clear", command=self.clear_logs)
        self.clear_btn.pack(side=tk.LEFT, padx=2)

        self.autoscroll_var = tk.BooleanVar(value=True)
        self.autoscroll_cb = ttk.Checkbutton(
            self.button_frame,
            text="Auto-scroll",
            variable=self.autoscroll_var
        )
        self.autoscroll_cb.pack(side=tk.LEFT, padx=10)

        self.line_count_label = ttk.Label(self.button_frame, text="Lines: 0 | Showing: 0")
        self.line_count_label.pack(side=tk.RIGHT, padx=5)

        self.line_count = 0
        self.shown_count = 0

        # Delayed filter timer
        self._filter_timer = None

    def _browse_path(self):
        """Open directory browser"""
        initial_dir = self.path_var.get()
        if not os.path.exists(initial_dir):
            initial_dir = os.path.expandvars("%APPDATA%")

        directory = filedialog.askdirectory(initialdir=initial_dir, title="Select Log Directory")
        if directory:
            self.path_var.set(directory)
            self._on_path_change(None)

    def _on_path_change(self, event):
        """Handle path change"""
        new_path = self.path_var.get()
        if new_path != self.config[self.tab_key]["path"]:
            self.config[self.tab_key]["path"] = new_path
            self.log_dir = Path(new_path)
            self.save_callback()
            # Reset file tracking
            if self.file_handle:
                self.file_handle.close()
                self.file_handle = None
            self.current_file = None
            self.clear_logs()
            self.update_status("Path changed, looking for logs...")

    def _on_filter_change_delayed(self, event):
        """Debounce filter changes"""
        if self._filter_timer:
            self.frame.after_cancel(self._filter_timer)
        self._filter_timer = self.frame.after(300, self._on_filter_change, None)

    def _on_filter_change(self, event):
        """Handle filter change"""
        self._filter_timer = None
        new_filter = self.filter_var.get()
        if new_filter != self.config[self.tab_key]["filter"]:
            self.config[self.tab_key]["filter"] = new_filter
            self.save_callback()
        self._apply_filter()

    def _on_search_change(self, event):
        """Handle search change"""
        new_search = self.search_var.get()
        if new_search != self.config[self.tab_key]["search"]:
            self.config[self.tab_key]["search"] = new_search
            self.save_callback()
        self._apply_search_highlights()

    def _apply_filter(self):
        """Apply filter to all stored lines and redisplay"""
        self.text_area.config(state=tk.NORMAL)
        self.text_area.delete(1.0, tk.END)

        filter_text = self.filter_var.get()
        is_regex = self.filter_regex_var.get()
        case_sensitive = self.filter_case_var.get()

        self.shown_count = 0

        for line in self.all_lines:
            if self._line_matches_filter(line, filter_text, is_regex, case_sensitive):
                self._insert_line(line)
                self.shown_count += 1

        self.text_area.config(state=tk.DISABLED)
        self._update_line_count()
        self._apply_search_highlights()

        if self.autoscroll_var.get():
            self.text_area.see(tk.END)

    def _line_matches_filter(self, line: str, filter_text: str, is_regex: bool, case_sensitive: bool) -> bool:
        """Check if a line matches the filter"""
        if not filter_text:
            return True

        try:
            if is_regex:
                flags = 0 if case_sensitive else re.IGNORECASE
                return bool(re.search(filter_text, line, flags))
            else:
                if case_sensitive:
                    return filter_text in line
                else:
                    return filter_text.lower() in line.lower()
        except re.error:
            return True  # Invalid regex, show all

    def _insert_line(self, text: str):
        """Insert a line with syntax highlighting"""
        tag = None
        text_lower = text.lower()
        if "error" in text_lower or "exception" in text_lower or "fail" in text_lower:
            tag = "error"
        elif "warn" in text_lower:
            tag = "warning"
        elif "info" in text_lower:
            tag = "info"
        elif "debug" in text_lower:
            tag = "debug"

        if tag:
            self.text_area.insert(tk.END, text, tag)
        else:
            self.text_area.insert(tk.END, text)

    def _apply_search_highlights(self):
        """Apply search highlighting to text"""
        self.text_area.tag_remove("search_highlight", "1.0", tk.END)
        self.text_area.tag_remove("search_current", "1.0", tk.END)
        self.search_matches = []
        self.current_search_index = -1

        search_text = self.search_var.get()
        if not search_text:
            self.search_count_label.config(text="0/0")
            return

        # Find all matches
        start_pos = "1.0"
        while True:
            pos = self.text_area.search(search_text, start_pos, tk.END, nocase=True)
            if not pos:
                break
            end_pos = f"{pos}+{len(search_text)}c"
            self.search_matches.append((pos, end_pos))
            self.text_area.tag_add("search_highlight", pos, end_pos)
            start_pos = end_pos

        if self.search_matches:
            self.current_search_index = 0
            self._highlight_current_match()

        total = len(self.search_matches)
        current = self.current_search_index + 1 if total > 0 else 0
        self.search_count_label.config(text=f"{current}/{total}")

    def _highlight_current_match(self):
        """Highlight the current search match"""
        if not self.search_matches or self.current_search_index < 0:
            return

        # Remove previous current highlight
        self.text_area.tag_remove("search_current", "1.0", tk.END)

        # Add current highlight
        pos, end_pos = self.search_matches[self.current_search_index]
        self.text_area.tag_add("search_current", pos, end_pos)
        self.text_area.see(pos)

        total = len(self.search_matches)
        current = self.current_search_index + 1
        self.search_count_label.config(text=f"{current}/{total}")

    def _search_next(self, event=None):
        """Go to next search match"""
        if not self.search_matches:
            return
        self.current_search_index = (self.current_search_index + 1) % len(self.search_matches)
        self._highlight_current_match()

    def _search_prev(self):
        """Go to previous search match"""
        if not self.search_matches:
            return
        self.current_search_index = (self.current_search_index - 1) % len(self.search_matches)
        self._highlight_current_match()

    def get_latest_log_file(self) -> Path | None:
        """Find the most recently modified log file in the directory"""
        if not self.log_dir.exists():
            return None

        log_files = list(self.log_dir.glob("*.log")) + list(self.log_dir.glob("*.txt"))

        if not log_files:
            return None

        # Sort by modification time, newest first
        log_files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        return log_files[0]

    def append_text(self, text: str, is_system_message: bool = False):
        """Append text to the log display"""
        lines = text.split('\n')
        if lines and lines[-1] == '':
            lines = lines[:-1]  # Remove empty last element from split

        for line in lines:
            line_with_newline = line + '\n'
            if not is_system_message:
                self.all_lines.append(line_with_newline)
                self.line_count += 1

            # Check if line passes filter
            filter_text = self.filter_var.get()
            is_regex = self.filter_regex_var.get()
            case_sensitive = self.filter_case_var.get()

            if is_system_message or self._line_matches_filter(line_with_newline, filter_text, is_regex, case_sensitive):
                self.text_area.config(state=tk.NORMAL)
                self._insert_line(line_with_newline)
                self.text_area.config(state=tk.DISABLED)
                if not is_system_message:
                    self.shown_count += 1

        self._update_line_count()
        self._apply_search_highlights()

        # Auto-scroll if enabled
        if self.autoscroll_var.get():
            self.text_area.see(tk.END)

    def _update_line_count(self):
        """Update the line count label"""
        self.line_count_label.config(text=f"Lines: {self.line_count} | Showing: {self.shown_count}")

    def clear_logs(self):
        """Clear the log display"""
        self.text_area.config(state=tk.NORMAL)
        self.text_area.delete(1.0, tk.END)
        self.text_area.config(state=tk.DISABLED)
        self.all_lines = []
        self.line_count = 0
        self.shown_count = 0
        self.search_matches = []
        self.current_search_index = -1
        self._update_line_count()
        self.search_count_label.config(text="0/0")

    def update_status(self, status: str):
        """Update the status label"""
        self.status_label.config(text=f"Status: {status}")

    def update_file_label(self, filename: str):
        """Update the current file label"""
        self.file_label.config(text=f"File: {filename}")

    def start_monitoring(self):
        """Start the log monitoring thread"""
        self.running = True
        self.monitor_thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.monitor_thread.start()

    def stop_monitoring(self):
        """Stop the log monitoring"""
        self.running = False
        if self.file_handle:
            self.file_handle.close()
            self.file_handle = None

    def _monitor_loop(self):
        """Main monitoring loop - runs in background thread"""
        while self.running:
            try:
                latest_file = self.get_latest_log_file()

                if latest_file is None:
                    self.frame.after(0, lambda: self.update_status("Waiting for log files..."))
                    time.sleep(1)
                    continue

                # Check if we need to switch files
                if self.current_file != latest_file:
                    if self.file_handle:
                        self.file_handle.close()

                    self.current_file = latest_file
                    self.file_handle = open(latest_file, 'r', encoding='utf-8', errors='replace')
                    self.last_position = 0

                    # Update UI
                    filename = latest_file.name
                    self.frame.after(0, lambda f=filename: self.update_file_label(f))
                    self.frame.after(0, lambda: self.update_status("Streaming"))
                    self.frame.after(0, lambda f=filename: self.append_text(f"\n{'='*50}\n[Switched to: {f}]\n{'='*50}\n", is_system_message=True))

                # Read new content
                if self.file_handle:
                    self.file_handle.seek(self.last_position)
                    new_content = self.file_handle.read()

                    if new_content:
                        self.last_position = self.file_handle.tell()
                        # Schedule UI update on main thread
                        self.frame.after(0, lambda c=new_content: self.append_text(c))

                time.sleep(0.1)  # Poll every 100ms

            except Exception as e:
                self.frame.after(0, lambda e=e: self.update_status(f"Error: {e}"))
                time.sleep(1)


class HytaleLogViewer:
    """Main application window"""

    def __init__(self):
        self.config = load_config()

        self.root = tk.Tk()
        self.root.title("Hytale Log Viewer")
        self.root.geometry(f"{self.config['window']['width']}x{self.config['window']['height']}")

        # Set dark theme
        self.style = ttk.Style()
        self.style.theme_use('clam')
        self.style.configure(".", background="#2d2d2d", foreground="#d4d4d4")
        self.style.configure("TNotebook", background="#2d2d2d")
        self.style.configure("TNotebook.Tab", background="#3c3c3c", foreground="#d4d4d4", padding=[10, 5])
        self.style.map("TNotebook.Tab", background=[("selected", "#1e1e1e")])
        self.style.configure("TFrame", background="#2d2d2d")
        self.style.configure("TLabel", background="#2d2d2d", foreground="#d4d4d4")
        self.style.configure("TLabelframe", background="#2d2d2d", foreground="#d4d4d4")
        self.style.configure("TLabelframe.Label", background="#2d2d2d", foreground="#d4d4d4")
        self.style.configure("TButton", background="#3c3c3c", foreground="#d4d4d4")
        self.style.configure("TCheckbutton", background="#2d2d2d", foreground="#d4d4d4")
        self.style.configure("TEntry", fieldbackground="#3c3c3c", foreground="#d4d4d4")

        self.root.configure(bg="#2d2d2d")

        # Create notebook (tabbed interface)
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)

        # Create tabs
        self.client_tab = LogTab(self.notebook, "client", "Client Logs", self.config, self._save_config)
        self.server_tab = LogTab(self.notebook, "server", "Server Logs", self.config, self._save_config)

        self.notebook.add(self.client_tab.frame, text="  Client Logs  ")
        self.notebook.add(self.server_tab.frame, text="  Server Logs  ")

        # Start monitoring
        self.client_tab.start_monitoring()
        self.server_tab.start_monitoring()

        # Handle window close and resize
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        self.root.bind("<Configure>", self._on_resize)

        self._resize_timer = None

    def _save_config(self):
        """Save config to file"""
        save_config(self.config)

    def _on_resize(self, event):
        """Handle window resize with debounce"""
        if event.widget == self.root:
            if self._resize_timer:
                self.root.after_cancel(self._resize_timer)
            self._resize_timer = self.root.after(500, self._save_window_size)

    def _save_window_size(self):
        """Save window size to config"""
        self.config["window"]["width"] = self.root.winfo_width()
        self.config["window"]["height"] = self.root.winfo_height()
        self._save_config()

    def on_closing(self):
        """Clean up when window is closed"""
        self.client_tab.stop_monitoring()
        self.server_tab.stop_monitoring()
        self.root.destroy()

    def run(self):
        """Start the application"""
        self.root.mainloop()


if __name__ == "__main__":
    app = HytaleLogViewer()
    app.run()
