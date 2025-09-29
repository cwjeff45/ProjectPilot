#!/usr/bin/env python3
"""
ProjectPilot – Launcher + Project Manager + Standalone Notes Tracker (single-file)
- Custom themed title bar (min/max/close, draggable, double-click to maximize)
- Multiple themes (Light, Neon, Electric Blue, Violet, Teal) switchable at runtime
- High-contrast styling across all themes (title bar, treeviews, inputs, selections)
- SQLite persistence
- Project Manager: projects, tasks (start/due/assignee/status), task notes, Gantt (matplotlib)
- Notes Tracker: standalone notes (not tied to projects), searchable, cross-out toggle
"""

import os
import sqlite3
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

# Matplotlib for Gantt
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
import matplotlib.pyplot as plt
import matplotlib.dates as mdates

# ----------------------- Config -----------------------
APP_NAME = 'ProjectPilot'
DB_PATH = os.path.join(os.path.dirname(__file__), 'projectpilot.db')
DATE_FMT = '%Y-%m-%d'
TS_FMT = '%Y-%m-%d %H:%M:%S'

# Theme presets (high-contrast)
THEMES = {
    "Light": {
        'bg': '#FFFFFF', 'fg': '#1F2328', 'accent': '#195ADE', 'muted': '#5B6168',
        'entry_bg': '#FFFFFF', 'select_bg': '#CCE0FF', 'select_fg': '#1F2328',
        'tree_bg': '#FFFFFF', 'tree_fg': '#1F2328', 'tree_sel_bg': '#CCE0FF', 'tree_sel_fg': '#1F2328',
        'danger': '#D92D20', 'danger_active': '#F97066', 'grid': '#BFD3F2'
    },
    "Neon": {
        'bg': '#000000', 'fg': '#CFFFEA', 'accent': '#00E5FF', 'muted': '#66F7FF',
        'entry_bg': '#0A0A0A', 'select_bg': '#003742', 'select_fg': '#CFFFEA',
        'tree_bg': '#000000', 'tree_fg': '#CFFFEA', 'tree_sel_bg': '#005260', 'tree_sel_fg': '#CFFFEA',
        'danger': '#ff4d4d', 'danger_active': '#ff8080', 'grid': '#00F0FF'
    },
    "Electric Blue": {
        'bg': '#0B0F14', 'fg': '#E6EEF5', 'accent': '#3EA6FF', 'muted': '#7CC8FF',
        'entry_bg': '#0E141B', 'select_bg': '#153652', 'select_fg': '#E6EEF5',
        'tree_bg': '#0B0F14', 'tree_fg': '#E6EEF5', 'tree_sel_bg': '#1E4870', 'tree_sel_fg': '#E6EEF5',
        'danger': '#ff5b5b', 'danger_active': '#ff8a8a', 'grid': '#7CC8FF'
    },
    "Violet": {
        'bg': '#0E0E11', 'fg': '#EAEAF0', 'accent': '#8B5CF6', 'muted': '#A78BFA',
        'entry_bg': '#121218', 'select_bg': '#2A1F45', 'select_fg': '#EAEAF0',
        'tree_bg': '#0E0E11', 'tree_fg': '#EAEAF0', 'tree_sel_bg': '#3A2A63', 'tree_sel_fg': '#EAEAF0',
        'danger': '#ff5b7f', 'danger_active': '#ff89a5', 'grid': '#A78BFA'
    },
    "Teal": {
        'bg': '#0F1519', 'fg': '#E3EDF2', 'accent': '#20C997', 'muted': '#6FE3C2',
        'entry_bg': '#121A1F', 'select_bg': '#143B35', 'select_fg': '#E3EDF2',
        'tree_bg': '#0F1519', 'tree_fg': '#E3EDF2', 'tree_sel_bg': '#1B4E46', 'tree_sel_fg': '#E3EDF2',
        'danger': '#ff6b6b', 'danger_active': '#ff9b9b', 'grid': '#6FE3C2'
    }
}

