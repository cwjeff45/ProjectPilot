#!/usr/bin/env python3
# ProjectPilot: lightweight project/task/notes manager
# Single-file Tkinter + SQLite app tailored for a small IT team lead
# Features
# - Multiple projects
# - Checkpoints (tasks) with assignee, due date, status
# - Agents directory
# - Timestamped notes (project- or task-level)
# - Search notes across projects/tasks
# - Everything stored locally in projectpilot.db

import sqlite3
import os
from datetime import datetime
import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

DB_PATH = os.path.join(os.path.dirname(__file__), 'projectpilot.db')
DATE_FMT = '%Y-%m-%d'
TS_FMT = '%Y-%m-%d %H:%M:%S'

# ----------------------- Data layer -----------------------
class Store:
    def __init__(self, path=DB_PATH):
        self.path = path
        self.conn = sqlite3.connect(self.path)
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
                due_date TEXT,
                status TEXT NOT NULL DEFAULT 'Open',
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY(assignee_id) REFERENCES agents(id) ON DELETE SET NULL
            );

            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY,
                project_id INTEGER NOT NULL,
                task_id INTEGER,
                body TEXT NOT NULL,
                created_at TEXT NOT NULL,
                FOREIGN KEY(project_id) REFERENCES projects(id) ON DELETE CASCADE,
                FOREIGN KEY(task_id) REFERENCES tasks(id) ON DELETE CASCADE
            );
            '''
        )
        self.conn.commit()

    # ---- Projects ----
    def projects_all(self):
        return list(self.conn.execute('SELECT * FROM projects ORDER BY created_at DESC'))

    def project_add(self, name, description=''):
        now = datetime.now().strftime(TS_FMT)
        cur = self.conn.execute('INSERT INTO projects(name, description, created_at) VALUES(?,?,?)', (name, description, now))
        self.conn.commit()
        return cur.lastrowid

    def project_update(self, pid, name, description):
        self.conn.execute('UPDATE projects SET name=?, description=? WHERE id=?', (name, description, pid))
        self.conn.commit()

    def project_delete(self, pid):
        self.conn.execute('DELETE FROM projects WHERE id=?', (pid,))
        self.conn.commit()

    # ---- Agents ----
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

    # ---- Tasks ----
    def tasks_for_project(self, pid):
        sql = '''
        SELECT t.*, a.name AS assignee
        FROM tasks t
        LEFT JOIN agents a ON a.id = t.assignee_id
        WHERE t.project_id = ?
        ORDER BY CASE WHEN t.status='Open' THEN 0 ELSE 1 END, COALESCE(t.due_date, '9999-12-31')
        '''
        return list(self.conn.execute(sql, (pid,)))

    def task_add(self, project_id, title, assignee_id=None, due_date=None):
        now = datetime.now().strftime(TS_FMT)
        self.conn.execute(
            'INSERT INTO tasks(project_id, title, assignee_id, due_date, status, created_at) VALUES(?,?,?,?,"Open",?)',
            (project_id, title, assignee_id, due_date, now)
        )
        self.conn.commit()

    def task_update(self, task_id, title, assignee_id, due_date, status):
        self.conn.execute('UPDATE tasks SET title=?, assignee_id=?, due_date=?, status=? WHERE id=?',
                          (title, assignee_id, due_date, status, task_id))
        self.conn.commit()

    def task_mark_done(self, task_id):
        self.conn.execute("UPDATE tasks SET status='Done' WHERE id=?", (task_id,))
        self.conn.commit()

    def task_delete(self, task_id):
        self.conn.execute('DELETE FROM tasks WHERE id=?', (task_id,))
        self.conn.commit()

    # ---- Notes ----
    def notes_for_project(self, pid):
        return list(self.conn.execute('SELECT * FROM notes WHERE project_id=? ORDER BY created_at DESC', (pid,)))

    def notes_for_task(self, task_id):
        return list(self.conn.execute('SELECT * FROM notes WHERE task_id=? ORDER BY created_at DESC', (task_id,)))

    def note_add(self, project_id, body, task_id=None):
        now = datetime.now().strftime(TS_FMT)
        self.conn.execute('INSERT INTO notes(project_id, task_id, body, created_at) VALUES(?,?,?,?)',
                          (project_id, task_id, body, now))
        self.conn.commit()

    def note_delete(self, note_id):
        self.conn.execute('DELETE FROM notes WHERE id=?', (note_id,))
        self.conn.commit()

    def search_notes(self, query, pid=None):
        q = f'%{query.strip()}%'
        if pid:
            sql = 'SELECT * FROM notes WHERE project_id=? AND body LIKE ? ORDER BY created_at DESC'
            return list(self.conn.execute(sql, (pid, q)))
        else:
            return list(self.conn.execute('SELECT * FROM notes WHERE body LIKE ? ORDER BY created_at DESC', (q,)))

# ----------------------- UI layer -----------------------
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('ProjectPilot – Project Manager')
        self.geometry('1100x650')
        self.store = Store()
        # theme state
        self.dark = False
        self.style = ttk.Style(self)
        self._build_menu()
        self._build_ui()
        self._load_projects()
        # apply initial theme (light)
        self._set_theme(False)
    # ---- Menu / Theme ----
    def _build_menu(self):
        menubar = tk.Menu(self)
        view = tk.Menu(menubar, tearoff=0)
        self._dark_var = tk.BooleanVar(value=False)
        view.add_checkbutton(label='Dark mode', variable=self._dark_var, command=lambda: self._set_theme(self._dark_var.get()))
        menubar.add_cascade(label='View', menu=view)
        self.config(menu=menubar)

    def _set_theme(self, dark: bool):
        self.dark = dark
        # Base palette
        if dark:
            pal = {
                'bg': '#000000',
                'fg': '#39FF14',            # neon green text
                'muted': '#00FFF0',         # neon cyan for secondary text
                'accent': '#00FFF0',        # neon cyan accents
                'entry_bg': '#0A0A0A',
                'select_bg': '#00FFF0',
                'select_fg': '#000000',
                'tree_bg': '#000000',
                'tree_fg': '#39FF14',
                'tree_sel_bg': '#00FFF0',
                'tree_sel_fg': '#000000'
            }
        else:
            pal = {
                'bg': '#FFFFFF', 'fg': '#1F2328', 'muted': '#5B6168',
                'accent': '#195ADE', 'entry_bg': '#FFFFFF',
                'select_bg': '#CCE0FF', 'select_fg': '#1F2328',
                'tree_bg': '#FFFFFF', 'tree_fg': '#1F2328',
                'tree_sel_bg': '#CCE0FF', 'tree_sel_fg': '#1F2328'
            }

        # ttk base theme
        try:
            self.style.theme_use('clam')
        except tk.TclError:
            pass

        # Window background
        self.configure(bg=pal['bg'])

        # ttk styles
        for widget_style in ['TFrame','TLabel','TButton','TNotebook','TNotebook.Tab','TMenubutton']:
            self.style.configure(widget_style, background=pal['bg'], foreground=pal['fg'])
        self.style.configure('TEntry', fieldbackground=pal['entry_bg'], foreground=pal['fg'])
        self.style.configure('TCombobox', fieldbackground=pal['entry_bg'], foreground=pal['fg'], background=pal['entry_bg'])
        self.style.map('TCombobox', fieldbackground=[('readonly', pal['entry_bg'])], foreground=[('readonly', pal['fg'])])
        self.style.configure('TCombobox', fieldbackground=pal['entry_bg'], foreground=pal['fg'])
        self.style.map('TNotebook.Tab', background=[('selected', pal['entry_bg'])], foreground=[('selected', pal['fg'])])

        # Treeview
        self.style.configure('Treeview', background=pal['tree_bg'], fieldbackground=pal['tree_bg'], foreground=pal['tree_fg'])
        self.style.map('Treeview', background=[('selected', pal['tree_sel_bg'])], foreground=[('selected', pal['tree_sel_fg'])])
        self.style.configure('Treeview.Heading', background=pal['entry_bg'], foreground=pal['fg'])

        self._apply_theme(pal)

    def _apply_theme(self, pal):
        # Recursively apply to tk widgets we directly control (Listbox/Text/Entry)
        def walk(widget):
            for w in widget.winfo_children():
                # Apply to leaf tk widgets
                if isinstance(w, tk.Listbox) or isinstance(w, tk.Text) or isinstance(w, tk.Entry):
                    try:
                        # Make Text widgets visibly outlined so they're not "invisible" in dark mode
                        text_border = {'bd': 1, 'relief': 'solid'} if isinstance(w, tk.Text) else {}
                        w.configure(bg=pal['entry_bg'], fg=pal['fg'], insertbackground=pal['fg'],
                                    selectbackground=pal['select_bg'], selectforeground=pal['select_fg'],
                                    highlightthickness=1, **text_border)
                    except tk.TclError:
                        pass
                # Frame background for Toplevels and Frames
                try:
                    if isinstance(w, (tk.Toplevel, tk.Frame)):
                        w.configure(bg=pal['bg'])
                except tk.TclError:
                    pass
                walk(w)
        # walk the whole app
        walk(self)

        # Tabs title label
        try:
            self.project_title.configure(background=pal['bg'], foreground=pal['fg'])
        except Exception:
            pass

    def _theme_container(self, container, pal):
        """Apply palette to a given toplevel/dialog and its children."""
        try:
            container.configure(bg=pal['bg'])
        except Exception:
            pass
        for w in container.winfo_children():
            try:
                if isinstance(w, (tk.Frame,)):
                    w.configure(bg=pal['bg'])
                if isinstance(w, (tk.Listbox, tk.Text, tk.Entry)):
                    # Visible borders for Text widgets
                    text_border = {'bd': 1, 'relief': 'solid'} if isinstance(w, tk.Text) else {}
                    w.configure(bg=pal['entry_bg'], fg=pal['fg'], insertbackground=pal['fg'],
                                selectbackground=pal['select_bg'], selectforeground=pal['select_fg'],
                                highlightthickness=1, **text_border)
            except Exception:
                pass
            # recurse
            self._theme_container(w, pal)

        # Update after styling
        container.update_idletasks()

        # end _theme_container

        # Tabs title label
        try:
            self.project_title.configure(background=pal['bg'], foreground=pal['fg'])
        except Exception:
            pass

    # ---- UI Build ----
    def _build_ui(self):
        self.columnconfigure(0, weight=0)
        self.columnconfigure(1, weight=1)
        self.rowconfigure(0, weight=1)

        # Left: Projects panel
        left = ttk.Frame(self, padding=10)
        left.grid(row=0, column=0, sticky='ns')
        ttk.Label(left, text='Projects', font=('Segoe UI', 11, 'bold')).pack(anchor='w')
        self.projects_lb = tk.Listbox(left, width=28, height=25)
        self.projects_lb.pack(fill='y', expand=False)
        self.projects_lb.bind('<<ListboxSelect>>', lambda e: self._on_project_select())

        btns = ttk.Frame(left)
        btns.pack(fill='x', pady=6)
        ttk.Button(btns, text='Add', command=self._add_project).pack(side='left', expand=True, fill='x')
        ttk.Button(btns, text='Edit', command=self._edit_project).pack(side='left', expand=True, fill='x')
        ttk.Button(btns, text='Delete', command=self._delete_project).pack(side='left', expand=True, fill='x')

        ttk.Separator(left, orient='horizontal').pack(fill='x', pady=6)
        ttk.Button(left, text='Manage Agents', command=self._manage_agents).pack(fill='x')

        # Right: Tabs
        right = ttk.Frame(self, padding=10)
        right.grid(row=0, column=1, sticky='nsew')
        right.rowconfigure(1, weight=1)
        right.columnconfigure(0, weight=1)

        self.project_title = ttk.Label(right, text='Select a project', font=('Segoe UI', 12, 'bold'))
        self.project_title.grid(row=0, column=0, sticky='w')

        self.tabs = ttk.Notebook(right)
        self.tabs.grid(row=1, column=0, sticky='nsew')

        # Tasks tab
        self.tab_tasks = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_tasks, text='Tasks')
        self._build_tasks_tab()

        # Notes tab
        self.tab_notes = ttk.Frame(self.tabs, padding=8)
        self.tabs.add(self.tab_notes, text='Notes')
        self._build_notes_tab()

    # ---- Tasks tab ----
    def _build_tasks_tab(self):
        top = ttk.Frame(self.tab_tasks)
        top.pack(fill='x')
        ttk.Button(top, text='Add Task', command=self._add_task).pack(side='left')
        ttk.Button(top, text='Edit Task', command=self._edit_task).pack(side='left', padx=6)
        ttk.Button(top, text='Mark Done', command=self._mark_done).pack(side='left')
        ttk.Button(top, text='Delete', command=self._delete_task).pack(side='left', padx=6)

        cols = ('title','assignee','due','status','created')
        self.tasks_tv = ttk.Treeview(self.tab_tasks, columns=cols, show='headings', height=16)
        for c, txt, w in [
            ('title','Title',300),
            ('assignee','Assignee',140),
            ('due','Due',100),
            ('status','Status',90),
            ('created','Created',150)
        ]:
            self.tasks_tv.heading(c, text=txt)
            self.tasks_tv.column(c, width=w, anchor='w')
        self.tasks_tv.pack(fill='both', expand=True, pady=6)
        # Also allow double-click to edit
        self.tasks_tv.bind('<Double-1>', lambda e: self._edit_task())

        # Notes for selected task
        ttk.Label(self.tab_tasks, text='Task Notes', font=('Segoe UI', 10, 'bold')).pack(anchor='w')
        self.task_notes = tk.Listbox(self.tab_tasks, height=7)
        self.task_notes.pack(fill='both', expand=True)

        add_box = ttk.Frame(self.tab_tasks)
        add_box.pack(fill='x', pady=4)
        self.task_note_text = tk.Text(add_box, height=3)
        # The theme system will add a visible border to Text widgets; leave default here
        self.task_note_text.pack(side='left', fill='both', expand=True)
        ttk.Button(add_box, text='Add Note to Selected Task', command=self._add_note_to_task).pack(side='left', padx=6)

        self.tasks_tv.bind('<<TreeviewSelect>>', lambda e: self._refresh_task_notes())

    # ---- Notes tab ----
    def _build_notes_tab(self):
        search_bar = ttk.Frame(self.tab_notes)
        search_bar.pack(fill='x')
        ttk.Label(search_bar, text='Search notes:').pack(side='left')
        self.search_var = tk.StringVar()
        ent = ttk.Entry(search_bar, textvariable=self.search_var, width=40)
        ent.pack(side='left', padx=6)
        ttk.Button(search_bar, text='Search', command=self._search_notes).pack(side='left')
        ttk.Button(search_bar, text='Clear', command=self._clear_note_search).pack(side='left', padx=4)

        self.notes_lb = tk.Listbox(self.tab_notes)
        self.notes_lb.pack(fill='both', expand=True, pady=6)

        add_box = ttk.Frame(self.tab_notes)
        add_box.pack(fill='x')
        self.note_text = tk.Text(add_box, height=4)
        self.note_text.pack(side='left', fill='both', expand=True)
        ttk.Button(add_box, text='Add Project Note', command=self._add_note_project).pack(side='left', padx=6)

    # ----------------------- Project handlers -----------------------
    def _load_projects(self):
        self.projects_lb.delete(0, 'end')
        self.projects = self.store.projects_all()
        for p in self.projects:
            self.projects_lb.insert('end', f"{p['name']}")
        if self.projects:
            self.projects_lb.select_set(0)
            self._on_project_select()

    def _get_selected_project(self):
        sel = self.projects_lb.curselection()
        if not sel:
            return None
        return self.projects[sel[0]]

    def _on_project_select(self):
        p = self._get_selected_project()
        if not p:
            self.project_title.config(text='Select a project')
            return
        self.project_title.config(text=f"Project: {p['name']}")
        self._refresh_tasks()
        self._refresh_notes()

    def _add_project(self):
        name = simpledialog.askstring('New Project', 'Project name:')
        if not name:
            return
        desc = simpledialog.askstring('New Project', 'Description (optional):') or ''
        self.store.project_add(name, desc)
        self._load_projects()

    def _edit_project(self):
        p = self._get_selected_project()
        if not p:
            return
        name = simpledialog.askstring('Edit Project', 'Project name:', initialvalue=p['name'])
        if not name:
            return
        desc = simpledialog.askstring('Edit Project', 'Description:', initialvalue=p['description']) or ''
        self.store.project_update(p['id'], name, desc)
        self._load_projects()

    def _delete_project(self):
        p = self._get_selected_project()
        if not p:
            return
        if messagebox.askyesno('Delete Project', f"Delete '{p['name']}' and all its tasks/notes?"):
            self.store.project_delete(p['id'])
            self._load_projects()

    # ----------------------- Agent management -----------------------
    def _manage_agents(self):
        win = tk.Toplevel(self)
        win.title('Agents')
        win.geometry('360x300')
        lst = tk.Listbox(win)
        lst.pack(fill='both', expand=True, padx=8, pady=8)

        def refresh():
            lst.delete(0,'end')
            agents = self.store.agents_all()
            for a in agents:
                lst.insert('end', f"{a['id']}: {a['name']}")
        refresh()

        btns = ttk.Frame(win)
        btns.pack(fill='x', padx=8, pady=4)
        def add():
            name = simpledialog.askstring('New Agent', 'Name:', parent=win)
            if name:
                rid = self.store.agent_add(name)
                if rid is None:
                    messagebox.showwarning('Duplicate', 'Agent already exists.')
                refresh()
        def remove():
            sel = lst.curselection()
            if not sel:
                return
            txt = lst.get(sel[0])
            agent_id = int(txt.split(':',1)[0])
            if messagebox.askyesno('Delete Agent', 'Remove this agent?'):
                self.store.agent_delete(agent_id)
                refresh()
        ttk.Button(btns, text='Add', command=add).pack(side='left')
        ttk.Button(btns, text='Remove', command=remove).pack(side='left', padx=6)

    # ----------------------- Tasks handlers -----------------------
    def _refresh_tasks(self):
        for i in self.tasks_tv.get_children():
            self.tasks_tv.delete(i)
        p = self._get_selected_project()
        if not p:
            return
        self.current_tasks = self.store.tasks_for_project(p['id'])
        for t in self.current_tasks:
            self.tasks_tv.insert('', 'end', iid=str(t['id']), values=(
                t['title'], t['assignee'] or '', t['due_date'] or '', t['status'], t['created_at']
            ))
        self._refresh_task_notes()

    def _selected_task_id(self):
        # Prefer current selection; if empty, try focused row
        sel = self.tasks_tv.selection()
        iid = sel[0] if sel else self.tasks_tv.focus()
        if not iid:
            return None
        try:
            return int(iid)
        except (TypeError, ValueError):
            return None

    def _task_dialog(self, task=None):
        p = self._get_selected_project()
        if not p:
            return
        dlg = tk.Toplevel(self)
        dlg.title('Task' + (' – Edit' if task else ' – New'))
        dlg.resizable(False, False)
        try:
            dlg.configure(bg=self.style.lookup('TFrame', 'background'))
        except Exception:
            pass

        ttk.Label(dlg, text='Title').grid(row=0, column=0, sticky='w', padx=8, pady=6)
        title_var = tk.StringVar(value=(task['title'] if task else ''))
        ttk.Entry(dlg, textvariable=title_var, width=46).grid(row=0, column=1, padx=8)

        ttk.Label(dlg, text='Assignee').grid(row=1, column=0, sticky='w', padx=8)
        agents = self.store.agents_all()
        names = ['(Unassigned)'] + [a['name'] for a in agents]
        assignee_cb = ttk.Combobox(dlg, values=names, state='readonly')
        assignee_cb.grid(row=1, column=1, padx=8, sticky='w')
        assignee_cb.current(0)
        if task and task['assignee_id']:
            for idx,a in enumerate(agents, start=1):
                if a['id']==task['assignee_id']:
                    assignee_cb.current(idx)
                    break

        ttk.Label(dlg, text='Due date (YYYY-MM-DD)').grid(row=2, column=0, sticky='w', padx=8, pady=6)
        due_var = tk.StringVar(value=(task['due_date'] if task else ''))
        ttk.Entry(dlg, textvariable=due_var, width=20).grid(row=2, column=1, padx=8, sticky='w')

        ttk.Label(dlg, text='Status').grid(row=3, column=0, sticky='w', padx=8)
        status_cb = ttk.Combobox(dlg, values=['Open','In Progress','Blocked','Done'], state='readonly')
        status_cb.grid(row=3, column=1, padx=8, sticky='w')
        status_cb.set(task['status'] if task else 'Open')

        def ok():
            title = title_var.get().strip()
            if not title:
                messagebox.showwarning('Missing', 'Title is required.', parent=dlg)
                return
            sel_idx = assignee_cb.current()
            chosen_id = None
            if sel_idx>0:
                chosen_id = self.store.agents_all()[sel_idx-1]['id']
            due = due_var.get().strip() or None
            if due:
                try:
                    datetime.strptime(due, DATE_FMT)
                except ValueError:
                    messagebox.showwarning('Date', 'Use YYYY-MM-DD.', parent=dlg)
                    return
            if task:
                self.store.task_update(task['id'], title, chosen_id, due, status_cb.get())
            else:
                self.store.task_add(p['id'], title, chosen_id, due)
            dlg.destroy()
            self._refresh_tasks()
        ttk.Button(dlg, text='Save', command=ok).grid(row=4, column=0, padx=8, pady=10)
        ttk.Button(dlg, text='Cancel', command=dlg.destroy).grid(row=4, column=1, padx=8, pady=10, sticky='e')
        # Apply current theme to dialog
        self._theme_container(dlg, {
            'bg': self.cget('bg'),
            'fg': self.style.lookup('TLabel', 'foreground') or '#39FF14',
            'entry_bg': '#0A0A0A' if self.dark else '#FFFFFF',
            'select_bg': '#00FFF0' if self.dark else '#CCE0FF',
            'select_fg': '#000000' if self.dark else '#1F2328'
        })

    def _add_task(self):
        self._task_dialog()

    def _edit_task(self):
        tid = self._selected_task_id()
        if not tid:
            return
        # fetch task row
        task = None
        for t in self.current_tasks:
            if t['id']==tid:
                task=t
                break
        self._task_dialog(task)

    def _mark_done(self):
        tid = self._selected_task_id()
        if not tid:
            return
        self.store.task_mark_done(tid)
        self._refresh_tasks()

    def _delete_task(self):
        tid = self._selected_task_id()
        if not tid:
            return
        if messagebox.askyesno('Delete Task', 'Delete this task?'):
            self.store.task_delete(tid)
            self._refresh_tasks()

    def _refresh_task_notes(self):
        self.task_notes.delete(0,'end')
        tid = self._selected_task_id()
        if not tid:
            return
        notes = self.store.notes_for_task(tid)
        for n in notes:
            self.task_notes.insert('end', f"[{n['created_at']}] {n['body'][:200]}")

    def _add_note_to_task(self):
        tid = self._selected_task_id()
        p = self._get_selected_project()
        if not p:
            return
        body = self.task_note_text.get('1.0','end').strip()
        if not body:
            return
        if not tid:
            messagebox.showinfo('Select Task', 'Select a task to attach the note.')
            return
        self.store.note_add(p['id'], body, task_id=tid)
        self.task_note_text.delete('1.0','end')
        self._refresh_task_notes()
        self._refresh_notes()

    # ----------------------- Notes handlers -----------------------
    def _refresh_notes(self):
        self.notes_lb.delete(0,'end')
        p = self._get_selected_project()
        if not p:
            return
        notes = self.store.notes_for_project(p['id'])
        for n in notes:
            prefix = f"[Task {n['task_id']}] " if n['task_id'] else ''
            self.notes_lb.insert('end', f"[{n['created_at']}] {prefix}{n['body'][:300]}")

    def _add_note_project(self):
        p = self._get_selected_project()
        if not p:
            return
        body = self.note_text.get('1.0','end').strip()
        if not body:
            return
        self.store.note_add(p['id'], body)
        self.note_text.delete('1.0','end')
        self._refresh_notes()

    def _search_notes(self):
        q = self.search_var.get().strip()
        if not q:
            self._refresh_notes()
            return
        p = self._get_selected_project()
        results = self.store.search_notes(q, pid=p['id'] if p else None)
        self.notes_lb.delete(0,'end')
        for n in results:
            prefix = f"[Task {n['task_id']}] " if n['task_id'] else ''
            self.notes_lb.insert('end', f"[{n['created_at']}] {prefix}{n['body'][:300]}")

    def _clear_note_search(self):
        self.search_var.set('')
        self._refresh_notes()


if __name__ == '__main__':
    App().mainloop()
