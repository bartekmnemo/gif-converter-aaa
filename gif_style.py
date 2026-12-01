"""Visual styles for the Tkinter desktop interface."""
from tkinter import TclError, ttk


THEMES = {
    'dark': {
        'bg': '#10141d', 'surface': '#18202c', 'raised': '#222d3c',
        'hover': '#2d3b4e', 'line': '#344155', 'text': '#f3f6fc',
        'muted': '#a7b5ca', 'accent': '#b3adff', 'active': '#cac5ff',
        'on_accent': '#161333', 'select': '#383363', 'canvas': '#0c111a',
        'success': '#78dfb7', 'danger': '#ffa8aa',
    },
    'light': {
        'bg': '#eef1f7', 'surface': '#ffffff', 'raised': '#e9edf5',
        'hover': '#dde4f0', 'line': '#c6cfdf', 'text': '#18243a',
        'muted': '#485a76', 'accent': '#5141b7', 'active': '#423298',
        'on_accent': '#ffffff', 'select': '#e3dcff', 'canvas': '#dde3ee',
        'success': '#146c51', 'danger': '#9f3042',
    },
}


def apply_style(root, mode):
    c = THEMES[mode]
    style = ttk.Style(root)
    if style.theme_use() != 'clam':
        style.theme_use('clam')
    root.configure(background=c['bg'])
    style.configure('.', font=('Segoe UI', 10), background=c['surface'], foreground=c['text'],
                    bordercolor=c['line'], lightcolor=c['line'], darkcolor=c['line'],
                    selectbackground=c['select'], selectforeground=c['text'])
    style.configure('App.TFrame', background=c['bg'])
    style.configure('Card.TFrame', background=c['surface'])
    style.configure('Title.TLabel', background=c['bg'], font=('Segoe UI', 27, 'bold'))
    style.configure('Subtitle.TLabel', background=c['bg'], foreground=c['muted'])
    style.configure('Section.TLabel', font=('Segoe UI', 13, 'bold'))
    style.configure('Muted.TLabel', foreground=c['muted'], font=('Segoe UI', 9))
    style.configure('Value.TLabel', font=('Segoe UI', 10, 'bold'))
    style.configure('Good.TLabel', foreground=c['success'])
    style.configure('Error.TLabel', foreground=c['danger'])
    for widget in ('TButton', 'TMenubutton'):
        style.configure(widget, background=c['raised'], padding=(11, 6), borderwidth=1,
                        focuscolor=c['accent'], arrowcolor=c['text'])
        style.map(widget, background=[('!disabled', 'active', c['hover'])],
                  foreground=[('disabled', c['muted'])],
                  bordercolor=[('focus', c['accent'])])
    style.configure('Accent.TButton', background=c['accent'], foreground=c['on_accent'],
                    bordercolor=c['accent'], lightcolor=c['accent'], darkcolor=c['accent'],
                    padding=(18, 8), font=('Segoe UI', 10, 'bold'))
    style.map('Accent.TButton',
              background=[('disabled', c['raised']), ('active', c['active'])],
              foreground=[('disabled', c['muted'])],
              bordercolor=[('disabled', c['line']), ('focus', c['text'])])
    style.configure('TEntry', fieldbackground=c['surface'], insertcolor=c['text'], padding=5)
    style.configure('TCombobox', fieldbackground=c['surface'], background=c['raised'],
                    arrowcolor=c['text'], padding=5)
    for widget in ('TEntry', 'TCombobox'):
        style.map(widget, fieldbackground=[('disabled', c['raised']), ('readonly', c['surface'])],
                  foreground=[('disabled', c['muted']), ('readonly', c['text'])],
                  bordercolor=[('focus', c['accent'])])
    style.configure('TCheckbutton', indicatorbackground=c['raised'], indicatorforeground=c['text'],
                    focuscolor=c['accent'])
    style.map('TCheckbutton', background=[('active', c['surface'])],
              indicatorbackground=[('selected', c['accent'])],
              indicatorforeground=[('selected', c['on_accent'])])
    style.configure('Treeview', background=c['surface'], fieldbackground=c['surface'],
                    foreground=c['text'], borderwidth=1,
                    rowheight=max(30, round(root.winfo_fpixels('1p') * 22)))
    style.configure('Treeview.Heading', background=c['raised'], font=('Segoe UI', 9, 'bold'))
    style.map('Treeview', background=[('selected', c['select'])],
              foreground=[('selected', c['text'])])
    style.map('Treeview.Heading', background=[('active', c['raised'])])
    style.configure('Horizontal.TScale', background=c['accent'], troughcolor=c['raised'],
                    lightcolor=c['accent'], darkcolor=c['accent'])
    style.configure('Vertical.TScrollbar', background=c['raised'], troughcolor=c['surface'],
                    arrowcolor=c['muted'], lightcolor=c['raised'], darkcolor=c['raised'])
    style.map('Vertical.TScrollbar', background=[('pressed', c['select']), ('active', c['hover'])])
    style.configure('Horizontal.TProgressbar', background=c['accent'], troughcolor=c['raised'],
                    lightcolor=c['accent'], darkcolor=c['accent'], bordercolor=c['raised'], thickness=8)
    root.option_add('*TCombobox*Listbox.background', c['surface'])
    root.option_add('*TCombobox*Listbox.foreground', c['text'])
    root.option_add('*TCombobox*Listbox.selectBackground', c['select'])
    root.option_add('*TCombobox*Listbox.selectForeground', c['text'])
    # Refresh the persistent popups already created by Tk on earlier openings.
    comboboxes = list(root.winfo_children())
    while comboboxes:
        child = comboboxes.pop()
        comboboxes.extend(child.winfo_children())
        if isinstance(child, ttk.Combobox):
            try:
                popdown = child.tk.call('ttk::combobox::PopdownWindow', str(child))
                child.tk.call(popdown + '.f.l', 'configure', '-background', c['surface'],
                              '-foreground', c['text'], '-selectbackground', c['select'],
                              '-selectforeground', c['text'])
            except TclError:
                pass  # The popup structure is internal to the version of Tk in use.
    return c