# ---------------- Themed custom title bar (frameless window) ----------------
class ThemedTitleBar:
    def __init__(self, window, title_getter, palette, *, show_icon=False):
        """
        window: Tk or Toplevel
        title_getter: callable -> str (current title)
        palette: dict with keys bg, fg, accent, muted, danger, danger_active
        """
        self.win = window
        self.get_title = title_getter
        self.pal = palette
        self._drag_offset = (0, 0)
        self._maximized = False
        self._pre_max_geom = None

        # Hide native frame
        self.win.overrideredirect(True)

        # Outer container
        self.container = tk.Frame(self.win, bg=self.pal['bg'], highlightthickness=1,
                                  highlightbackground=self.pal['accent'])
        self.container.pack(fill="both", expand=True)

        # Title bar
        self.bar = tk.Frame(self.container, bg=self.pal['bg'])
        self.bar.pack(fill="x", side="top")

        # Optional icon / title
        if show_icon:
            self.icon_lbl = tk.Label(self.bar, text="●", fg=self.pal['accent'], bg=self.pal['bg'])
            self.icon_lbl.pack(side="left", padx=(8, 4))

        self.title_lbl = tk.Label(self.bar, text=self.get_title(), fg=self.pal['fg'], bg=self.pal['bg'])
        self.title_lbl.pack(side="left", padx=6, pady=3)

        # Right controls (order: Minimize, Maximize, Close)
        btn_style = dict(
            bd=0, relief="flat", font=("Segoe UI", 10, "bold"),
            fg=self.pal['fg'],  # high-contrast text on accent
            bg=self.pal['accent'], activebackground=self.pal['muted'], activeforeground=self.pal['fg'],
            cursor="hand2"
        )
        self.min_btn = tk.Button(self.bar, text="—", width=3, command=self._minimize, **btn_style)
        self.max_btn = tk.Button(self.bar, text="□", width=3, command=self._toggle_maximize, **btn_style)
        self.close_btn = tk.Button(self.bar, text="×", width=3,
                                   command=self.win.destroy,
                                   fg=self.pal['fg'], bg=self.pal['danger'],
                                   activebackground=self.pal['danger_active'],
                                   activeforeground=self.pal['fg'], bd=0, relief="flat",
                                   font=("Segoe UI", 10, "bold"), cursor="hand2")
        # Pack in the corrected order (left-to-right at the far right)
        self.close_btn.pack(side="right", padx=(2, 6), pady=4)
        self.max_btn.pack(side="right", padx=(2, 2), pady=4)
        self.min_btn.pack(side="right", padx=(2, 2), pady=4)

        # Body (caller builds UI in here)
        self.body = tk.Frame(self.container, bg=self.pal['bg'])
        self.body.pack(fill="both", expand=True)

        # Drag to move + double-click maximize
        for w in (self.bar, self.title_lbl):
            w.bind("<Button-1>", self._on_drag_start)
            w.bind("<B1-Motion>", self._on_drag_motion)
            w.bind("<Double-Button-1>", lambda e: self._toggle_maximize())

        # Keep title text updated when you call .title()
        self.win.bind("<<TitleChanged>>", lambda e: self.title_lbl.config(text=self.get_title()))

        # Focus/alt-tab nudge (Windows)
        try:
            self.win.after(50, lambda: self.win.attributes("-topmost", True))
            self.win.after(100, lambda: self.win.attributes("-topmost", False))
        except Exception:
            pass

        # Simple resize grip
        self.resize_grip = tk.Frame(self.container, bg=self.pal['accent'], cursor="bottom_right_corner", height=6, width=6)
        self.resize_grip.place(relx=1.0, rely=1.0, anchor="se")
        self.resize_grip.bind("<B1-Motion>", self._on_resize_drag)

    def repaint(self, pal):
        """Update colors when theme changes."""
        self.pal = pal
        self.container.config(bg=pal['bg'], highlightbackground=pal['accent'])
        self.bar.config(bg=pal['bg'])
        self.title_lbl.config(bg=pal['bg'], fg=pal['fg'])
        self.min_btn.config(bg=pal['accent'], fg=pal['fg'], activebackground=pal['muted'], activeforeground=pal['fg'])
        self.max_btn.config(bg=pal['accent'], fg=pal['fg'], activebackground=pal['muted'], activeforeground=pal['fg'])
        self.close_btn.config(bg=pal['danger'], fg=pal['fg'], activebackground=pal['danger_active'], activeforeground=pal['fg'])
        self.body.config(bg=pal['bg'])
        self.resize_grip.config(bg=pal['accent'])

    def _on_drag_start(self, e):
        self._drag_offset = (e.x_root - self.win.winfo_x(), e.y_root - self.win.winfo_y())

    def _on_drag_motion(self, e):
        x = e.x_root - self._drag_offset[0]
        y = e.y_root - self._drag_offset[1]
        self.win.geometry(f"+{x}+{y}")

    def _minimize(self):
        self.win.update_idletasks()
        self.win.state('iconic')

    def _toggle_maximize(self):
        if not self._maximized:
            self._pre_max_geom = self.win.geometry()
            try:
                self.win.state('zoomed')   # Windows
            except Exception:
                self.win.update_idletasks()
                sw, sh = self.win.winfo_screenwidth(), self.win.winfo_screenheight()
                self.win.geometry(f"{sw}x{sh}+0+0")
            self._maximized = True
        else:
            try:
                self.win.state('normal')
            except Exception:
                pass
            if self._pre_max_geom:
                self.win.geometry(self._pre_max_geom)
            self._maximized = False

    def _on_resize_drag(self, e):
        try:
            new_w = e.x_root - self.win.winfo_x()
            new_h = e.y_root - self.win.winfo_y()
            self.win.geometry(f"{max(400,new_w)}x{max(250,new_h)}")
        except Exception:
            pass

    def get_body(self):
        return self.body

