#!/usr/bin/python3
import tkinter as tk
import tkinter.filedialog as filedialog
import tkinter.font as tkfont
from tkinter import ttk
from multiprocessing import Process, Queue, freeze_support
import os
import subprocess
import sys
import time

multi_queue = Queue()

DELAY_PROGRESS = 15
DELAY_CHECK_END_PROCESS = 100
BAR_CELLS = 12
PLACEHOLDER = "__placeholder__"


class Diro:
    def __init__(self, name, size, is_dir=False):
        self.name = os.path.normpath(name)
        self.size = size
        self.is_dir = is_dir
        self.subdirectories = list()

    def __str__(self):
        return "..." + self.name.ljust(50)[-50:] + " " + self.norm_size

    def __radd__(self, other):
        if type(other) == int:
            return other + self.size
        elif type(other) is Diro:
            return other.size + self.size
        else:
            raise TypeError()

    def __eq__(self, other):
        return type(other) == Diro and other.name == self.name

    @property
    def last_path(self):
        return os.path.basename(os.path.normpath(self.name)) or self.name

    @property
    def norm_size(self):
        return format_size(self.size)


def format_size(size):
    for unit, factor in (("GB", 1024 ** 3), ("MB", 1024 ** 2), ("KB", 1024)):
        if size >= factor:
            return f"{size / factor:.1f} {unit}"
    return f"{size} B"


def normalize_directory(directory: str):
    return os.path.expanduser(directory)


def check_size(queue, directory=".", is_super_path=False):
    directory = normalize_directory(directory)
    all_paths = dict()
    root_diro = None

    for thisdir, thissubdirectories, thisfilenames in os.walk(directory, topdown=False):
        total_size = 0
        this_diro = Diro(thisdir, 0, is_dir=True)

        for d in thissubdirectories:
            subdir_fullpath = str(os.path.join(thisdir, d))
            if subdir_fullpath in all_paths:
                newsubdir = all_paths[subdir_fullpath]
                total_size += newsubdir.size
                this_diro.subdirectories.append(newsubdir)
            else:
                print(subdir_fullpath + ' is either a symlink or you don\'t have read permissions for this directory. Skipped.')

        for f in thisfilenames:
            fp = os.path.join(thisdir, f)
            try:
                filesize = os.path.getsize(fp)
                total_size += filesize
                filediro = Diro(fp, filesize)
                this_diro.subdirectories.append(filediro)
            except OSError:
                print(f"Couldn't open file {fp}")

        this_diro.size = total_size
        all_paths[thisdir] = this_diro
        this_diro.subdirectories.sort(key=lambda x: x.size, reverse=True)
        root_diro = this_diro
    queue.put(root_diro)
    return


# --------------------------------------------------------------------------- #
#  Look & feel
# --------------------------------------------------------------------------- #

PALETTES = {
    "light": {
        "bg": "#f4f5f7",
        "surface": "#ffffff",
        "border": "#e2e5ea",
        "text": "#1f2328",
        "muted": "#6b7280",
        "accent": "#4f46e5",
        "accent_hover": "#4338ca",
        "accent_text": "#ffffff",
        "accent_soft": "#e0e7ff",
        "select_text": "#1e1b4b",
        "hover": "#f3f4f8",
        "button": "#ffffff",
        "button_hover": "#f0f1f4",
        "bar": "#6366f1",
        "folder": "#f5b301",
        "folder_tab": "#d99a00",
        "file": "#9aa4b2",
        "file_fold": "#cfd5dd",
    },
    "dark": {
        "bg": "#14161a",
        "surface": "#1d2026",
        "border": "#2c3038",
        "text": "#e7e9ec",
        "muted": "#9aa1ac",
        "accent": "#6366f1",
        "accent_hover": "#7c7ff5",
        "accent_text": "#ffffff",
        "accent_soft": "#2d2f5e",
        "select_text": "#ffffff",
        "hover": "#252931",
        "button": "#262a31",
        "button_hover": "#30353d",
        "bar": "#818cf8",
        "folder": "#f5b301",
        "folder_tab": "#c48b00",
        "file": "#6b7585",
        "file_fold": "#9aa4b2",
    },
}

PREFERRED_FONTS = (
    "Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Helvetica Neue",
    "Inter", "Ubuntu", "Cantarell", "Noto Sans", "DejaVu Sans",
)


