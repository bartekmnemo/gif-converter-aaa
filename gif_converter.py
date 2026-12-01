#!/usr/bin/env python3
"""GIF Converter AAA desktop application."""
import base64
import json
import math
import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from dataclasses import dataclass
from pathlib import Path
from tkinter import filedialog, messagebox, ttk
from typing import Optional

from gif_engine import FLAGS, Conversion, clip_bounds, dims, executable, preview_frame, probe
from gif_style import apply_style


FIT_MODES = ('Proporcjonalnie (max)', 'Wypełnij (przytnij)', 'Dopasuj (czarne pasy)', 'Rozciągnij')
PALETTES = ('Cały film', 'Ruchome obszary', 'Każda klatka')
DITHERS = {
    'Naturalny (Sierra Lite)': 'sierra2_4a', 'Sierra': 'sierra2',
    'Floyd–Steinberg': 'floyd_steinberg', 'Bayer': 'bayer', 'Wyłączony': 'none',
}
LOOPS = {'Bez końca': 0, 'Raz': -1, '2 odtworzenia': 1, '3 odtworzenia': 2, '5 odtworzeń': 4}
DEFAULTS = {
    'width': '', 'height': '', 'fps': '15', 'limit': '', 'folder': '',
    'fit': FIT_MODES[0], 'palette': PALETTES[0], 'colors': '256',
    'dither': next(iter(DITHERS)), 'loop': next(iter(LOOPS)),
}
PRESETS = {
    'Standardowy': ('640', '15', 'Naturalny (Sierra Lite)', False),
    'Mały plik': ('480', '12', 'Bayer', False),
    'Wysoka jakość': ('960', '20', 'Naturalny (Sierra Lite)', False),
    'Pełna rozdzielczość': ('', '15', 'Naturalny (Sierra Lite)', False),
    'Pixel art': ('', '12', 'Wyłączony', True),
}
SUPPORTED = '*.mp4 *.mov *.mkv *.avi *.webm *.m4v *.wmv *.mpeg *.mpg *.gif *.m2ts *.mts'
WAITING_FOR_FFMPEG = 'Brak FFmpeg'
BUNDLED_SOURCE = Path(__file__).resolve().parent / 'notices' / 'FFmpeg-and-zlib-source.zip'


@dataclass
class Clip:
    path: Path
    info: Optional[dict] = None
    start: str = '0'
    end: str = ''
    position: float = 0.0
    status: str = 'Odczyt…'
    output: Optional[Path] = None
    detail: str = ''


def preference_path():
    base = os.environ.get('LOCALAPPDATA') or os.environ.get('XDG_CONFIG_HOME') or Path.home() / '.config'
    return Path(base) / 'GIF Converter AAA' / 'preferences.json'


def system_theme():
    if os.name == 'nt':
        import winreg
        try:
            path = r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize'
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, path) as key:
                return 'light' if winreg.QueryValueEx(key, 'AppsUseLightTheme')[0] else 'dark'
        except OSError:
            pass
    return 'dark'