# ----------------------- Data layer -----------------------
class Store:
    def __init__(self, path=DB_PATH):
        self.conn = sqlite3.connect(path)
        self.conn.row_factory = sqlite3.Row
        self._init_db()

    def _init_db(self):
        cur = self.conn.cursor()
        cur.execute('PRAGMA foreign_keys = ON;')
        cur.executescript(
            '''
            CREATE TABLE IF NOT EXISTS projects (
                id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT DEFAULT '',
                created_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS agents (
                id INTEGER PRIMARY KEY,
                name TEXT UNIQUE NOT NULL
            );

            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL,
                title TEXT NOT NULL,
                assignee_id INTEGER,
                start_date TEXT,
                due_date TEXT,
                status TEXT NOT NULL DEFAULT 'Open',
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY(assignee_id) REFERENCES agents(id) ON DELETE SET NULL
            );

            -- Task notes (PROJECT MANAGER ONLY)
            CREATE TABLE IF NOT EXISTS task_notes (
                id INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL,
                task_id INTEGER,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL,
                crossed INTEGER NOT NULL DEFAULT 0,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );

            -- Standalone notes (NOTES TRACKER ONLY)
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL,
                crossed INTEGER NOT NULL DEFAULT 0
            );
            '''
        )
        # Migrations (safe if already applied)
        try:
            cur.execute('PRAGMA table_info(tasks);')
            cols = [r[1] for r in cur.fetchall()]
            if 'start_date' not in cols:
                cur.execute('ALTER TABLE tasks ADD COLUMN start_date TEXT;')
        except Exception:
            pass
        self.conn.commit()

    # ---------- Projects ----------
    def projects_all(self):
        return list(self.conn.execute('SELECT * FROM projects ORDER BY created_at DESC'))

    def project_add(self, name, description=''):
        now = datetime.now().strftime(TS_FMT)
        cur = self.conn.execute(
            'INSERT INTO projects(name, description, created_at) VALUES(?,?,?)',
            (name, description, now)
        )
        self.conn.commit()
        return cur.lastrowid

    def project_update(self, pid, name, description):
        self.conn.execute('UPDATE projects SET name=?, description=? WHERE id=?', (name, description, pid))
        self.conn.commit()

    def project_delete(self, pid):
        self.conn.execute('DELETE FROM projects WHERE id=?', (pid,))
        self.conn.commit()

    # ---------- Agents ----------
    def agents_all(self):
        return list(self.conn.execute('SELECT * FROM agents ORDER BY name COLLATE NOCASE'))

    def agent_add(self, name):
        try:
            cur = self.conn.execute('INSERT INTO agents(name) VALUES(?)', (name.strip(),))
            self.conn.commit()
            return cur.lastrowid
        except sqlite3.IntegrityError:
            return None

    def agent_delete(self, agent_id):
        self.conn.execute('DELETE FROM agents WHERE id=?', (agent_id,))
        self.conn.commit()

    # ---------- Tasks ----------
    def tasks_for_project(self, pid):
        sql = '''
        SELECT t.*, a.name AS assignee
        FROM tasks t
        LEFT JOIN agents a ON a.id = t.assignee_id
        WHERE t.project_id = ?
        ORDER BY CASE WHEN t.status='Open' THEN 0 ELSE 1 END,
                 COALESCE(t.due_date, '9999-12-31')
        '''
        return list(self.conn.execute(sql, (pid,)))

    def task_add(self, project_id, title, assignee_id=None, start_date=None, due_date=None):
        now = datetime.now().strftime(TS_FMT)
        self.conn.execute(
            'INSERT INTO tasks(project_id, title, assignee_id, start_date, due_date, status, created_at) VALUES(?,?,?,?,?,"Open",?)',
            (project_id, title, assignee_id, start_date, due_date, now)
        )
        self.conn.commit()

    def task_update(self, task_id, title, assignee_id, start_date, due_date, status):
        self.conn.execute('UPDATE tasks SET title=?, assignee_id=?, start_date=?, due_date=?, status=? WHERE id=?',
                          (title, assignee_id, start_date, due_date, status, task_id))
        self.conn.commit()

    def task_mark_done(self, task_id):
        self.conn.execute("UPDATE tasks SET status='Done' WHERE id=?", (task_id,))
        self.conn.commit()

    def task_delete(self, task_id):
        self.conn.execute('DELETE FROM tasks WHERE id=?', (task_id,))
        self.conn.commit()

    # ---------- Task Notes (Project Manager) ----------
    def task_notes_for_project(self, pid):
        return list(self.conn.execute('SELECT * FROM task_notes WHERE project_id=? ORDER BY created_at DESC', (pid,)))

    def task_notes_for_task(self, task_id):
        return list(self.conn.execute('SELECT * FROM task_notes WHERE task_id=? ORDER BY created_at DESC', (task_id,)))

    def task_note_add(self, project_id, body, task_id=None):
        now = datetime.now().strftime(TS_FMT)
        self.conn.execute(
            'INSERT INTO task_notes(project_id, task_id, body, created_at, crossed) VALUES(?,?,?,?,0)',
            (project_id, task_id, body, now)
        )
        self.conn.commit()

    def task_note_toggle_crossed(self, note_id):
        self.conn.execute('UPDATE task_notes SET crossed = CASE crossed WHEN 0 THEN 1 ELSE 0 END WHERE id=?', (note_id,))
        self.conn.commit()

    def search_task_notes(self, query, pid=None):
        q = f'%{query.strip()}%'
        if pid:
            return list(self.conn.execute('SELECT * FROM task_notes WHERE project_id=? AND body LIKE ? ORDER BY created_at DESC', (pid, q)))
        return list(self.conn.execute('SELECT * FROM task_notes WHERE body LIKE ? ORDER BY created_at DESC', (q,)))

    # ---------- Standalone Notes (Notes Tracker) ----------
    def notes_all(self):
        return list(self.conn.execute('SELECT * FROM notes ORDER BY created_at DESC'))

    def note_add_standalone(self, body):
        now = datetime.now().strftime(TS_FMT)
        self.conn.execute('INSERT INTO notes(body, created_at, crossed) VALUES(?,?,0)', (body, now))
        self.conn.commit()

    def note_toggle_crossed_standalone(self, note_id):
        self.conn.execute('UPDATE notes SET crossed = CASE crossed WHEN 0 THEN 1 ELSE 0 END WHERE id=?', (note_id,))
        self.conn.commit()

    def search_notes_standalone(self, query):
        q = f'%{query.strip()}%'
        return list(self.conn.execute('SELECT * FROM notes WHERE body LIKE ? ORDER BY created_at DESC', (q,)))