def system_prefers_dark():
    try:
        if sys.platform == "win32":
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize")
            return winreg.QueryValueEx(key, "AppsUseLightTheme")[0] == 0
        if sys.platform == "darwin":
            out = subprocess.run(["defaults", "read", "-g", "AppleInterfaceStyle"],
                                 capture_output=True, text=True)
            return "Dark" in out.stdout
        out = subprocess.run(["gsettings", "get", "org.gnome.desktop.interface", "color-scheme"],
                             capture_output=True, text=True, timeout=1)
        return "dark" in out.stdout
    except Exception:
        return False


def shorten_middle(text, max_len=70):
    if len(text) <= max_len:
        return text
    half = (max_len - 1) // 2
    return text[:half] + "…" + text[-half:]


def open_path(path):
    try:
        if sys.platform == "win32":
            os.startfile(path)
        elif sys.platform == "darwin":
            subprocess.Popen(["open", path])
        else:
            subprocess.Popen(["xdg-open", path])
    except Exception as e:
        print(f"Couldn't open {path}: {e}")


class SlimProgress(tk.Canvas):
    """A thin indeterminate progress bar: a pill sliding back and forth."""

    def __init__(self, master, width=220, height=4, **kwargs):
        super().__init__(master, width=width, height=height, highlightthickness=0,
                         borderwidth=0, **kwargs)
        self.bar_width, self.bar_height = width, height
        self.chunk = self.create_rectangle(0, 0, 0, height, width=0)
        self.position, self.direction, self.job = 0, 1, None

    def set_colors(self, track, bar):
        self.configure(background=track)
        self.itemconfigure(self.chunk, fill=bar)

    def start(self, interval=DELAY_PROGRESS):
        self.stop()
        self.position, self.direction = 0, 1
        self._step(interval)

    def stop(self):
        if self.job is not None:
            self.after_cancel(self.job)
            self.job = None

    def _step(self, interval):
        chunk_width = self.bar_width // 3
        self.position += self.direction * max(2, self.bar_width // 80)
        if self.position <= 0 or self.position >= self.bar_width - chunk_width:
            self.direction *= -1
            self.position = min(max(self.position, 0), self.bar_width - chunk_width)
        self.coords(self.chunk, self.position, 0, self.position + chunk_width, self.bar_height)
        self.job = self.after(interval, self._step, interval)


class TreeApp(ttk.Frame):
    def __init__(self, main_window):
        self.root = main_window
        self.style = ttk.Style(main_window)
        self.style.theme_use("clam")
        self.theme_name = "dark" if system_prefers_dark() else "light"

        self._setup_fonts()
        self._setup_icons()

        ttk.Frame.__init__(self, main_window, style="App.TFrame", padding=(24, 20, 24, 16))
        main_window.title("Check size")
        main_window.minsize(640, 420)
        self._center_window(960, 640)
        main_window.iconphoto(True, self.app_icon)
        self.pack(fill=tk.BOTH, expand=True)

        self.parent_node = None
        self.nodes = {}
        self.sort_by = ("size", True)
        self.hover_item = None
        self.p1 = None
        self.scan_started = 0.0
        self.current_dir = None

        self._build_header()
        self._build_summary()
        self._build_tree()
        self._build_footer()
        self._build_menu()

        main_window.bind("<Control-o>", lambda e: self.select_parent_node())
        if sys.platform == "darwin":
            main_window.bind("<Command-o>", lambda e: self.select_parent_node())
        main_window.bind("<F5>", lambda e: self.rescan())

        self.apply_theme()

    # ---- setup ---------------------------------------------------------- #

    def _center_window(self, width, height):
        sw, sh = self.root.winfo_screenwidth(), self.root.winfo_screenheight()
        width, height = min(width, sw - 80), min(height, sh - 80)
        self.root.geometry(f"{width}x{height}+{(sw - width) // 2}+{(sh - height) // 3}")

    def _setup_fonts(self):
        families = set(tkfont.families(self.root))
        family = next((f for f in PREFERRED_FONTS if f in families), None)
        base = tkfont.nametofont("TkDefaultFont")
        if family:
            base.configure(family=family)
        base.configure(size=10)
        for name in ("TkTextFont", "TkMenuFont", "TkHeadingFont"):
            tkfont.nametofont(name).configure(family=base.cget("family"), size=10)
        fam = base.cget("family")
        self.font_title = tkfont.Font(family=fam, size=17, weight="bold")
        self.font_subtitle = tkfont.Font(family=fam, size=10)
        self.font_label = tkfont.Font(family=fam, size=9)
        self.font_value = tkfont.Font(family=fam, size=13, weight="bold")
        self.font_heading = tkfont.Font(family=fam, size=9, weight="bold")
        self.font_button = tkfont.Font(family=fam, size=10, weight="bold")
        self.font_empty_title = tkfont.Font(family=fam, size=13, weight="bold")
        self.row_height = int(base.metrics("linespace") * 1.9)

    def _setup_icons(self):
        scale = float(self.root.tk.call("tk", "scaling"))
        self.icon_size = max(16, int(round(12 * scale)))
        self.icon_folder = tk.PhotoImage(width=self.icon_size, height=self.icon_size)
        self.icon_file = tk.PhotoImage(width=self.icon_size, height=self.icon_size)
        self.app_icon = tk.PhotoImage(width=32, height=32)

    def _draw_icons(self, p):
        s = self.icon_size
        # Folder: a tab and a body
        img = self.icon_folder
        img.blank()
        top, bottom = int(s * 0.2), int(s * 0.85)
        img.put(p["folder_tab"], to=(1, top, int(s * 0.45), top + int(s * 0.15) + 1))
        img.put(p["folder"], to=(1, top + int(s * 0.15), s - 1, bottom))
        # File: a page with a folded corner
        img = self.icon_file
        img.blank()
        left, right = int(s * 0.2), int(s * 0.8)
        top, bottom = int(s * 0.1), int(s * 0.9)
        fold = int(s * 0.25)
        img.put(p["file"], to=(left, top, right, bottom))
        img.put(p["file_fold"], to=(right - fold, top, right, top + fold))
        for i in range(fold):
            img.put(p["file"], to=(right - fold, top + i, right - fold + i + 1, top + i + 1))
        # Window icon
        img = self.app_icon
        img.blank()
        img.put(p["accent"], to=(2, 7, 18, 11))
        img.put(p["accent"], to=(2, 10, 30, 27))
        img.put("#ffffff", to=(7, 21, 25, 23))
        img.put("#ffffff", to=(7, 16, 18, 18))

    def _build_header(self):
        header = ttk.Frame(self, style="App.TFrame")
        header.pack(fill=tk.X)

        titles = ttk.Frame(header, style="App.TFrame")
        titles.pack(side=tk.LEFT)
        ttk.Label(titles, text="Folder size", style="Title.TLabel").pack(anchor=tk.W)
        ttk.Label(titles, text="Find out what's taking up your disk space",
                  style="Subtitle.TLabel").pack(anchor=tk.W, pady=(2, 0))

        self.select_button = ttk.Button(header, text="Choose folder…", style="Accent.TButton",
                                        command=self.select_parent_node, cursor="hand2")
        self.select_button.pack(side=tk.RIGHT, padx=(8, 0))
        self.rescan_button = ttk.Button(header, text="⟳  Rescan", style="Ghost.TButton",
                                        command=self.rescan, cursor="hand2", state=tk.DISABLED)
        self.rescan_button.pack(side=tk.RIGHT, padx=(8, 0))
        self.theme_button = ttk.Button(header, style="Ghost.TButton",
                                       command=self.toggle_theme, cursor="hand2")
        self.theme_button.pack(side=tk.RIGHT)

    def _build_summary(self):
        card = ttk.Frame(self, style="Card.TFrame", padding=(18, 12))
        card.pack(fill=tk.X, pady=(18, 12))
        card.columnconfigure(0, weight=1)

        self.stat_values = {}
        for col, (key, label) in enumerate((("location", "LOCATION"),
                                            ("total", "TOTAL SIZE"),
                                            ("items", "ITEMS"))):
            cell = ttk.Frame(card, style="Surface.TFrame")
            cell.grid(row=0, column=col, sticky=tk.W, padx=(0 if col == 0 else 36, 0))
            ttk.Label(cell, text=label, style="StatLabel.TLabel").pack(anchor=tk.W)
            value = ttk.Label(cell, text="—", style="StatValue.TLabel")
            value.pack(anchor=tk.W, pady=(2, 0))
            self.stat_values[key] = value

    def _build_tree(self):
        card = ttk.Frame(self, style="Card.TFrame", padding=1)
        card.pack(fill=tk.BOTH, expand=True)
        card.rowconfigure(0, weight=1)
        card.columnconfigure(0, weight=1)

        self.treeview = ttk.Treeview(card, columns=["Size", "Share", "Percent"],
                                     selectmode="browse")
        tv = self.treeview
        tv.heading("#0", anchor=tk.W, command=lambda: self.set_sort("name"))
        tv.heading("Size", anchor=tk.E, command=lambda: self.set_sort("size"))
        tv.heading("Share", text="Share of parent", anchor=tk.W)
        tv.heading("Percent", text="", anchor=tk.E)
        tv.column("#0", width=380, minwidth=200, stretch=True)
        tv.column("Size", width=110, minwidth=90, anchor=tk.E, stretch=False)
        tv.column("Share", width=170, minwidth=120, anchor=tk.W, stretch=False)
        tv.column("Percent", width=70, minwidth=60, anchor=tk.E, stretch=False)
        tv.grid(row=0, column=0, sticky=tk.NSEW, padx=(6, 0), pady=6)
        self._update_headings()

        scrollbar = ttk.Scrollbar(card, orient=tk.VERTICAL, command=tv.yview,
                                  style="Slim.Vertical.TScrollbar")
        scrollbar.grid(row=0, column=1, sticky=tk.NS, padx=(4, 4), pady=6)
        tv.configure(yscrollcommand=scrollbar.set)

        tv.bind("<<TreeviewOpen>>", self._on_open)
        tv.bind("<<TreeviewSelect>>", lambda e: self._set_hover(None))
        tv.bind("<Motion>", self._on_motion)
        tv.bind("<Leave>", lambda e: self._set_hover(None))
        tv.bind("<Button-3>", self._on_context_menu)
        tv.bind("<Button-2>" if sys.platform == "darwin" else "<Control-Button-1>",
                self._on_context_menu)
        tv.bind("<Return>", lambda e: self._open_selected())

        self.empty_state = ttk.Frame(card, style="Surface.TFrame")
        self.empty_title = ttk.Label(self.empty_state, style="EmptyTitle.TLabel")
        self.empty_title.pack()
        self.empty_text = ttk.Label(self.empty_state, style="EmptyText.TLabel",
                                    justify=tk.CENTER)
        self.empty_text.pack(pady=(6, 14))
        self.empty_button = ttk.Button(self.empty_state, text="Choose folder…",
                                       style="Accent.TButton", cursor="hand2",
                                       command=self.select_parent_node)
        self.show_empty_state("No folder selected",
                              "Choose a folder to see how its space is distributed.\n"
                              f"Tip: press {'⌘' if sys.platform == 'darwin' else 'Ctrl+'}O at any time.")

    def show_empty_state(self, title, text, button=True):
        self.empty_title.configure(text=title)
        self.empty_text.configure(text=text)
        if button:
            self.empty_button.pack()
        else:
            self.empty_button.pack_forget()
        self.empty_state.place(relx=0.5, rely=0.5, anchor=tk.CENTER)

    def _build_footer(self):
        footer = ttk.Frame(self, style="App.TFrame")
        footer.pack(fill=tk.X, pady=(12, 0))
        self.status = ttk.Label(footer, text="Ready", style="Status.TLabel")
        self.status.pack(side=tk.LEFT)
        self.progress = SlimProgress(footer)

    def _build_menu(self):
        self.menu = tk.Menu(self.root, tearoff=0, relief=tk.FLAT, borderwidth=4,
                            activeborderwidth=0)
        self.menu.add_command(label="Open", command=self._open_selected)
        self.menu.add_command(label="Show in file manager", command=self._reveal_selected)
        self.menu.add_separator()
        self.menu.add_command(label="Copy path", command=self._copy_selected_path)

    # ---- theming -------------------------------------------------------- #

    def toggle_theme(self):
        self.theme_name = "light" if self.theme_name == "dark" else "dark"
        self.apply_theme()

    def apply_theme(self):
        p = PALETTES[self.theme_name]
        s = self.style
        self.root.configure(background=p["bg"])
        self.theme_button.configure(text="☀  Light" if self.theme_name == "dark" else "☾  Dark")
        self._draw_icons(p)

        s.configure(".", background=p["bg"], foreground=p["text"], bordercolor=p["border"],
                    lightcolor=p["bg"], darkcolor=p["bg"], troughcolor=p["bg"],
                    focuscolor=p["accent"], selectbackground=p["accent_soft"],
                    selectforeground=p["select_text"], font="TkDefaultFont")

        s.configure("App.TFrame", background=p["bg"])
        s.configure("Card.TFrame", background=p["surface"], relief=tk.SOLID, borderwidth=1,
                    bordercolor=p["border"], lightcolor=p["border"], darkcolor=p["border"])

        s.configure("Surface.TFrame", background=p["surface"], relief=tk.FLAT, borderwidth=0)
        s.configure("Title.TLabel", background=p["bg"], foreground=p["text"], font=self.font_title)
        s.configure("Subtitle.TLabel", background=p["bg"], foreground=p["muted"],
                    font=self.font_subtitle)
        s.configure("StatLabel.TLabel", background=p["surface"], foreground=p["muted"],
                    font=self.font_label)
        s.configure("StatValue.TLabel", background=p["surface"], foreground=p["text"],
                    font=self.font_value)
        s.configure("EmptyTitle.TLabel", background=p["surface"], foreground=p["text"],
                    font=self.font_empty_title)
        s.configure("EmptyText.TLabel", background=p["surface"], foreground=p["muted"])
        s.configure("Status.TLabel", background=p["bg"], foreground=p["muted"])

        flat = dict(relief=tk.FLAT, borderwidth=0, focusthickness=0, padding=(16, 8),
                    font=self.font_button)
        s.configure("Accent.TButton", background=p["accent"], foreground=p["accent_text"],
                    bordercolor=p["accent"], lightcolor=p["accent"], darkcolor=p["accent"],
                    **flat)
        s.map("Accent.TButton",
              background=[("disabled", p["border"]), ("pressed", p["accent_hover"]),
                          ("active", p["accent_hover"])],
              foreground=[("disabled", p["muted"])],
              bordercolor=[("disabled", p["border"]), ("active", p["accent_hover"])],
              lightcolor=[("disabled", p["border"]), ("active", p["accent_hover"])],
              darkcolor=[("disabled", p["border"]), ("active", p["accent_hover"])])

        s.configure("Ghost.TButton", background=p["button"], foreground=p["text"],
                    bordercolor=p["border"], lightcolor=p["button"], darkcolor=p["button"],
                    relief=tk.SOLID, borderwidth=1, focusthickness=0, padding=(14, 7),
                    font="TkDefaultFont")
        s.map("Ghost.TButton",
              background=[("pressed", p["button_hover"]), ("active", p["button_hover"])],
              foreground=[("disabled", p["muted"])],
              lightcolor=[("active", p["button_hover"])],
              darkcolor=[("active", p["button_hover"])])

        s.layout("Treeview", [("Treeview.treearea", {"sticky": "nswe"})])
        s.layout("Treeview.Item", [("Treeitem.padding", {"sticky": "nswe", "children": [
            ("Treeitem.indicator", {"side": "left", "sticky": ""}),
            ("Treeitem.image", {"side": "left", "sticky": ""}),
            ("Treeitem.text", {"side": "left", "sticky": ""})]})])
        s.configure("Treeview", background=p["surface"], fieldbackground=p["surface"],
                    foreground=p["text"], rowheight=self.row_height, borderwidth=0,
                    indent=self.icon_size + 4)
        s.configure("Treeview.Item", padding=(4, 0))
        s.map("Treeview",
              background=[("selected", p["accent_soft"])],
              foreground=[("selected", p["select_text"])])
        s.configure("Treeview.Heading", background=p["surface"], foreground=p["muted"],
                    font=self.font_heading, relief=tk.FLAT, borderwidth=0, padding=(8, 8),
                    bordercolor=p["surface"], lightcolor=p["surface"], darkcolor=p["surface"])
        s.map("Treeview.Heading",
              background=[("active", p["hover"])], foreground=[("active", p["text"])],
              lightcolor=[("active", p["hover"])], darkcolor=[("active", p["hover"])])

        s.layout("Slim.Vertical.TScrollbar", [
            ("Vertical.Scrollbar.trough", {"sticky": "ns", "children": [
                ("Vertical.Scrollbar.thumb", {"expand": "1", "sticky": "nswe"})]})])
        s.configure("Slim.Vertical.TScrollbar", background=p["border"], troughcolor=p["surface"],
                    bordercolor=p["surface"], lightcolor=p["border"], darkcolor=p["border"],
                    relief=tk.FLAT, borderwidth=0, arrowsize=8, gripcount=0)
        s.map("Slim.Vertical.TScrollbar",
              background=[("active", p["muted"])],
              lightcolor=[("active", p["muted"])], darkcolor=[("active", p["muted"])])

        self.progress.set_colors(p["border"], p["accent"])

        self.treeview.tag_configure("hover", background=p["hover"])
        self.treeview.tag_configure("muted", foreground=p["muted"])
        self.menu.configure(background=p["surface"], foreground=p["text"],
                            activebackground=p["accent"], activeforeground=p["accent_text"],
                            disabledforeground=p["muted"])
        self._apply_title_bar()

    def _apply_title_bar(self):
        if sys.platform != "win32":
            return
        try:
            import ctypes
            self.root.update_idletasks()
            hwnd = ctypes.windll.user32.GetParent(self.root.winfo_id())
            value = ctypes.c_int(1 if self.theme_name == "dark" else 0)
            for attribute in (20, 19):  # DWMWA_USE_IMMERSIVE_DARK_MODE (new, old)
                if ctypes.windll.dwmapi.DwmSetWindowAttribute(
                        hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value)) == 0:
                    break
        except Exception:
            pass

    # ---- tree contents -------------------------------------------------- #

    def _sorted(self, children):
        key, reverse = self.sort_by
        if key == "name":
            return sorted(children, key=lambda d: d.last_path.lower(), reverse=reverse)
        return sorted(children, key=lambda d: d.size, reverse=reverse)

    def _row_values(self, diro, parent_size):
        share = diro.size / parent_size if parent_size else 0.0
        filled = int(round(share * BAR_CELLS))
        bar = "█" * filled
        return [diro.norm_size, bar, f"{share * 100:.1f}%"]

    def _insert(self, parent_item, diro, parent_size):
        item = self.treeview.insert(
            parent_item, tk.END, text="  " + diro.last_path,
            image=self.icon_folder if diro.is_dir else self.icon_file,
            values=self._row_values(diro, parent_size))
        self.nodes[item] = diro
        if diro.subdirectories:
            self.treeview.insert(item, tk.END, iid=item + PLACEHOLDER, text="")
        return item

    def _populate(self, item):
        placeholder = item + PLACEHOLDER
        if not self.treeview.exists(placeholder):
            return
        self.treeview.delete(placeholder)
        diro = self.nodes[item]
        for child in self._sorted(diro.subdirectories):
            self._insert(item, child, diro.size)

    def _on_open(self, event):
        item = self.treeview.focus()
        if item in self.nodes:
            self._populate(item)

    def clear_tree(self):
        if self.parent_node is not None:
            self.treeview.delete(self.parent_node)
        self.parent_node = None
        self.nodes.clear()
        self.hover_item = None

    def set_parent_node(self, diro: Diro):
        self.clear_tree()
        if diro is None:
            print('ERROR: Required argument diro is None. Ensure you have enough permissions for reading selected directory')
            return
        self.empty_state.place_forget()
        self.parent_node = self._insert("", diro, diro.size)
        self._populate(self.parent_node)
        self.treeview.item(self.parent_node, open=True)
        self.treeview.selection_set(self.parent_node)
        self.treeview.focus(self.parent_node)

    def set_sort(self, key):
        current_key, reverse = self.sort_by
        if key == current_key:
            self.sort_by = (key, not reverse)
        else:
            self.sort_by = (key, key == "size")
        self._update_headings()
        self._resort("")

    def _resort(self, item):
        children = [c for c in self.treeview.get_children(item) if c in self.nodes]
        if not children:
            return
        key, reverse = self.sort_by
        if key == "name":
            children.sort(key=lambda c: self.nodes[c].last_path.lower(), reverse=reverse)
        else:
            children.sort(key=lambda c: self.nodes[c].size, reverse=reverse)
        for index, child in enumerate(children):
            self.treeview.move(child, item, index)
            self._resort(child)

    def _update_headings(self):
        key, reverse = self.sort_by
        arrow = " ↓" if reverse else " ↑"
        self.treeview.heading("#0", text="NAME" + (arrow if key == "name" else ""))
        self.treeview.heading("Size", text="SIZE" + (arrow if key == "size" else ""))
        self.treeview.heading("Share", text="SHARE OF PARENT")

    # ---- interactions --------------------------------------------------- #

    def _set_hover(self, item):
        if item == self.hover_item:
            return
        if self.hover_item and self.treeview.exists(self.hover_item):
            self.treeview.item(self.hover_item, tags=())
        self.hover_item = item
        if item and item not in self.treeview.selection():
            self.treeview.item(item, tags=("hover",))

    def _on_motion(self, event):
        item = self.treeview.identify_row(event.y)
        self._set_hover(item if item in self.nodes else None)

    def _on_context_menu(self, event):
        item = self.treeview.identify_row(event.y)
        if item not in self.nodes:
            return
        self._set_hover(None)
        self.treeview.selection_set(item)
        self.treeview.focus(item)
        try:
            self.menu.tk_popup(event.x_root, event.y_root)
        finally:
            self.menu.grab_release()

    def _selected_diro(self):
        selection = self.treeview.selection()
        return self.nodes.get(selection[0]) if selection else None

    def _open_selected(self):
        diro = self._selected_diro()
        if diro:
            open_path(diro.name)

    def _reveal_selected(self):
        diro = self._selected_diro()
        if not diro:
            return
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", diro.name])
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-R", diro.name])
        else:
            open_path(diro.name if diro.is_dir else os.path.dirname(diro.name))

    def _copy_selected_path(self):
        diro = self._selected_diro()
        if diro:
            self.root.clipboard_clear()
            self.root.clipboard_append(diro.name)
            self.status.configure(text=f"Copied {shorten_middle(diro.name, 80)}")

    # ---- scanning ------------------------------------------------------- #

    def select_parent_node(self):
        if self.p1 is not None:
            return
        directory = filedialog.askdirectory(parent=self.root)
        if not directory:
            return
        self.start_scan(directory)

    def rescan(self):
        if self.p1 is None and self.current_dir:
            self.start_scan(self.current_dir)

    def start_scan(self, directory):
        self.current_dir = directory
        self.scan_started = time.monotonic()
        self.select_button.config(state=tk.DISABLED)
        self.rescan_button.config(state=tk.DISABLED)
        self.stat_values["location"].configure(text=shorten_middle(os.path.normpath(directory), 60))
        self.stat_values["total"].configure(text="…")
        self.stat_values["items"].configure(text="…")
        self.status.configure(text=f"Scanning {shorten_middle(directory, 80)}…")
        self.progress.pack(side=tk.RIGHT)
        if self.parent_node is None:
            self.show_empty_state("Scanning…", "This may take a while for large folders.",
                                  button=False)
        self.progress.start(DELAY_PROGRESS)
        self.p1 = Process(target=check_size, args=(multi_queue, directory, True), daemon=True)
        self.p1.start()
        self.after(DELAY_CHECK_END_PROCESS, self.checkProcessFinish)

    def checkProcessFinish(self):
        if multi_queue.empty():
            if self.p1.is_alive() or not multi_queue.empty():
                self.after(DELAY_CHECK_END_PROCESS, self.checkProcessFinish)
                return
            self._finish_scan(None)
        else:
            self._finish_scan(multi_queue.get(0))

    def _finish_scan(self, diro):
        self.p1 = None
        self.progress.stop()
        self.progress.pack_forget()
        self.select_button.config(state=tk.NORMAL)
        self.rescan_button.config(state=tk.NORMAL)
        self.set_parent_node(diro)
        if diro is None:
            self.stat_values["total"].configure(text="—")
            self.stat_values["items"].configure(text="—")
            self.status.configure(text="Couldn't read that folder. Check that you have permission to access it.")
            self.show_empty_state("Couldn't read that folder",
                                  "Make sure you have permission to access it, then try again.")
            return
        folders, files = self._count(diro)
        self.stat_values["total"].configure(text=diro.norm_size)
        self.stat_values["items"].configure(text=f"{folders:,} folders · {files:,} files")
        elapsed = time.monotonic() - self.scan_started
        self.status.configure(text=f"Scan finished in {elapsed:.1f} s  ·  Right-click an item for more options")

    @staticmethod
    def _count(diro):
        folders = files = 0
        stack = [diro]
        while stack:
            d = stack.pop()
            if d.is_dir:
                folders += 1
                stack.extend(d.subdirectories)
            else:
                files += 1
        return folders - 1, files


def enable_high_dpi():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass


if __name__ == '__main__':
    freeze_support()
    enable_high_dpi()
    root = tk.Tk()
    app = TreeApp(root)
    app.mainloop()