def read_preferences():
    try:
        data = json.loads(preference_path().read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def format_time(value):
    if value is None:
        return '—'
    total_ms = round(value * 1000)
    minutes, rest = divmod(total_ms, 60_000)
    hours, minutes = divmod(minutes, 60)
    seconds, ms = divmod(rest, 1000)
    time = f'{minutes:02}:{seconds:02}'
    if hours:
        time = f'{hours}:{time}'
    return f'{time}.{ms:03}'


def trim_text(value):
    return f'{value:.6f}'.rstrip('0').rstrip('.') or '0'


def format_size(size):
    return (f'{size / 1_000_000:.2f} MB' if size >= 1_000_000
            else f'{size / 1000:.1f} kB').replace('.', ',')


class App:
    def __init__(self, root, inputs=()):
        self.root = root
        root.title('GIF Converter AAA')
        root.minsize(890, 685)
        root.geometry(f"{min(1200, root.winfo_screenwidth() - 70)}x{min(870, root.winfo_screenheight() - 100)}")
        self.events = queue.Queue()
        self.probe_jobs = queue.Queue()
        self.cancel = threading.Event()
        self.running = False
        self.closing = False
        self.checking_dependencies = False
        self.dependency_timer = None
        self.clips = {}
        self.paths = set()
        self.next_id = 0
        self.current_id = None
        self.drop_target = None
        self.preview_busy = False
        self.preview_pending = False
        self.preview_timer = None
        self.titlebar_timer = None
        self.preview_version = 0
        self.preview_size = None
        self.photo = None
        self.loading_trim = False
        self.advanced = None
        self.activity_window = None
        self.activity_view = None
        self.activity = []
        self.export_controls = []
        self.trim_controls = []
        self.pref = read_preferences()
        self.theme = self.pref.get('theme', 'system')
        if self.theme not in ('system', 'dark', 'light'):
            self.theme = 'system'
        self.mode = system_theme() if self.theme == 'system' else self.theme
        self.setting_preset = True
        self.vars = {key: tk.StringVar(value=value) for key, value in DEFAULTS.items()}
        self.pixel = tk.BooleanVar()
        self.preset = tk.StringVar(value='Standardowy')
        self.folder_label = tk.StringVar(value='Obok filmu źródłowego')
        self.theme_label = tk.StringVar()
        self.drop_hint = tk.StringVar(value='Dodaj pliki wideo do kolejki.')
        self.queue_total = tk.StringVar(value='0 plików')
        self.preview_name = tk.StringVar(value='Wybierz film z kolejki')
        self.preview_info = tk.StringVar(value='Tu pojawi się podgląd i przycinanie.')
        self.position_label = tk.StringVar(value='—')
        self.range_message = tk.StringVar()
        self.start_var = tk.StringVar(value='0')
        self.end_var = tk.StringVar()
        self.export_summary = tk.StringVar()
        self.status = tk.StringVar(value='Dodaj pierwszy film, aby rozpocząć.')
        self.batch_status = tk.StringVar(value='Kolejka')
        self.file_status = tk.StringVar(value='Bieżący plik')
        self.batch_progress = tk.DoubleVar()
        self.file_progress = tk.DoubleVar()
        self.range_pos = tk.DoubleVar()
        self.ffmpeg, self.ffprobe = self.find_dependencies()
        self.colors = apply_style(root, self.mode)
        self.icon = self.create_icon()
        root.iconphoto(True, self.icon)
        self.build()
        self.apply_preset()
        self.restore_export()
        self.set_theme(self.theme, save=False)
        for key in ('width', 'height', 'fps'):
            self.vars[key].trace_add('write', self.export_changed)
        self.start_var.trace_add('write', self.trim_changed)
        self.end_var.trace_add('write', self.trim_changed)
        self.bind_shortcuts()
        self.refresh_actions()
        self.refresh_dependencies()
        self.draw_preview('Wybierz film z kolejki')
        threading.Thread(target=self.probe_loop, daemon=True).start()
        root.protocol('WM_DELETE_WINDOW', self.close)
        self.poll_timer = root.after(45, self.poll)
        self.system_theme_timer = root.after(1600, self.sync_system_theme)
        root.bind('<Map>', self.theme_window_mapped, add='+')
        root.bind('<Map>', self.enable_drop, add='+')
        self.input_timer = root.after_idle(self.load_files, inputs) if inputs else None

    def card(self, parent, padding=16):
        return ttk.Frame(parent, style='Card.TFrame', padding=padding)

    def create_icon(self):
        icon = tk.PhotoImage(master=self.root, width=32, height=32)
        icon.put('#5141b7', to=(4, 2, 28, 30))
        icon.put('#5141b7', to=(2, 4, 30, 28))
        icon.put('#d6d1ff', to=(7, 9, 25, 23))
        icon.put('#5141b7', to=(9, 11, 23, 21))
        for offset in range(7):
            half_height = round((7 - offset) / 2)
            icon.put('#ffffff', to=(13 + offset, 16 - half_height, 14 + offset, 17 + half_height))
        return icon

    def label(self, parent, text=None, variable=None, style='TLabel', **kwargs):
        options = {'textvariable': variable} if variable is not None else {'text': text}
        return ttk.Label(parent, style=style, **options, **kwargs)

    def build(self):
        main = ttk.Frame(self.root, style='App.TFrame', padding=(22, 14, 22, 16))
        main.pack(fill='both', expand=True)
        main.columnconfigure(0, weight=1)
        main.rowconfigure(1, weight=1)

        header = ttk.Frame(main, style='App.TFrame')
        header.grid(row=0, column=0, sticky='ew', pady=(0, 13))
        self.label(header, 'GIF Converter AAA', style='Title.TLabel').pack(anchor='w')
        self.label(header, 'Konwersja wideo do GIF na tym komputerze', style='Subtitle.TLabel').pack(anchor='w')
        header_actions = ttk.Frame(header, style='App.TFrame')
        header_actions.place(relx=1, rely=.5, anchor='e')
        theme_btn = ttk.Menubutton(header_actions, textvariable=self.theme_label)
        theme_btn.pack(side='left', padx=(0, 7))
        self.theme_menu = tk.Menu(theme_btn, tearoff=False)
        for key, title in [('system', 'Zgodny z systemem'), ('light', 'Jasny'), ('dark', 'Ciemny')]:
            self.theme_menu.add_command(label=title, command=lambda mode=key: self.set_theme(mode))
        theme_btn.configure(menu=self.theme_menu)
        self.dep_btn = ttk.Button(header_actions, text='FFmpeg', command=self.choose_ffmpeg)
        self.dep_btn.pack(side='left')

        workspace = ttk.Frame(main, style='App.TFrame')
        workspace.grid(row=1, column=0, sticky='nsew')
        workspace.rowconfigure(0, weight=1)
        workspace.columnconfigure(0, weight=2, minsize=320)
        workspace.columnconfigure(1, weight=3, minsize=460)
        left = self.card(workspace)
        left.grid(row=0, column=0, sticky='nsew', padx=(0, 8))
        right = self.card(workspace)
        right.grid(row=0, column=1, sticky='nsew', padx=(8, 0))
        self.build_queue(left)
        self.build_preview(right)

        export = self.card(main, (16, 11, 16, 12))
        export.grid(row=2, column=0, sticky='ew', pady=(14, 10))
        self.build_export(export)
        footer = self.card(main, (16, 10, 16, 10))
        footer.grid(row=3, column=0, sticky='ew')
        self.build_progress(footer)

    def build_queue(self, frame):
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(3, weight=1)
        top = self.card(frame, 0)
        top.grid(row=0, column=0, sticky='ew')
        self.label(top, 'Kolejka', style='Section.TLabel').pack(side='left')
        self.label(top, variable=self.queue_total, style='Muted.TLabel').pack(side='right')
        self.label(frame, variable=self.drop_hint, style='Muted.TLabel').grid(
            row=1, column=0, sticky='w', pady=(2, 8))

        bar = self.card(frame, 0)
        bar.grid(row=2, column=0, sticky='ew', pady=(0, 8))
        self.add_btn = ttk.Button(bar, text='Dodaj filmy…', width=0, command=self.add_files)
        self.remove_btn = ttk.Button(bar, text='Usuń', width=0, command=self.remove_files)
        self.clear_btn = ttk.Button(bar, text='Wyczyść', width=0, command=self.clear_files)
        self.wrap_actions(bar, (self.add_btn, self.remove_btn, self.clear_btn))
        table = self.card(frame, 0)
        table.grid(row=3, column=0, sticky='nsew')
        self.tree = ttk.Treeview(table, columns=('file', 'duration', 'state'), show='headings',
                                 selectmode='extended', height=4)
        for column, title, width, minimum in [('file', 'Plik', 170, 90), ('duration', 'Czas', 78, 64),
                                               ('state', 'Stan', 86, 80)]:
            self.tree.heading(column, text=title, anchor='w' if column == 'file' else 'center')
            self.tree.column(column, width=width, minwidth=minimum, stretch=False,
                             anchor='w' if column == 'file' else 'center')
        scroll = ttk.Scrollbar(table, orient='vertical', command=self.tree.yview)
        scroll.pack(side='right', fill='y')
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.bind('<Configure>', self.resize_table)
        self.tree.bind('<<TreeviewSelect>>', self.selection_changed)
        self.tree.bind('<Double-1>', self.double_click)
        self.tree.bind('<Delete>', lambda _: self.remove_files())
        self.empty = self.label(table, 'Kolejka jest pusta', style='Muted.TLabel')
        self.empty.bind('<Button-1>', lambda _: self.add_files())
        bottom = self.card(frame, 0)
        bottom.grid(row=4, column=0, sticky='ew', pady=(8, 0))
        self.open_btn = ttk.Button(bottom, text='Otwórz GIF', width=0, command=self.open_output)
        self.folder_btn = ttk.Button(bottom, text='Pokaż w folderze', width=0,
                                     command=lambda: self.open_output(reveal=True))
        self.detail_btn = ttk.Button(bottom, text='Szczegóły', width=0, command=self.open_detail)
        self.wrap_actions(bottom, (self.open_btn, self.folder_btn, self.detail_btn))

    def wrap_actions(self, frame, buttons):
        gap = 6
        columns = 0

        def place_buttons(available):
            nonlocal columns
            first, second, third = (button.winfo_reqwidth() for button in buttons)
            if available >= first + second + third + 2 * gap:
                count = 3
            elif available >= max(first, third) + second + gap:
                count = 2
            else:
                count = 1
            if count == columns:
                return
            columns = count
            for index, button in enumerate(buttons):
                row, column = divmod(index, count)
                button.grid(row=row, column=column, sticky='w',
                            padx=(gap if column else 0, 0), pady=(gap if row else 0, 0))

        place_buttons(float('inf'))
        frame.bind('<Configure>', lambda event: place_buttons(event.width))

    def resize_table(self, event):
        fixed = self.tree.column('duration', 'width') + self.tree.column('state', 'width')
        self.tree.column('file', width=max(90, event.width - fixed - 4))

    def build_preview(self, frame):
        frame.columnconfigure(0, weight=1)
        frame.rowconfigure(2, weight=1)
        self.preview_title = self.label(frame, variable=self.preview_name, style='Section.TLabel',
                                        width=1, anchor='w')
        self.preview_title.grid(row=0, column=0, sticky='ew')
        self.preview_meta = self.label(frame, variable=self.preview_info, style='Muted.TLabel',
                                       width=1, anchor='w')
        self.preview_meta.grid(row=1, column=0, sticky='ew', pady=(2, 8))
        self.canvas = tk.Canvas(frame, width=420, height=120, highlightthickness=0, takefocus=False)
        self.canvas.grid(row=2, column=0, sticky='nsew')
        self.canvas.bind('<Configure>', self.resize_preview)
        timeline = self.card(frame, 0)
        timeline.grid(row=3, column=0, sticky='ew', pady=(7, 0))
        timeline.columnconfigure(0, weight=1)
        self.range_band = tk.Canvas(timeline, height=4, highlightthickness=0, takefocus=False)
        self.range_band.grid(row=0, column=0, sticky='ew', padx=(3, 13), pady=(0, 2))
        self.range_band.bind('<Configure>', lambda _: self.draw_range_band())
        self.slider = ttk.Scale(timeline, from_=0, to=1, variable=self.range_pos,
                                command=self.seek)
        self.slider.grid(row=1, column=0, sticky='ew', padx=(0, 10))
        for key, delta in [('Left', -.25), ('Right', .25), ('Shift-Left', -1), ('Shift-Right', 1)]:
            self.slider.bind(f'<{key}>', lambda _, step=delta: self.seek_step(step))
        self.label(timeline, variable=self.position_label, style='Value.TLabel', width=12,
                   anchor='e').grid(row=0, column=1, rowspan=2)
        range_form = self.card(frame, 0)
        range_form.grid(row=4, column=0, sticky='ew', pady=(7, 0))
        self.label(range_form, 'Początek').grid(row=0, column=0, sticky='w')
        self.start_entry = ttk.Entry(range_form, textvariable=self.start_var, width=10)
        self.start_entry.grid(row=0, column=1, padx=(5, 6), sticky='w')
        self.label(range_form, 'Koniec').grid(row=0, column=2, sticky='w')
        self.end_entry = ttk.Entry(range_form, textvariable=self.end_var, width=10)
        self.end_entry.grid(row=0, column=3, padx=(5, 6), sticky='w')
        trim_actions = self.card(frame, 0)
        trim_actions.grid(row=5, column=0, sticky='ew', pady=(6, 0))
        self.mark_start = ttk.Button(trim_actions, text='Ustaw początek', width=0,
                                     command=lambda: self.set_boundary('start'))
        self.mark_end = ttk.Button(trim_actions, text='Ustaw koniec', width=0,
                                   command=lambda: self.set_boundary('end'))
        self.reset_trim = ttk.Button(trim_actions, text='Cały film', width=0, command=self.reset_range)
        self.wrap_actions(trim_actions, (self.mark_start, self.mark_end, self.reset_trim))
        self.trim_controls = [self.slider, self.start_entry, self.end_entry, self.reset_trim,
                              self.mark_start, self.mark_end]
        self.range_label = self.label(frame, variable=self.range_message, style='Muted.TLabel',
                                      width=1, anchor='w')
        self.range_label.grid(row=6, column=0, sticky='ew', pady=(6, 0))

    def build_export(self, frame):
        for index, weight in [(0, 3), (1, 1), (2, 1), (3, 1), (4, 1)]:
            frame.columnconfigure(index, weight=weight, uniform='export')
        self.label(frame, 'Eksport', style='Section.TLabel').grid(row=0, column=0, sticky='w', pady=(0, 4))
        self.label(frame, variable=self.export_summary, style='Muted.TLabel', anchor='e').grid(
            row=0, column=1, columnspan=5, sticky='e')
        options = [('Preset', self.preset, tuple(PRESETS) + ('Własny',), 19),
                   ('Szer. (px)', self.vars['width'], None, 7),
                   ('Wys. (px)', self.vars['height'], None, 7),
                   ('Klatki/s', self.vars['fps'], None, 7),
                   ('Limit (MB)', self.vars['limit'], None, 8)]
        for col, (title, var, values, width) in enumerate(options):
            self.label(frame, title, style='Muted.TLabel').grid(row=1, column=col, sticky='w')
            if values:
                entry = ttk.Combobox(frame, textvariable=var, values=values, state='readonly', width=width)
                entry.bind('<<ComboboxSelected>>', self.apply_preset)
                state = 'readonly'
            else:
                entry = ttk.Entry(frame, textvariable=var, width=width)
                state = 'normal'
            entry.grid(row=2, column=col, sticky='ew', padx=(0, 10), pady=(2, 6))
            self.export_controls.append((entry, state))
        advanced = ttk.Button(frame, text='Zaawansowane…', command=self.open_advanced)
        advanced.grid(row=2, column=5, sticky='e', pady=(2, 6))
        self.export_controls.append((advanced, 'normal'))
        folder_row = self.card(frame, 0)
        folder_row.grid(row=3, column=0, columnspan=6, sticky='ew')
        self.label(folder_row, 'Zapis', style='Value.TLabel').pack(side='left', padx=(0, 8))
        self.label(folder_row, variable=self.folder_label, style='Muted.TLabel', width=1,
                   anchor='w').pack(side='left', fill='x', expand=True)
        folder_reset = ttk.Button(folder_row, text='Obok źródła', command=lambda: self.set_folder(''))
        folder_reset.pack(side='right')
        folder_choose = ttk.Button(folder_row, text='Wybierz folder…', command=self.choose_folder)
        folder_choose.pack(side='right', padx=(6, 6))
        self.export_controls.extend([(folder_choose, 'normal'), (folder_reset, 'normal')])

    def build_progress(self, frame):
        frame.columnconfigure(1, weight=1)
        self.go_btn = ttk.Button(frame, text='Konwertuj kolejkę', style='Accent.TButton', command=self.start)
        self.go_btn.grid(row=0, column=0, rowspan=2, sticky='w', padx=(0, 15))
        self.label(frame, variable=self.status, width=1, anchor='w').grid(
            row=0, column=1, columnspan=2, sticky='ew', padx=(0, 12))
        self.stop_btn = ttk.Button(frame, text='Anuluj', command=self.request_cancel)
        self.stop_btn.grid(row=0, column=3, rowspan=2, sticky='e', padx=(0, 6))
        self.activity_btn = ttk.Button(frame, text='Dziennik', command=self.open_activity)
        self.activity_btn.grid(row=0, column=4, rowspan=2, sticky='e')
        progress = self.card(frame, 0)
        progress.grid(row=1, column=1, columnspan=2, sticky='ew', padx=(0, 12), pady=(3, 0))
        for col, (label, var) in enumerate([(self.batch_status, self.batch_progress),
                                             (self.file_status, self.file_progress)]):
            progress.columnconfigure(col, weight=1, uniform='bars')
            self.label(progress, variable=label, style='Muted.TLabel', width=1,
                       anchor='w').grid(row=0, column=col, sticky='ew', padx=(0, 12 if col == 0 else 0))
            track = self.card(progress, 0)
            track.configure(height=9)
            track.grid(row=1, column=col, sticky='ew', pady=(2, 0), padx=(0, 12 if col == 0 else 0))
            bar = ttk.Progressbar(track, variable=var, maximum=100, length=80)
            bar.place(x=0, y=0, relwidth=1, relheight=1)
            if col == 1:
                self.phase_bar = bar

    def bind_shortcuts(self):
        self.root.bind('<Control-o>', lambda _: self.add_files())
        self.root.bind('<Control-Return>', lambda _: self.start())
        self.root.bind('<Escape>', lambda _: self.request_cancel())
        self.root.bind('<F5>', lambda _: self.request_preview())

    def set_theme(self, theme, save=True):
        self.theme = theme
        self.mode = system_theme() if theme == 'system' else theme
        self.colors = apply_style(self.root, self.mode)
        self.theme_label.set({'system': 'Motyw: systemowy', 'dark': 'Motyw: ciemny',
                              'light': 'Motyw: jasny'}[theme])
        self.theme_menu.configure(background=self.colors['surface'], foreground=self.colors['text'],
                                  activebackground=self.colors['select'], activeforeground=self.colors['text'])
        self.canvas.configure(background=self.colors['canvas'])
        self.canvas.itemconfigure('caption', fill=self.colors['muted'])
        self.draw_range_band()
        self.tree.tag_configure('ready', foreground=self.colors['success'])
        self.tree.tag_configure('failed', foreground=self.colors['danger'])
        if self.activity_window and self.activity_window.winfo_exists():
            self.activity_window.configure(background=self.colors['bg'])
            self.style_activity()
        if self.advanced and self.advanced.winfo_exists():
            self.advanced.configure(background=self.colors['bg'])
        self.schedule_titlebar_refresh()
        if save:
            self.save_preferences(theme=theme)

    def sync_system_theme(self):
        if self.theme == 'system' and system_theme() != self.mode:
            self.set_theme('system', save=False)
        self.system_theme_timer = self.root.after(1600, self.sync_system_theme)

    def theme_window_mapped(self, event):
        if event.widget in (self.root, self.advanced, self.activity_window):
            self.schedule_titlebar_refresh()

    def schedule_titlebar_refresh(self):
        if os.name == 'nt' and self.titlebar_timer is None:
            # Let the theme menu close and the Win32 wrapper finish mapping first.
            self.titlebar_timer = self.root.after_idle(self.theme_open_windows)

    def theme_open_windows(self):
        self.titlebar_timer = None
        for window in (self.root, self.activity_window, self.advanced):
            if window is not None:
                self.theme_titlebar(window)

    def theme_titlebar(self, window):
        if os.name != 'nt' or not window.winfo_exists() or not window.winfo_ismapped():
            return
        try:
            window.wm_attributes('-appearance', self.mode)
            return
        except tk.TclError:
            pass  # Older Tk versions do not expose Windows window appearance.
        from gif_windows import set_titlebar_theme
        try:
            set_titlebar_theme(window.winfo_id(), self.mode == 'dark')
        except (OSError, AttributeError):
            pass

    def save_preferences(self, **updates):
        self.pref.update(updates)
        path = preference_path()
        temporary = None
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent, delete=False) as file:
                temporary = Path(file.name)
                json.dump(self.pref, file, ensure_ascii=False)
            temporary.replace(path)
        except OSError as error:
            self.log(f'Ustawienia nie zostały zapisane: {error}')
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    pass

    def refresh_dependencies(self):
        if not (self.ffmpeg and self.ffprobe):
            if getattr(sys, 'frozen', False):
                self.status.set('Brak FFmpeg. Użyj pełnej paczki Windows lub wskaż ffmpeg.exe.')
            else:
                self.status.set('Brak FFmpeg. Uruchom INSTALL.bat lub wskaż ffmpeg.exe.')
            self.dep_btn.configure(text='Ustaw FFmpeg…')
            self.schedule_dependency_detection()
        else:
            self.dep_btn.configure(text='FFmpeg')
        self.refresh_actions()

    def find_dependencies(self):
        saved = self.pref.get('ffmpeg')
        ffmpeg = saved if isinstance(saved, str) and Path(saved).is_file() else executable('ffmpeg')
        partner = self.adjacent_probe(Path(ffmpeg)) if ffmpeg else None
        return ffmpeg, partner or executable('ffprobe')

    def schedule_dependency_detection(self):
        if self.dependency_timer is None and any(
                clip.status == WAITING_FOR_FFMPEG for clip in self.clips.values()):
            self.dependency_timer = self.root.after(2000, self.retry_dependency_detection)

    def retry_dependency_detection(self):
        self.dependency_timer = None
        if self.ffmpeg and self.ffprobe:
            return
        if not self.checking_dependencies and self.detect_dependencies():
            return
        self.schedule_dependency_detection()

    def detect_dependencies(self):
        ffmpeg, ffprobe = self.find_dependencies()
        if not (ffmpeg and ffprobe):
            return False
        self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
        self.use_dependencies()
        return True

    def use_dependencies(self):
        started = False
        for row, clip in self.clips.items():
            if clip.status == WAITING_FOR_FFMPEG:
                clip.status = 'Odczyt…'
                self.update_row(row)
                self.probe_jobs.put((row, clip.path, self.ffprobe))
                started = True
        if started:
            self.show_selection()
            self.status.set('Odczytywanie informacji o plikach…')
        else:
            self.status.set('FFmpeg i FFprobe są gotowe.')
            self.request_preview()
        self.refresh_dependencies()

    def adjacent_probe(self, ffmpeg):
        path = ffmpeg.with_name('ffprobe.exe' if os.name == 'nt' else 'ffprobe')
        return str(path) if path.is_file() else None

    def choose_ffmpeg(self):
        if self.running or self.checking_dependencies:
            return
        if not (self.ffmpeg and self.ffprobe) and self.detect_dependencies():
            return
        path = filedialog.askopenfilename(parent=self.root, title='Wskaż program FFmpeg',
                                          filetypes=[('FFmpeg', 'ffmpeg.exe ffmpeg'), ('Wszystkie pliki', '*')])
        if not path:
            return
        partner = self.adjacent_probe(Path(path)) or executable('ffprobe')
        if not partner:
            messagebox.showerror('FFmpeg', 'Umieść ffprobe.exe w tym samym folderze co ffmpeg.exe.',
                                 parent=self.root)
            return
        self.checking_dependencies = True
        self.refresh_actions()
        self.status.set('Sprawdzanie narzędzi FFmpeg…')
        threading.Thread(target=self.check_dependencies, args=(path, partner), daemon=True).start()

    def check_dependencies(self, ffmpeg, ffprobe):
        problem = None
        for program, expected in [(ffmpeg, b'ffmpeg version'), (ffprobe, b'ffprobe version')]:
            try:
                result = subprocess.run([program, '-version'], capture_output=True, timeout=8, creationflags=FLAGS)
                if result.returncode or not result.stdout.startswith(expected):
                    problem = f'Wybrany program nie jest prawidłowym narzędziem {expected.split()[0].decode()}.'
                    break
            except (OSError, subprocess.SubprocessError) as error:
                problem = str(error)
                break
        self.events.put(('dependencies', (ffmpeg, ffprobe, problem)))

    def enable_drop(self, event):
        if os.name != 'nt' or event.widget is not self.root or self.drop_target is not None:
            return
        try:
            from gif_windows import FileDrop
            self.drop_target = FileDrop(self.root.winfo_id(), self.events)
        except OSError as error:
            self.log(str(error))
        else:
            self.drop_hint.set('Przeciągnij tu pliki z Eksploratora lub je wybierz.')

    def add_files(self):
        if self.running:
            return
        paths = filedialog.askopenfilenames(parent=self.root, title='Dodaj filmy do kolejki',
                                            filetypes=[('Filmy i animacje', SUPPORTED), ('Wszystkie pliki', '*')])
        self.load_files(paths)

    def load_files(self, paths):
        if not paths or self.running:
            if paths:
                self.status.set('Poczekaj na zakończenie konwersji, aby dodać pliki.')
            return
        if not (self.ffmpeg and self.ffprobe) and not self.checking_dependencies:
            self.detect_dependencies()
        ready = bool(self.ffmpeg and self.ffprobe)
        added = []
        for raw in paths:
            try:
                path = Path(raw).resolve(strict=True)
                if not path.is_file():
                    self.log(f'{path.name}: wybierz plik wideo.')
                    continue
            except (OSError, ValueError) as error:
                self.log(f'{raw}: {error}')
                continue
            if path in self.paths:
                continue
            self.next_id += 1
            row = str(self.next_id)
            self.paths.add(path)
            clip = self.clips[row] = Clip(path)
            if not ready:
                clip.status = WAITING_FOR_FFMPEG
            self.tree.insert('', 'end', iid=row, values=(clip.path.name, '—', clip.status))
            if ready:
                self.probe_jobs.put((row, path, self.ffprobe))
            added.append(row)
        if added:
            if not self.tree.selection():
                self.tree.selection_set(added[0])
                self.tree.see(added[0])
            if ready:
                self.status.set('Odczytywanie informacji o plikach…')
        elif ready:
            self.status.set('Brak nowych plików do dodania.')
        self.refresh_dependencies()

    def probe_loop(self):
        while True:
            job = self.probe_jobs.get()
            if job is None:
                return
            row, path, ffprobe = job
            try:
                info = probe(path, ffprobe)
                self.events.put(('probe', (row, info, '')))
            except Exception as error:
                self.events.put(('probe', (row, None, str(error))))

    def update_row(self, row):
        clip = self.clips[row]
        duration = format_time(clip.info['duration']) if clip.info else '—'
        tag = 'ready' if clip.status == 'Zapisano' else 'failed' if clip.status == 'Błąd' else ''
        self.tree.item(row, values=(clip.path.name, duration.removesuffix('.000'), clip.status),
                       tags=(tag,) if tag else ())

    def remove_files(self):
        self.remove_rows(self.tree.selection())

    def clear_files(self):
        self.remove_rows(tuple(self.clips))

    def remove_rows(self, rows):
        if self.running:
            return
        for row in rows:
            self.paths.discard(self.clips.pop(row).path)
            self.tree.delete(row)
        if self.clips and not self.tree.selection():
            self.tree.selection_set(next(iter(self.clips)))
        self.selection_changed()
        self.status.set('Kolejka jest gotowa.' if self.clips else 'Dodaj pierwszy film, aby rozpocząć.')

    def selected(self):
        return self.clips.get(self.current_id)

    def selection_changed(self, _event=None):
        selection = self.tree.selection()
        row = selection[0] if selection else None
        if row != self.current_id:
            self.current_id = row
            self.show_selection()
        self.refresh_actions()

    def show_selection(self):
        clip = self.selected()
        self.loading_trim = True
        try:
            self.start_var.set(clip.start if clip else '0')
            self.end_var.set(clip.end if clip else '')
            duration = clip.info['duration'] if clip and clip.info else None
            self.slider.configure(to=duration or 1)
            self.range_pos.set(clip.position if clip else 0)
        finally:
            self.loading_trim = False
        self.preview_name.set(clip.path.name if clip else 'Wybierz film z kolejki')
        if clip and clip.info:
            info = clip.info
            self.preview_info.set(f"{info['w']} × {info['h']} px   ·   {info['fps']:.2f} kl./s   ·   {format_time(duration)}")
            self.position_label.set(format_time(clip.position))
            self.draw_preview('Ładowanie klatki…')
            self.request_preview()
        else:
            if not clip:
                message = 'Wybierz film z kolejki'
                info_text = 'Tu pojawi się podgląd i przycinanie.'
            elif clip.status == WAITING_FOR_FFMPEG:
                message = 'Podgląd będzie dostępny po ustawieniu FFmpeg'
                info_text = 'Plik jest w kolejce. Do odczytu potrzebne są FFmpeg i FFprobe.'
            elif clip.detail:
                message = 'Brak podglądu'
                info_text = 'Nie można odczytać filmu.'
            else:
                message = info_text = 'Odczytywanie filmu…'
            self.preview_info.set(info_text)
            self.position_label.set('—')
            self.invalidate_preview()
            self.draw_preview(message)
        self.show_range_message()
        self.update_export_summary()

    def refresh_actions(self):
        clip = self.selected()
        has_files = bool(self.clips)
        probing = any(c.status == 'Odczyt…' for c in self.clips.values())
        ready = any(c.info for c in self.clips.values())
        total = len(self.clips)
        self.queue_total.set(f'{total} ' + ('plik' if total == 1 else 'pliki'
                             if 2 <= total % 10 <= 4 and not 12 <= total % 100 <= 14 else 'plików'))
        if has_files:
            self.empty.place_forget()
        else:
            self.empty.place(relx=.47, rely=.56, anchor='center')
        for widget, enabled in [
            (self.add_btn, not self.running), (self.remove_btn, clip and not self.running),
            (self.clear_btn, has_files and not self.running),
            (self.open_btn, clip and clip.output), (self.folder_btn, clip and clip.output),
            (self.detail_btn, clip and clip.detail),
            (self.go_btn, ready and not probing and not self.running and not self.checking_dependencies
             and self.ffmpeg and self.ffprobe),
            (self.stop_btn, self.running and not self.cancel.is_set()),
            (self.dep_btn, not self.running and not self.checking_dependencies),
        ]:
            widget.state(['!disabled'] if enabled else ['disabled'])
        for widget, state in self.export_controls:
            widget.configure(state='disabled' if self.running else state)
        for widget in self.trim_controls:
            available = clip and clip.info and not self.running
            if widget in (self.slider, self.mark_start, self.mark_end):
                available = available and clip.info['duration'] is not None
            widget.state(['!disabled'] if available else ['disabled'])

    def draw_preview(self, caption=None):
        self.canvas.delete('all')
        width, height = self.canvas.winfo_width(), self.canvas.winfo_height()
        if caption:
            self.photo = None
            self.canvas.create_text(width / 2, height / 2, text=caption, tags='caption',
                                    fill=self.colors['muted'], font=('Segoe UI', 10))
        elif self.photo:
            self.canvas.create_image(width / 2, height / 2, image=self.photo)

    def resize_preview(self, event):
        size = (max(2, event.width - 12), max(2, event.height - 12))
        if self.preview_size == size:
            return
        self.preview_size = size
        if self.photo:
            self.draw_preview()
        elif self.canvas.find_withtag('caption'):
            self.canvas.coords('caption', event.width / 2, event.height / 2)
        self.request_preview()

    def invalidate_preview(self):
        self.preview_version += 1
        self.preview_pending = False
        if self.preview_timer is not None:
            self.root.after_cancel(self.preview_timer)
            self.preview_timer = None

    def request_preview(self):
        clip = self.selected()
        if not (clip and clip.info and self.ffmpeg and self.preview_size):
            return
        self.invalidate_preview()
        self.preview_timer = self.root.after(135, self.launch_preview)

    def launch_preview(self):
        self.preview_timer = None
        if self.preview_busy:
            self.preview_pending = True
            return
        clip = self.selected()
        if not (clip and clip.info and self.ffmpeg and self.preview_size):
            return
        position = clip.position
        duration = clip.info['duration']
        if duration and position >= duration - .000001:
            position = max(0, duration - 1 / max(clip.info['fps'], 1))
        self.preview_busy = True
        args = (self.preview_version, self.ffmpeg, clip.path, position, *self.preview_size)
        threading.Thread(target=self.decode_preview, args=args, daemon=True).start()

    def decode_preview(self, version, ffmpeg, path, position, width, height):
        try:
            data = preview_frame(ffmpeg, path, position, width, height)
            error = ''
        except (OSError, ValueError, subprocess.SubprocessError) as problem:
            data, error = None, str(problem)
        self.events.put(('preview', (version, data, error)))

    def seek(self, value):
        clip = self.selected()
        if self.loading_trim or not clip or not clip.info:
            return
        clip.position = float(value)
        self.position_label.set(format_time(clip.position))
        self.request_preview()

    def seek_step(self, delta):
        if not self.slider.instate(['disabled']):
            self.slider.set(self.range_pos.get() + delta)
        return 'break'

    def trim_changed(self, *_):
        clip = self.selected()
        if self.loading_trim or not (clip and clip.info):
            return
        clip.start, clip.end = self.start_var.get(), self.end_var.get()
        self.show_range_message()

    def show_range_message(self):
        clip = self.selected()
        self.range_label.configure(style='Muted.TLabel')
        self.draw_range_band()
        if not (clip and clip.info):
            self.range_message.set('Godziny, minuty i sekundy lub czas w sekundach.')
            return
        try:
            start, end = clip_bounds(clip.info, clip.start, clip.end)
        except ValueError as error:
            self.range_label.configure(style='Error.TLabel')
            self.range_message.set(f'Nieprawidłowy zakres. {error}')
            return
        if end is None:
            self.range_message.set(f'Od {format_time(start)} do końca filmu')
        elif start == 0 and not clip.end.strip():
            self.range_message.set(f'Cały film · {format_time(end)}')
        else:
            self.range_message.set(f'Fragment {format_time(start)} – {format_time(end)} · {format_time(end - start)}')

    def draw_range_band(self):
        band = self.range_band
        band.configure(background=self.colors['raised'])
        band.delete('all')
        clip = self.selected()
        if not (clip and clip.info and clip.info['duration']):
            return
        try:
            start, end = clip_bounds(clip.info, clip.start, clip.end)
        except ValueError:
            return
        time_scale = band.winfo_width() / clip.info['duration']
        band.create_rectangle(start * time_scale, 0, end * time_scale, 4,
                              fill=self.colors['accent'], outline='')

    def set_boundary(self, boundary):
        clip = self.selected()
        if not clip or not clip.info:
            return
        variable = self.start_var if boundary == 'start' else self.end_var
        duration = clip.info['duration']
        position = clip.position
        if boundary == 'start' and duration and position >= duration:
            position = max(0, duration - 1 / max(clip.info['fps'], 1))
        variable.set(trim_text(position))

    def reset_range(self):
        self.start_var.set('0')
        self.end_var.set('')

    def apply_preset(self, _event=None):
        if self.preset.get() not in PRESETS:
            return
        width, fps, dither, pixel = PRESETS[self.preset.get()]
        self.setting_preset = True
        for key, value in [('width', width), ('height', ''), ('fps', fps), ('dither', dither),
                           ('fit', DEFAULTS['fit']), ('palette', DEFAULTS['palette']),
                           ('colors', DEFAULTS['colors'])]:
            self.vars[key].set(value)
        self.pixel.set(pixel)
        self.setting_preset = False
        self.update_export_summary()

    def export_changed(self, *_):
        if not self.setting_preset:
            self.preset.set('Własny')
        self.update_export_summary()

    def update_export_summary(self):
        clip = self.selected()
        try:
            width, height = (int(self.vars[key].get() or 0) for key in ('width', 'height'))
            if not (0 <= width <= 8192 and 0 <= height <= 8192):
                raise ValueError()
        except ValueError:
            self.export_summary.set('Wymiary 1–8192 px lub puste')
            return
        if clip and clip.info:
            width, height = dims(clip.info, width, height, self.vars['fit'].get(), self.preset.get() in PRESETS)
            self.export_summary.set(f'Wybrany film · {width} × {height} px')
        else:
            self.export_summary.set('Puste wymiary zachowują proporcje')

    def set_folder(self, path):
        self.vars['folder'].set(path)
        self.folder_label.set(path or 'Obok filmu źródłowego')

    def restore_export(self):
        saved = self.pref.get('export')
        if not isinstance(saved, dict):
            return
        previous = {key: value.get() for key, value in self.vars.items()}
        previous_pixel = self.pixel.get()
        for key in DEFAULTS:
            value = saved.get(key)
            if isinstance(value, str):
                self.vars[key].set(value)
        if self.vars['folder'].get() and not Path(self.vars['folder'].get()).is_dir():
            self.set_folder('')
        self.pixel.set(saved.get('pixel') is True)
        try:
            self.config()
            if self.vars['fit'].get() not in FIT_MODES or self.vars['palette'].get() not in PALETTES:
                raise ValueError()
        except (ValueError, KeyError, OSError):
            for key, value in previous.items():
                self.vars[key].set(value)
            self.pixel.set(previous_pixel)
        else:
            preset = saved.get('preset')
            self.preset.set(preset if isinstance(preset, str) and preset in PRESETS else 'Własny')
        self.set_folder(self.vars['folder'].get())
        self.update_export_summary()

    def choose_folder(self):
        path = filedialog.askdirectory(parent=self.root, initialdir=self.vars['folder'].get() or None)
        if path:
            self.set_folder(path)

    def open_advanced(self):
        if self.running:
            return
        if self.advanced and self.advanced.winfo_exists():
            self.advanced.lift()
            return
        window = self.advanced = tk.Toplevel(self.root)
        window.bind('<Map>', self.theme_window_mapped, add='+')
        window.title('Ustawienia zaawansowane')
        window.transient(self.root)
        window.resizable(False, False)
        panel = self.card(window, 18)
        panel.pack(fill='both', expand=True)
        self.label(panel, 'Ustawienia zaawansowane', style='Section.TLabel').grid(
            row=0, column=0, columnspan=2, sticky='w', pady=(0, 10))
        for row, (title, key, values) in enumerate([
            ('Skalowanie', 'fit', FIT_MODES), ('Paleta', 'palette', PALETTES),
            ('Liczba kolorów', 'colors', ('256', '128', '64', '32', '16', '8', '4')),
            ('Dithering', 'dither', tuple(DITHERS)), ('Zapętlenie', 'loop', tuple(LOOPS)),
        ], 1):
            self.label(panel, title).grid(row=row, column=0, sticky='w', padx=(0, 12), pady=4)
            combo = ttk.Combobox(panel, textvariable=self.vars[key], values=values, state='readonly', width=28)
            combo.grid(row=row, column=1, sticky='ew')
            if key != 'loop':
                combo.bind('<<ComboboxSelected>>', self.export_changed)
        self.label(panel, 'Tryb pixel art').grid(row=6, column=0, sticky='w', pady=4)
        ttk.Checkbutton(panel, text='Ostre krawędzie pikseli', variable=self.pixel,
                        command=self.export_changed).grid(row=6, column=1, sticky='w')
        next_row = 7
        if BUNDLED_SOURCE.is_file():
            ttk.Button(panel, text='Zapisz źródła FFmpeg i zlib…',
                       command=lambda: self.save_bundled_source(window)).grid(
                           row=next_row, column=0, columnspan=2, sticky='w', pady=(13, 0))
            next_row += 1
        close = ttk.Button(panel, text='Gotowe', style='Accent.TButton', command=window.destroy)
        close.grid(row=next_row, column=1, sticky='e', pady=(13, 0))
        window.bind('<Escape>', lambda _: window.destroy())
        window.wait_visibility()
        window.grab_set()
        close.focus_set()

    def save_bundled_source(self, parent):
        destination = filedialog.asksaveasfilename(
            parent=parent, title='Zapisz źródła FFmpeg i zlib', initialfile=BUNDLED_SOURCE.name,
            defaultextension='.zip', filetypes=[('Archiwum ZIP', '*.zip')],
        )
        if destination:
            try:
                shutil.copyfile(BUNDLED_SOURCE, destination)
            except OSError as error:
                messagebox.showerror('Nie można zapisać źródeł', str(error), parent=parent)

    def config(self):
        config = {key: val.get().strip() for key, val in self.vars.items()}
        config['pixel'] = self.pixel.get()
        config['only_shrink'] = self.preset.get() in PRESETS
        for key in ('width', 'height'):
            raw = config[key]
            if raw and (not raw.isdecimal() or not 1 <= int(raw) <= 8192):
                raise ValueError('Wymiary muszą mieć od 1 do 8192 px. Pole może pozostać puste.')
            config[key] = int(raw or 0)
        try:
            config['fps'] = float(config['fps'].replace(',', '.'))
        except ValueError:
            raise ValueError('Podaj liczbę klatek na sekundę od 1 do 60.') from None
        if not 1 <= config['fps'] <= 60:
            raise ValueError('Podaj liczbę klatek na sekundę od 1 do 60.')
        try:
            limit = float(config['limit'].replace(',', '.')) if config['limit'] else 0
            limit_bytes = round(limit * 1_000_000)
        except (ValueError, OverflowError):
            raise ValueError('Podaj limit w MB, np. 2,5, lub zostaw puste pole.') from None
        if config['limit'] and (not math.isfinite(limit) or limit_bytes < 1):
            raise ValueError('Limit rozmiaru musi być większy od zera.')
        config['limit'] = limit_bytes
        config['colors'] = int(config['colors'])
        config['loop'] = LOOPS[config['loop']]
        config['dither'] = DITHERS[config['dither']]
        if config['folder'] and not Path(config['folder']).is_dir():
            raise ValueError('Folder zapisu jest niedostępny. Wybierz inny folder.')
        return config

    def start(self):
        if self.go_btn.instate(['disabled']):
            return
        try:
            config = self.config()
        except ValueError as error:
            messagebox.showerror('Sprawdź ustawienia eksportu', str(error), parent=self.root)
            return
        jobs = []
        for row, clip in self.clips.items():
            if not clip.info:
                continue
            try:
                bounds = clip_bounds(clip.info, clip.start, clip.end)
            except ValueError as error:
                self.tree.selection_set(row)
                self.tree.see(row)
                self.selection_changed()
                messagebox.showerror('Sprawdź zakres filmu', f'{clip.path.name}\n\n{error}', parent=self.root)
                return
            jobs.append((clip.path, clip.info, bounds))
        if not jobs:
            return
        self.save_preferences(export={**{key: var.get() for key, var in self.vars.items()},
                                      'pixel': self.pixel.get(), 'preset': self.preset.get()})
        self.skipped = len(self.clips) - len(jobs)
        self.running = True
        self.cancel.clear()
        self.batch_progress.set(0)
        self.file_progress.set(0)
        self.batch_status.set(f'Kolejka · 0 z {len(jobs)}')
        self.file_status.set('Oczekiwanie na FFmpeg')
        self.status.set('Rozpoczynanie konwersji…')
        for row, clip in self.clips.items():
            if clip.info:
                clip.status = 'W kolejce'
                clip.detail = ''
                self.update_row(row)
        self.refresh_actions()
        self.log(f'Rozpoczęto konwersję. Liczba filmów: {len(jobs)}.')
        row_by_path = {clip.path: row for row, clip in self.clips.items()}
        self.running_rows = row_by_path
        conversion = Conversion(self.ffmpeg, self.events, self.cancel)
        threading.Thread(target=conversion.run, args=(jobs, config), daemon=True).start()

    def request_cancel(self):
        if self.running:
            self.cancel.set()
            self.status.set('Anulowanie konwersji…')
            self.refresh_actions()

    def double_click(self, event):
        row = self.tree.identify_row(event.y)
        if row and row == self.current_id:
            clip = self.selected()
            if clip.output:
                self.open_output()
            elif clip.detail:
                self.open_detail()

    def open_output(self, reveal=False):
        clip = self.selected()
        if not clip or not clip.output:
            return
        try:
            if not clip.output.is_file():
                raise FileNotFoundError('Plik GIF został przeniesiony lub usunięty.')
            if os.name == 'nt':
                if reveal:
                    subprocess.Popen(f'explorer.exe /select,"{clip.output}"')
                else:
                    os.startfile(str(clip.output))
            else:
                command = 'open' if sys.platform == 'darwin' else 'xdg-open'
                subprocess.Popen([command, str(clip.output.parent if reveal else clip.output)])
        except OSError as error:
            messagebox.showerror('Nie można otworzyć GIF-a', str(error), parent=self.root)

    def open_detail(self):
        clip = self.selected()
        if clip and clip.detail:
            messagebox.showinfo(clip.path.name, clip.detail, parent=self.root)

    def log(self, text):
        self.activity.append(text)
        if self.activity_view and self.activity_view.winfo_exists():
            self.insert_activity(text)

    def insert_activity(self, text):
        self.activity_view.configure(state='normal')
        self.activity_view.insert('end', text + '\n\n')
        self.activity_view.see('end')
        self.activity_view.configure(state='disabled')

    def open_activity(self):
        if self.activity_window and self.activity_window.winfo_exists():
            self.activity_window.lift()
            return
        self.activity_window = window = tk.Toplevel(self.root)
        window.title('Dziennik konwersji')
        window.transient(self.root)
        window.geometry('670x400')
        panel = self.card(window)
        panel.pack(fill='both', expand=True)
        self.label(panel, 'Dziennik konwersji', style='Section.TLabel').pack(anchor='w', pady=(0, 8))
        text_frame = self.card(panel, 0)
        text_frame.pack(fill='both', expand=True)
        self.activity_view = tk.Text(text_frame, wrap='word', font=('Consolas', 10),
                                     relief='flat', padx=9, pady=9, highlightthickness=0)
        scroll = ttk.Scrollbar(text_frame, command=self.activity_view.yview)
        self.activity_view.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        self.activity_view.pack(side='left', fill='both', expand=True)
        self.style_activity()
        if self.activity:
            self.insert_activity('\n\n'.join(self.activity))
        else:
            self.activity_view.configure(state='disabled')
        window.bind('<Escape>', lambda _: window.destroy())
        window.bind('<Map>', self.theme_window_mapped, add='+')

    def style_activity(self):
        self.activity_view.configure(background=self.colors['canvas'], foreground=self.colors['text'],
                                     selectbackground=self.colors['select'], selectforeground=self.colors['text'])

    def handle_probe(self, row, info, error):
        clip = self.clips.get(row)
        if clip is None:
            return
        clip.info = info
        clip.status = 'Gotowy' if info else 'Błąd'
        clip.detail = error
        if error:
            self.log(f'{clip.path.name}: {error}')
        self.update_row(row)
        if row == self.current_id:
            self.show_selection()
        if not any(item.status == 'Odczyt…' for item in self.clips.values()):
            self.status.set('Kolejka jest gotowa do konwersji.' if any(item.info for item in self.clips.values())
                            else 'Nie udało się odczytać plików. Zobacz szczegóły w kolejce.')
        self.refresh_actions()

    def handle_preview(self, version, data, error):
        self.preview_busy = False
        if version == self.preview_version:
            if data:
                try:
                    self.photo = tk.PhotoImage(data=base64.b64encode(data).decode('ascii'), format='png')
                    self.draw_preview()
                except tk.TclError:
                    self.draw_preview('Nie udało się wyświetlić klatki')
            else:
                self.draw_preview(error if error == 'Brak klatki w wybranym miejscu.' else 'Podgląd niedostępny')
        if self.preview_pending:
            self.preview_pending = False
            self.launch_preview()

    def handle_dependency_check(self, ffmpeg, ffprobe, problem):
        self.checking_dependencies = False
        if problem:
            self.status.set('Nie udało się ustawić FFmpeg.')
            self.log(problem)
            messagebox.showerror('FFmpeg', problem, parent=self.root)
            self.refresh_dependencies()
        else:
            self.ffmpeg, self.ffprobe = ffmpeg, ffprobe
            self.save_preferences(ffmpeg=ffmpeg)
            self.use_dependencies()

    def set_phase(self, name, attempt, settings, determinate):
        if not self.cancel.is_set():
            self.file_status.set(f'{name} · próba {attempt}')
            self.status.set(f'{self.file_number} · {settings}')
        self.phase_bar.stop()
        self.file_progress.set(0)
        self.phase_bar.configure(mode='determinate' if determinate else 'indeterminate')
        if not determinate and not self.cancel.is_set():
            self.phase_bar.start(16)

    def finish(self, success, failed, cancelled):
        self.running = False
        if cancelled:
            for row, clip in self.clips.items():
                if clip.status == 'W kolejce':
                    clip.status = 'Gotowy'
                    self.update_row(row)
        self.phase_bar.stop()
        self.phase_bar.configure(mode='determinate')
        self.file_progress.set(100 if success and not failed and not cancelled else 0)
        self.file_status.set('Anulowano' if cancelled else 'Zakończono')
        summary = f'{"Anulowano" if cancelled else "Gotowe"}. Zapisano {success}. Błędy {failed}.'
        if self.skipped:
            summary += f' Pominięto przy odczycie {self.skipped}.'
        self.status.set(summary)
        self.log(summary)
        self.refresh_actions()
        if self.closing:
            self.destroy()

    def handle_conversion_event(self, kind, values):
        if kind == 'done':
            self.finish(*values)
        elif kind == 'phase':
            self.set_phase(*values)
        elif kind == 'file_progress':
            self.file_progress.set(values[0])
        elif kind == 'queue_progress':
            index, total = values
            self.batch_progress.set(100 * index / total)
            self.batch_status.set(f'Kolejka · {index} z {total}')
        elif kind == 'oversize':
            attempt, size = values
            self.log(f'{self.file_number}: próba {attempt} przekroczyła limit ({format_size(size)}).')
        else:
            path, *details = values
            row = self.running_rows[path]
            clip = self.clips[row]
            if kind == 'current':
                index, total = details
                self.file_number = f'{index}/{total} · {path.name}'
                clip.status = 'Konwersja'
            elif kind == 'result':
                clip.output, settings, size = details
                clip.status = 'Zapisano'
                clip.detail = f'{clip.output}\n{settings} · {format_size(size)}'
                self.log(clip.detail)
            elif kind == 'file_error':
                clip.status = 'Błąd'
                clip.detail = details[0]
                self.log(f'{clip.path.name}: {clip.detail}')
            elif kind == 'cancelled_file':
                clip.status = 'Anulowano'
            self.update_row(row)
            self.refresh_actions()

    def poll(self):
        self.poll_timer = None
        handlers = {
            'probe': self.handle_probe, 'preview': self.handle_preview, 'drop': self.load_files,
            'dependencies': self.handle_dependency_check, 'log': self.log,
        }
        for _ in range(100):
            try:
                kind, values = self.events.get_nowait()
            except queue.Empty:
                break
            if kind in handlers:
                handlers[kind](*values)
            else:
                self.handle_conversion_event(kind, values)
            if self.closing and not self.running:
                return
        self.poll_timer = self.root.after(45, self.poll)

    def close(self):
        self.closing = True
        if self.running:
            self.request_cancel()
        else:
            self.destroy()

    def destroy(self):
        self.probe_jobs.put(None)
        self.invalidate_preview()
        for timer in (self.poll_timer, self.system_theme_timer, self.titlebar_timer, self.input_timer,
                      self.dependency_timer):
            if timer is not None:
                self.root.after_cancel(timer)
        self.root.destroy()


if __name__ == '__main__':
    window = tk.Tk()
    if os.name == 'nt' and getattr(sys, 'frozen', False):
        from gif_windows import reset_dll_search_path
        reset_dll_search_path()
    App(window, sys.argv[1:])
    window.mainloop()