# ----------------------- Root App (Launcher + Theme) -----------------------
class RootApp(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f'{APP_NAME} – Launcher')
        self.geometry('540x240')  # a bit taller for theme selector
        self.store = Store()
        self.theme_name = "Light"  # default theme
        self.style = ttk.Style(self)

        # Set theme first so titlebar can use palette
        self._set_theme(self.theme_name)

        # --- Custom title bar for Root ---
        self._titlebar = ThemedTitleBar(
            self,
            title_getter=lambda: self.title(),
            palette=self.pal,
            show_icon=False
        )
        body = self._titlebar.get_body()

        # Build the launcher UI inside the custom title bar body
        self._build_launcher(parent=body)

    # Theme application + ttk styling
    def _set_theme(self, theme_name: str):
        pal = THEMES.get(theme_name, THEMES["Light"])
        self.pal = pal
        try:
            self.style.theme_use('clam')
        except tk.TclError:
            pass
        # Window background
        self.configure(bg=pal['bg'])
        # High-contrast ttk styles
        for ws in ['TFrame','TLabel','TButton','TNotebook','TNotebook.Tab','TMenubutton']:
            self.style.configure(ws, background=pal['bg'], foreground=pal['fg'])
        self.style.configure('TEntry', fieldbackground=pal['entry_bg'], foreground=pal['fg'])
        self.style.configure('TCombobox', fieldbackground=pal['entry_bg'], foreground=pal['fg'], background=pal['entry_bg'])
        self.style.map('TCombobox', fieldbackground=[('readonly', pal['entry_bg'])], foreground=[('readonly', pal['fg'])])
        self.style.map('TNotebook.Tab',
                       background=[('selected', pal['entry_bg']), ('!selected', pal['bg'])],
                       foreground=[('selected', pal['fg']), ('!selected', pal['fg'])])
        self.style.configure('Treeview',
                             background=pal['tree_bg'], fieldbackground=pal['tree_bg'], foreground=pal['tree_fg'])
        self.style.map('Treeview',
                       background=[('selected', pal['tree_sel_bg'])],
                       foreground=[('selected', pal['tree_sel_fg'])])
        self.style.configure('Treeview.Heading', background=pal['entry_bg'], foreground=pal['fg'])

        # Repaint root title bar if present
        if hasattr(self, "_titlebar"):
            self._titlebar.repaint(pal)

        # Refresh open windows / repaint their title bars
        for w in self.winfo_children():
            if hasattr(w, "_on_theme_changed"):
                try:
                    w._on_theme_changed(pal)
                except Exception:
                    pass

    def _build_launcher(self, parent=None):
        p = parent or self
        frm = ttk.Frame(p, padding=16)
        frm.pack(expand=True, fill='both')

        ttk.Label(frm, text='Welcome to ProjectPilot', font=('Segoe UI', 12, 'bold')).pack(pady=(4, 10))

        controls = ttk.Frame(frm); controls.pack(pady=4)
        ttk.Button(controls, text='Open Project Manager', command=self.open_project_manager).pack(side='left', padx=8)
        ttk.Button(controls, text='Open Notes Tracker', command=self.open_notes_tracker).pack(side='left', padx=8)

        # Theme selector
        theme_box = ttk.Frame(frm); theme_box.pack(pady=(16, 6), fill='x')
        ttk.Label(theme_box, text="Theme:").pack(side='left')
        self._theme_var = tk.StringVar(value=self.theme_name)
        theme_cb = ttk.Combobox(theme_box, values=list(THEMES.keys()), state='readonly', textvariable=self._theme_var, width=18)
        theme_cb.pack(side='left', padx=8)
        ttk.Button(theme_box, text="Apply", command=lambda: self._apply_theme_from_combo()).pack(side='left')

        hint = ttk.Label(frm, text='Tip: You can keep both windows open and arrange them side by side.')
        hint.pack(pady=(8,0))

    def _apply_theme_from_combo(self):
        name = self._theme_var.get()
        self.theme_name = name
        self._set_theme(name)

    # Window spawners
    def open_project_manager(self):
        ProjectManagerWindow(self)

    def open_notes_tracker(self):
        NotesTrackerWindow(self)

    # Utilities for children to repaint widgets
    def _apply_theme_to_descendants(self, widget, pal):
        try:
            widget.configure(bg=pal['bg'])
        except Exception:
            pass
        for w in widget.winfo_children():
            try:
                if isinstance(w, (tk.Frame, tk.Toplevel)):
                    w.configure(bg=pal['bg'])
                if isinstance(w, (tk.Listbox, tk.Text, tk.Entry)):
                    border = {'bd':1,'relief':'solid'} if isinstance(w, tk.Text) else {}
                    w.configure(bg=pal['entry_bg'], fg=pal['fg'], insertbackground=pal['fg'],
                                selectbackground=pal['select_bg'], selectforeground=pal['select_fg'],
                                highlightthickness=1, **border)
            except Exception:
                pass
            self._apply_theme_to_descendants(w, pal)

# ----------------------- Project Manager Window -----------------------
class ProjectManagerWindow(tk.Toplevel):
    def __init__(self, root: RootApp):
        super().__init__(root)
        self.root = root
        self.store = root.store
        self.title('Project Manager')
        self.geometry('1200x740')

        # Custom title bar
        self._titlebar = ThemedTitleBar(self, title_getter=lambda: self.title(), palette=self.root.pal)
        body = self._titlebar.get_body()

        self._build_ui(parent=body)
        self._load_projects()
        self.root._apply_theme_to_descendants(self, self.root.pal)

    def _on_theme_changed(self, pal):
        self._titlebar.repaint(pal)
        self.root._apply_theme_to_descendants(self, pal)
        self._refresh_gantt()

    # UI
    def _build_ui(self, parent):
        parent.columnconfigure(0, weight=0)
        parent.columnconfigure(1, weight=1)
        parent.rowconfigure(0, weight=1)

        # Left: Projects
        left = ttk.Frame(parent, padding=10)
        left.grid(row=0, column=0, sticky='ns')
        ttk.Label(left, text='Projects', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.projects_lb = tk.Listbox(left, width=28, height=25)
        self.projects_lb.pack(fill='y')
        self.projects_lb.bind('<<ListboxSelect>>', lambda e: self._on_project_select())
        btns = ttk.Frame(left); btns.pack(fill='x', pady=6)
        ttk.Button(btns, text='Add', command=self._add_project).pack(side='left', expand=True, fill='x')
        ttk.Button(btns, text='Edit', command=self._edit_project).pack(side='left', expand=True, fill='x')
        ttk.Button(btns, text='Delete', command=self._delete_project).pack(side='left', expand=True, fill='x')
        ttk.Separator(left, orient='horizontal').pack(fill='x', pady=6)
        ttk.Button(left, text='Manage Agents', command=self._manage_agents).pack(fill='x')

        # Right tabs
        right = ttk.Frame(parent, padding=10)
        right.grid(row=0, column=1, sticky='nsew')
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)
        self.project_title = ttk.Label(right, text='Select a project', font=('Segoe UI', 12, 'bold'))
        self.project_title.grid(row=0, column=0, sticky='w')
        self.tabs = ttk.Notebook(right); self.tabs.grid(row=1, column=0, sticky='nsew')

        # Tasks tab
        self.tab_tasks = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_tasks, text='Tasks')
        self._build_tasks_tab()

        # Task Notes (All)
        self.tab_notes = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_notes, text='Task Notes (All)')
        self._build_notes_tab()

        # Gantt tab
        self.tab_gantt = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_gantt, text='Gantt')
        self._build_gantt_tab()

    # ---- Tasks tab
    def _build_tasks_tab(self):
        top = ttk.Frame(self.tab_tasks); top.pack(fill='x')
        ttk.Button(top, text='Add Task', command=self._add_task).pack(side='left')
        ttk.Button(top, text='Edit Task', command=self._edit_task).pack(side='left', padx=6)
        ttk.Button(top, text='Mark Done', command=self._mark_done).pack(side='left')
        ttk.Button(top, text='Delete', command=self._delete_task).pack(side='left', padx=6)

        cols = ('title','assignee','start','due','status','created')
        self.tasks_tv = ttk.Treeview(self.tab_tasks, columns=cols, show='headings', height=16)
        for c, txt, w in [
            ('title','Title',280),('assignee','Assignee',140),('start','Start',100),
            ('due','Due',100),('status','Status',90),('created','Created',150)
        ]:
            self.tasks_tv.heading(c, text=txt); self.tasks_tv.column(c, width=w, anchor='w')
        self.tasks_tv.pack(fill='both', expand=True, pady=6)
        self.tasks_tv.bind('<Double-1>', lambda e: self._edit_task())

        ttk.Label(self.tab_tasks, text='Notes for Selected Task', font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        self.task_notes = tk.Listbox(self.tab_tasks, height=7); self.task_notes.pack(fill='both', expand=True)
        add_box = ttk.Frame(self.tab_tasks); add_box.pack(fill='x', pady=4)
        self.task_note_text = tk.Text(add_box, height=3); self.task_note_text.pack(side='left', fill='both', expand=True)
        ttk.Button(add_box, text='Add Note to Selected Task', command=self._add_note_to_task).pack(side='left', padx=6)

        self.tasks_tv.bind('<<TreeviewSelect>>', lambda e: self._refresh_task_notes())

    # ---- Task Notes (all)
    def _build_notes_tab(self):
        search_bar = ttk.Frame(self.tab_notes); search_bar.pack(fill='x')
        ttk.Label(search_bar, text='Search task notes:').pack(side='left')
        self.search_var = tk.StringVar(); ttk.Entry(search_bar, textvariable=self.search_var, width=40).pack(side='left', padx=6)
        ttk.Button(search_bar, text='Search', command=self._search_notes).pack(side='left')
        ttk.Button(search_bar, text='Clear', command=self._clear_note_search).pack(side='left', padx=4)
        self.notes_lb = tk.Listbox(self.tab_notes); self.notes_lb.pack(fill='both', expand=True, pady=6)
        add_box = ttk.Frame(self.tab_notes); add_box.pack(fill='x')
        self.note_text = tk.Text(add_box, height=4); self.note_text.pack(side='left', fill='both', expand=True)
        ttk.Button(add_box, text='Add Project-Level Note', command=self._add_note_project).pack(side='left', padx=6)

    # ---- Gantt tab
    def _build_gantt_tab(self):
        top = ttk.Frame(self.tab_gantt); top.pack(fill='x')
        ttk.Button(top, text='Refresh Gantt', command=self._refresh_gantt).pack(side='left')
        self.gantt_container = ttk.Frame(self.tab_gantt); self.gantt_container.pack(fill='both', expand=True, pady=6)
        self.gantt_canvas = None

    # ---- Handlers / data loaders
    def _load_projects(self):
        self.projects_lb.delete(0, 'end')
        self.projects = self.store.projects_all()
        for p in self.projects:
            self.projects_lb.insert('end', p['name'])
        if self.projects:
            self.projects_lb.select_set(0)
            self._on_project_select()

    def _get_selected_project(self):
        sel = self.projects_lb.curselection()
        return self.projects[sel[0]] if sel else None

    def _on_project_select(self):
        p = self._get_selected_project()
        if not p:
            self.project_title.config(text='Select a project'); return
        self.project_title.config(text=f"Project: {p['name']}")
        self._refresh_tasks(); self._refresh_notes(); self._refresh_gantt()

    # Project CRUD
    def _add_project(self):
        name = simpledialog.askstring('New Project', 'Project name:', parent=self)
        if not name: return
        desc = simpledialog.askstring('New Project', 'Description (optional):', parent=self) or ''
        self.store.project_add(name, desc); self._load_projects()
        if messagebox.askyesno('Add First Task?', 'Project created. Add a task now?', parent=self):
            self._add_task()

    def _edit_project(self):
        p = self._get_selected_project()
        if not p: return
        name = simpledialog.askstring('Edit Project', 'Project name:', initialvalue=p['name'], parent=self)
        if not name: return
        desc = simpledialog.askstring('Edit Project', 'Description:', initialvalue=p['description'], parent=self) or ''
        self.store.project_update(p['id'], name, desc); self._load_projects()

    def _delete_project(self):
        p = self._get_selected_project()
        if not p: return
        if messagebox.askyesno('Delete Project', f"Delete '{p['name']}' and all its tasks/notes?", parent=self):
            self.store.project_delete(p['id']); self._load_projects()

    # Agents
    def _manage_agents(self):
        win = tk.Toplevel(self); win.title('Agents'); win.geometry('360x300')
        lst = tk.Listbox(win); lst.pack(fill='both', expand=True, padx=8, pady=8)
        def refresh():
            lst.delete(0,'end')
            for a in self.store.agents_all(): lst.insert('end', f"{a['id']}: {a['name']}")
        refresh()
        btns = ttk.Frame(win); btns.pack(fill='x', padx=8, pady=4)
        ttk.Button(btns, text='Add', command=lambda: (self.store.agent_add(simpledialog.askstring('New Agent','Name:',parent=win) or ''), refresh())).pack(side='left')
        def remove():
            sel = lst.curselection();
            if not sel: return
            agent_id = int(lst.get(sel[0]).split(':',1)[0])
            if messagebox.askyesno('Delete Agent','Remove this agent?',parent=win): self.store.agent_delete(agent_id); refresh()
        ttk.Button(btns, text='Remove', command=remove).pack(side='left', padx=6)
        self.root._apply_theme_to_descendants(win, self.root.pal)

    # Tasks
    def _refresh_tasks(self):
        for i in self.tasks_tv.get_children(): self.tasks_tv.delete(i)
        p = self._get_selected_project();
        if not p: return
        self.current_tasks = self.store.tasks_for_project(p['id'])
        for t in self.current_tasks:
            self.tasks_tv.insert('', 'end', iid=str(t['id']),
                                 values=(t['title'], t['assignee'] or '', t['start_date'] or '',
                                         t['due_date'] or '', t['status'], t['created_at']))
        self._refresh_task_notes()

    def _selected_task_id(self):
        sel = self.tasks_tv.selection(); iid = sel[0] if sel else self.tasks_tv.focus()
        if not iid: return None
        try: return int(iid)
        except: return None

    def _task_dialog(self, task=None):
        p = self._get_selected_project();
        if not p: return
        dlg = tk.Toplevel(self); dlg.title('Task' + (' – Edit' if task else ' – New')); dlg.resizable(False, False)
        ttk.Label(dlg, text='Title').grid(row=0, column=0, sticky='w', padx=8, pady=6)
        title_var = tk.StringVar(value=(task['title'] if task else ''))
        ttk.Entry(dlg, textvariable=title_var, width=46).grid(row=0, column=1, padx=8)
        ttk.Label(dlg, text='Assignee').grid(row=1, column=0, sticky='w', padx=8)
        agents = self.store.agents_all(); names = ['(Unassigned)'] + [a['name'] for a in agents]
        assignee_cb = ttk.Combobox(dlg, values=names, state='readonly'); assignee_cb.grid(row=1, column=1, padx=8, sticky='w'); assignee_cb.current(0)
        if task and task['assignee_id'] is not None:
            for idx,a in enumerate(agents, start=1):
                if a['id']==task['assignee_id']: assignee_cb.current(idx); break
        ttk.Label(dlg, text='Start date (YYYY-MM-DD)').grid(row=2, column=0, sticky='w', padx=8, pady=6)
        start_var = tk.StringVar(value=(task['start_date'] if task else ''))
        ttk.Entry(dlg, textvariable=start_var, width=20).grid(row=2, column=1, padx=8, sticky='w')
        ttk.Label(dlg, text='Due date (YYYY-MM-DD)').grid(row=3, column=0, sticky='w', padx=8, pady=6)
        due_var = tk.StringVar(value=(task['due_date'] if task else ''))
        ttk.Entry(dlg, textvariable=due_var, width=20).grid(row=3, column=1, padx=8, sticky='w')
        ttk.Label(dlg, text='Status').grid(row=4, column=0, sticky='w', padx=8)
        status_cb = ttk.Combobox(dlg, values=['Open','In Progress','Blocked','Done'], state='readonly'); status_cb.grid(row=4, column=1, padx=8, sticky='w'); status_cb.set(task['status'] if task else 'Open')
        def ok():
            title = title_var.get().strip();
            if not title: messagebox.showwarning('Missing','Title is required.',parent=dlg); return
            chosen_id = None; sel_idx = assignee_cb.current();
            if sel_idx>0: chosen_id = agents[sel_idx-1]['id']
            start = start_var.get().strip() or None; due = due_var.get().strip() or None
            for label, val in [('Start date', start), ('Due date', due)]:
                if val:
                    try: datetime.strptime(val, DATE_FMT)
                    except ValueError: messagebox.showwarning('Date', f'Use YYYY-MM-DD for {label}.', parent=dlg); return
            if start and due and datetime.strptime(due, DATE_FMT) < datetime.strptime(start, DATE_FMT):
                messagebox.showwarning('Date order','Due date must be on/after Start date.',parent=dlg); return
            if task: self.store.task_update(task['id'], title, chosen_id, start, due, status_cb.get())
            else: self.store.task_add(p['id'], title, chosen_id, start, due)
            dlg.destroy(); self._refresh_tasks(); self._refresh_gantt()
        ttk.Button(dlg, text='Save', command=ok).grid(row=5, column=0, padx=8, pady=10)
        ttk.Button(dlg, text='Cancel', command=dlg.destroy).grid(row=5, column=1, padx=8, pady=10, sticky='e')
        self.root._apply_theme_to_descendants(dlg, self.root.pal)

    def _add_task(self): self._task_dialog()

    def _edit_task(self):
        tid = self._selected_task_id();
        if not tid: return
        task = None
        for t in self.current_tasks:
            if t['id']==tid: task=t; break
        self._task_dialog(task)

    def _mark_done(self):
        tid = self._selected_task_id();
        if not tid: return
        self.store.task_mark_done(tid); self._refresh_tasks(); self._refresh_gantt()

    def _delete_task(self):
        tid = self._selected_task_id();
        if not tid: return
        if messagebox.askyesno('Delete Task','Delete this task?',parent=self):
            self.store.task_delete(tid); self._refresh_tasks(); self._refresh_gantt()

    def _refresh_task_notes(self):
        self.task_notes.delete(0,'end')
        tid = self._selected_task_id();
        if not tid: return
        for n in self.store.task_notes_for_task(tid):
            self.task_notes.insert('end', f"[{n['created_at']}] {n['body'][:200]}")

    def _add_note_to_task(self):
        tid = self._selected_task_id(); p = self._get_selected_project()
        if not p or not tid: return
        body = self.task_note_text.get('1.0','end').strip();
        if not body: return
        self.store.task_note_add(p['id'], body, task_id=tid)
        self.task_note_text.delete('1.0','end'); self._refresh_task_notes(); self._refresh_notes()

    # Task Notes (all)
    def _refresh_notes(self):
        self.notes_lb.delete(0,'end')
        p = self._get_selected_project();
        if not p: return
        for n in self.store.task_notes_for_project(p['id']):
            mark = '✔ ' if n['crossed'] else ''
            prefix = f"[Task {n['task_id']}] " if n['task_id'] else '[Project] '
            self.notes_lb.insert('end', f"{mark}[{n['created_at']}] {prefix}{n['body'][:300]}")

    def _add_note_project(self):
        p = self._get_selected_project();
        if not p: return
        body = self.note_text.get('1.0','end').strip();
        if not body: return
        self.store.task_note_add(p['id'], body, task_id=None)
        self.note_text.delete('1.0','end'); self._refresh_notes()

    def _search_notes(self):
        q = self.search_var.get().strip();
        if not q: self._refresh_notes(); return
        p = self._get_selected_project();
        self.notes_lb.delete(0,'end')
        for n in self.store.search_task_notes(q, pid=p['id'] if p else None):
            mark = '✔ ' if n['crossed'] else ''
            prefix = f"[Task {n['task_id']}] " if n['task_id'] else '[Project] '
            self.notes_lb.insert('end', f"{mark}[{n['created_at']}] {prefix}{n['body'][:300]}")

    def _clear_note_search(self): self.search_var.set(''); self._refresh_notes()

    # Gantt
    def _refresh_gantt(self):
        for w in self.gantt_container.winfo_children(): w.destroy()
        p = self._get_selected_project();
        if not p: return
        tasks = self.store.tasks_for_project(p['id'])
        items = []
        for t in tasks:
            if not t['start_date'] or not t['due_date']: continue
            try:
                sd = datetime.strptime(t['start_date'], DATE_FMT)
                ed = datetime.strptime(t['due_date'], DATE_FMT)
                if ed < sd: continue
                items.append((t['title'], t['assignee'] or '', sd, ed, t['status']))
            except Exception:
                continue
        if not items:
            ttk.Label(self.gantt_container, text='Add tasks with start and due dates to see a Gantt chart.').pack()
            return
        fig, ax = plt.subplots(figsize=(8,4), dpi=120)
        pal = self.root.pal
        fg, bg, gridc = pal['fg'], pal['bg'], pal['grid']
        fig.patch.set_facecolor(bg); ax.set_facecolor(bg); ax.tick_params(colors=fg)
        for s in ax.spines.values(): s.set_color(fg)
        items.sort(key=lambda x: (x[2], x[3]))
        y_labels = [f"{title} ({assignee})" if assignee else title for title, assignee, *_ in items]
        for i,(title,assignee,sd,ed,status) in enumerate(items):
            ax.barh(i, mdates.date2num(ed)-mdates.date2num(sd), left=mdates.date2num(sd),
                    edgecolor=gridc, color=(gridc if status!='Done' else '#4CAF50'), alpha=0.7)
        ax.set_yticks(list(range(len(items)))); ax.set_yticklabels(y_labels, color=fg)
        ax.xaxis.set_major_locator(mdates.AutoDateLocator()); ax.xaxis.set_major_formatter(mdates.DateFormatter('%Y-%m-%d'))
        for lab in ax.get_xticklabels(): lab.set_rotation(30); lab.set_horizontalalignment('right'); lab.set_color(fg)
        ax.grid(True, axis='x', linestyle='--', alpha=0.3, color=gridc)
        ax.set_xlabel('Timeline', color=fg); ax.set_ylabel('Tasks', color=fg)
        fig.tight_layout()
        canvas = FigureCanvasTkAgg(fig, master=self.gantt_container)
        canvas.draw(); canvas.get_tk_widget().pack(fill='both', expand=True)

# ----------------------- Standalone Notes Tracker Window -----------------------
class NotesTrackerWindow(tk.Toplevel):
    def __init__(self, root: RootApp):
        super().__init__(root)
        self.root = root
        self.store = root.store
        self.title('Notes Tracker')
        self.geometry('900x600')

        # Custom title bar
        self._titlebar = ThemedTitleBar(self, title_getter=lambda: self.title(), palette=self.root.pal)
        body = self._titlebar.get_body()

        self._build_ui(parent=body); self._refresh_notes()
        self.root._apply_theme_to_descendants(self, self.root.pal)

    def _on_theme_changed(self, pal):
        self._titlebar.repaint(pal)
        self.root._apply_theme_to_descendants(self, pal)

    def _build_ui(self, parent):
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        top = ttk.Frame(parent); top.grid(row=0, column=0, sticky='ew', padx=10, pady=8)
        ttk.Label(top, text='Search notes:').pack(side='left')
        self.search_var = tk.StringVar(); ttk.Entry(top, textvariable=self.search_var, width=42).pack(side='left', padx=6)
        ttk.Button(top, text='Search', command=self._search).pack(side='left')
        ttk.Button(top, text='Clear', command=self._clear).pack(side='left', padx=4)

        cols = ('created','body','crossed')
        self.tv = ttk.Treeview(parent, columns=cols, show='headings', height=18)
        for c, txt, w in [('created','Created',170),('body','Note',560),('crossed','Crossed',90)]:
            self.tv.heading(c, text=txt); self.tv.column(c, width=w, anchor='w')
        self.tv.grid(row=1, column=0, sticky='nsew', padx=10)

        add_box = ttk.Frame(parent); add_box.grid(row=2, column=0, sticky='ew', padx=10, pady=(8,10))
        self.note_txt = tk.Text(add_box, height=3); self.note_txt.pack(side='left', fill='both', expand=True)
        ttk.Button(add_box, text='Add Note', command=self._add).pack(side='left', padx=6)
        ttk.Button(add_box, text='Toggle Crossed', command=self._toggle).pack(side='left')

    def _refresh_notes(self):
        for iid in self.tv.get_children(): self.tv.delete(iid)
        for r in self.store.notes_all():
            self.tv.insert('', 'end', iid=str(r['id']),
                           values=(r['created_at'], r['body'][:300], 'Yes' if r['crossed'] else 'No'))

    def _add(self):
        body = self.note_txt.get('1.0','end').strip();
        if not body: return
        self.store.note_add_standalone(body)
        self.note_txt.delete('1.0','end'); self._refresh_notes()

    def _toggle(self):
        sel = self.tv.selection();
        if not sel: messagebox.showinfo('Select Note','Select a note to toggle.',parent=self); return
        self.store.note_toggle_crossed_standalone(int(sel[0])); self._refresh_notes()

    def _search(self):
        q = self.search_var.get().strip()
        rows = self.store.search_notes_standalone(q) if q else None
        if rows is None: return self._refresh_notes()
        for iid in self.tv.get_children(): self.tv.delete(iid)
        for r in rows:
            self.tv.insert('', 'end', iid=str(r['id']),
                           values=(r['created_at'], r['body'][:300], 'Yes' if r['crossed'] else 'No'))

    def _clear(self): self.search_var.set(''); self._refresh_notes()

# ----------------------- Entrypoint -----------------------
if __name__ == '__main__':
    RootApp().mainloop()
