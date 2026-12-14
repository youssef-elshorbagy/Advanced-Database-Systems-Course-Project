import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import messagebox, ttk

try:
    import psycopg2
except ImportError:  # shown nicely in the GUI
    psycopg2 = None





# ==========================================================================
# POPULATION LOGIC PART
# ==========================================================================

# --- Dataset definitions ---------------------------------------------------
DATASETS = {
    "small": dict(
        key="small", title="Small dataset", db="cupdb",
        matches=2_680, per_match=22, pele=118, batch=2_680,
    ),
    "large": dict(
        key="large", title="Large dataset", db="cupdb_big",
        matches=15_000_000, per_match=10, pele=250_000, batch=100_000,
    ),
}
for _d in DATASETS.values():
    _d["players"] = _d["matches"] * _d["per_match"]

FIRST = ["ahmed", "mohamed", "omar", "youssef", "karim", "hassan", "ali", "tarek",
         "john", "carlos", "luis", "marco", "pedro", "david", "james", "ivan",
         "sergio", "diego", "andre", "lucas", "mateo", "hugo", "leo", "noah"]
LAST = ["hassan", "ibrahim", "mostafa", "silva", "santos", "garcia", "rossi",
        "muller", "smith", "jones", "costa", "ramos", "diaz", "lopez", "fernandez",
        "torres", "kovac", "petrov", "nielsen", "dubois", "moreau", "ferrari"]
ROUNDS = ["32nd", "16th", "quarter_final", "SemiFinal", "Final"]


class Cancelled(Exception):
    pass


# --- Database helpers: connect, check status, populate ---------------------
def connect(p, dbname):
    return psycopg2.connect(host=p["host"], port=p["port"], user=p["user"],
                            password=p["password"], dbname=dbname,
                            connect_timeout=8)


def database_exists(p, db):
    conn = connect(p, "postgres")
    try:
        cur = conn.cursor()
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (db,))
        return cur.fetchone() is not None
    finally:
        conn.close()


def ensure_database(p, db):
    if database_exists(p, db):
        return
    conn = connect(p, "postgres")
    try:
        conn.autocommit = True  # CREATE DATABASE cannot run in a transaction
        conn.cursor().execute('CREATE DATABASE "%s"' % db)
    finally:
        conn.close()


def read_counts(cur):
    cur.execute("SELECT COUNT(*) FROM cup_matches")
    matches = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM played_in")
    players = cur.fetchone()[0]
    cur.execute("SELECT COUNT(*) FROM played_in WHERE name LIKE '%pele%'")
    pele = cur.fetchone()[0]
    return matches, players, pele


def check_status(p, ds):
    """Return (state, counts).  state: nodb | notables | populated | different"""
    if not database_exists(p, ds["db"]):
        return "nodb", None
    conn = connect(p, ds["db"])
    try:
        cur = conn.cursor()
        cur.execute("SELECT to_regclass('public.cup_matches') IS NOT NULL "
                    "AND to_regclass('public.played_in') IS NOT NULL")
        if not cur.fetchone()[0]:
            return "notables", None
        counts = read_counts(cur)
    finally:
        conn.close()
    expected = (ds["matches"], ds["players"], ds["pele"])
    return ("populated" if counts == expected else "different"), counts


def populate(p, ds, progress, cancel):
    """Drop + recreate the two tables of this dataset and load them.
    progress(fraction, text) is called as the work advances."""
    progress(0.0, "Creating database %s if needed..." % ds["db"])
    ensure_database(p, ds["db"])
    conn = connect(p, ds["db"])
    try:
        cur = conn.cursor()
        cur.execute("SET synchronous_commit = off")  # faster bulk load
        cur.execute("DROP TABLE IF EXISTS played_in; DROP TABLE IF EXISTS cup_matches;")
        # Primary keys are added after loading: much faster for the large dataset.
        cur.execute("""
            CREATE TABLE cup_matches (
                mid INT, round VARCHAR(20), year INT,
                num_ratings INT, rating NUMERIC(3,1));
            CREATE TABLE played_in (
                mid INT, name VARCHAR(50), year INT, position INT);
        """)
        conn.commit()

        total_matches, per = ds["matches"], ds["per_match"]
        step = ds["players"] // ds["pele"]  # every step-th player is a "pele"
        n_batches = -(-total_matches // ds["batch"])

        for b in range(n_batches):
            if cancel.is_set():
                raise Cancelled()
            lo = b * ds["batch"] + 1
            hi = min(total_matches, lo + ds["batch"] - 1)
            args = dict(lo=lo, hi=hi, per=per, step=step,
                        first=FIRST, last=LAST, rounds=ROUNDS)
            cur.execute("""
                INSERT INTO cup_matches
                SELECT g, (%(rounds)s::text[])[1 + g %% 5], 1990 + g %% 30,
                       (random() * 100000)::int,
                       round((1 + random() * 9)::numeric, 1)
                FROM generate_series(%(lo)s, %(hi)s) g
            """, args)
            cur.execute("""
                INSERT INTO played_in (mid, name, year, position)
                SELECT mid,
                       CASE WHEN n %% %(step)s = 0 THEN 'pele' ELSE fn END
                           || ' ' || ln || ' ' || n,
                       1990 + mid %% 30,
                       ((p - 1) %% 11) + 1
                FROM (
                    SELECT g AS mid, p,
                           (g - 1)::bigint * %(per)s + p AS n,
                           (%(first)s::text[])[1 + floor(random() * %(nf)s)::int] AS fn,
                           (%(last)s::text[])[1 + floor(random() * %(nl)s)::int]  AS ln
                    FROM generate_series(%(lo)s, %(hi)s) g,
                         generate_series(1, %(per)s) p
                ) s
            """, dict(args, nf=len(FIRST), nl=len(LAST)))
            conn.commit()
            progress(0.90 * (b + 1) / n_batches,
                     "Loaded %s of %s matches" % (format(hi, ","), format(total_matches, ",")))

        if cancel.is_set():
            raise Cancelled()
        progress(0.90, "Building primary key on cup_matches...")
        cur.execute("ALTER TABLE cup_matches ADD PRIMARY KEY (mid)")
        conn.commit()
        progress(0.94, "Building primary key on played_in (can take a while)...")
        cur.execute("ALTER TABLE played_in ADD PRIMARY KEY (mid, name)")
        conn.commit()
        progress(0.97, "Collecting statistics (ANALYZE)...")
        conn.autocommit = True
        cur.execute("ANALYZE cup_matches")
        cur.execute("ANALYZE played_in")
        progress(0.99, "Counting rows...")
        counts = read_counts(cur)
        progress(1.0, "Done")
        return counts
    finally:
        conn.close()






# ==========================================================================
# GUI PART
# ==========================================================================

BG = "#0b1220"        # window
PANEL = "#151f33"     # cards
FIELD = "#0f1829"     # inputs / table body
LINE = "#2a3854"
TEXT = "#e5e9f0"
MUTED = "#8b9bb8"
ACCENT = "#38bdf8"
GREEN = "#4ade80"
AMBER = "#fbbf24"
RED = "#f87171"

STATE_TEXT = {
    "unknown":   ("Not checked yet", MUTED),
    "checking":  ("Checking...", ACCENT),
    "nodb":      ("Not populated (database does not exist yet)", AMBER),
    "notables":  ("Not populated (tables are missing)", AMBER),
    "populated": ("✔  Already populated", GREEN),
    "different": ("Tables exist but the counts are different", RED),
    "loading":   ("Populating...", ACCENT),
    "error":     ("Could not check (see log)", RED),
}


def fmt(n):
    return "–" if n is None else format(n, ",")


def setup_style(root):
    root.configure(bg=BG)
    st = ttk.Style()
    st.theme_use("clam")
    st.configure(".", background=BG, foreground=TEXT, fieldbackground=FIELD,
                 bordercolor=LINE, lightcolor=LINE, darkcolor=LINE,
                 troughcolor=FIELD, font=("Segoe UI", 10))
    st.configure("TFrame", background=BG)
    st.configure("Card.TFrame", background=PANEL)
    st.configure("TLabel", background=BG, foreground=TEXT)
    st.configure("Card.TLabel", background=PANEL, foreground=TEXT)
    st.configure("Muted.TLabel", background=PANEL, foreground=MUTED)
    st.configure("Title.TLabel", background=BG, foreground=TEXT, font=("Segoe UI", 16, "bold"))
    st.configure("Sub.TLabel", background=BG, foreground=MUTED)
    st.configure("Head.TLabel", background=PANEL, foreground=TEXT, font=("Segoe UI", 12, "bold"))
    st.configure("TEntry", fieldbackground=FIELD, foreground=TEXT, insertcolor=TEXT,
                 bordercolor=LINE, padding=4)
    st.map("TEntry", bordercolor=[("focus", ACCENT)])
    st.configure("TButton", background="#22304d", foreground=TEXT, bordercolor=LINE,
                 padding=(12, 6), focuscolor="#22304d")
    st.map("TButton", background=[("active", "#2d3f66"), ("disabled", "#18233a")],
           foreground=[("disabled", "#566580")])
    st.configure("Accent.TButton", background="#0ea5e9", foreground="#04121f",
                 bordercolor="#0ea5e9", padding=(14, 6), font=("Segoe UI", 10, "bold"))
    st.map("Accent.TButton", background=[("active", "#38bdf8"), ("disabled", "#18323f")],
           foreground=[("disabled", "#566580")])
    st.configure("Horizontal.TProgressbar", background=ACCENT, troughcolor=FIELD,
                 bordercolor=LINE, lightcolor=ACCENT, darkcolor=ACCENT)
    st.configure("Vertical.TScrollbar", background="#22304d", troughcolor=FIELD,
                 bordercolor=LINE, arrowcolor=MUTED)
    st.configure("Counts.Treeview", background=FIELD, fieldbackground=FIELD,
                 foreground=TEXT, rowheight=30, borderwidth=0, bordercolor=LINE)
    st.configure("Counts.Treeview.Heading", background="#22304d", foreground=MUTED,
                 relief="flat", font=("Segoe UI", 9, "bold"), padding=6)
    st.map("Counts.Treeview", background=[("selected", FIELD)],
           foreground=[("selected", TEXT)])
    st.map("Counts.Treeview.Heading", background=[("active", "#22304d")])


ROWS = ["cup_matches rows", "played_in rows", "names containing “pele”"]


class Card:
    """One dataset panel: description, status, results table, two buttons."""

    def __init__(self, app, parent, ds):
        self.app, self.ds = app, ds
        self.frame = ttk.Frame(parent, style="Card.TFrame", padding=16)
        ttk.Label(self.frame, text=ds["title"], style="Head.TLabel").pack(anchor="w")
        ttk.Label(self.frame, text="Database:  %s   ·   %s players per match" % (
            ds["db"], ds["per_match"]), style="Muted.TLabel").pack(anchor="w", pady=(0, 10))

        self.status = tk.Label(self.frame, anchor="w", bg=PANEL,
                               font=("Segoe UI", 10, "bold"))
        self.status.pack(fill="x", pady=(0, 8))

        self.table = ttk.Treeview(self.frame, style="Counts.Treeview", height=3,
                                  columns=("expected", "found", "ok"), selectmode="none")
        self.table.heading("#0", text="Count", anchor="w")
        self.table.heading("expected", text="Expected", anchor="e")
        self.table.heading("found", text="Found", anchor="e")
        self.table.heading("ok", text="", anchor="center")
        self.table.column("#0", width=170, stretch=True, anchor="w")
        self.table.column("expected", width=105, anchor="e", stretch=False)
        self.table.column("found", width=105, anchor="e", stretch=False)
        self.table.column("ok", width=34, anchor="center", stretch=False)
        self.table.tag_configure("ok", foreground=GREEN)
        self.table.tag_configure("bad", foreground=RED)
        self.table.tag_configure("none", foreground=TEXT)
        self.expected = (ds["matches"], ds["players"], ds["pele"])
        self.iids = [self.table.insert("", "end", text=name) for name in ROWS]
        self.table.pack(fill="x")

        row = ttk.Frame(self.frame, style="Card.TFrame")
        row.pack(fill="x", pady=(14, 0))
        self.btn_check = ttk.Button(row, text="Check status",
                                    command=lambda: app.start_check([self]))
        self.btn_check.pack(side="left")
        self.btn_pop = ttk.Button(row, text="Populate", style="Accent.TButton",
                                  command=lambda: app.on_populate(self))
        self.btn_pop.pack(side="right")
        self.state, self.counts = "unknown", None
        self.set_state("unknown")

    def set_state(self, state, counts=None):
        self.state = state
        text, color = STATE_TEXT[state]
        self.status.config(text=text, fg=color)
        if state in ("populated", "different"):
            self.counts = counts
        elif state in ("nodb", "notables"):
            self.counts = None
        self.refresh_table()

    def refresh_table(self):
        c = self.counts
        for i, iid in enumerate(self.iids):
            found = c[i] if c else None
            if found is None:
                mark, tag = "", "none"
            elif found == self.expected[i]:
                mark, tag = "✔", "ok"
            else:
                mark, tag = "✖", "bad"
            self.table.item(iid, values=(fmt(self.expected[i]), fmt(found), mark), tags=(tag,))

    def enable(self, on):
        st = "normal" if on else "disabled"
        self.btn_check.config(state=st)
        self.btn_pop.config(state=st)


class App:
    def __init__(self, root):
        self.root = root
        root.title("Cup database populator")
        root.minsize(900, 700)
        setup_style(root)
        self.q = queue.Queue()
        self.busy = False
        self.cancel = threading.Event()

        main = ttk.Frame(root, padding=(20, 16))
        main.pack(fill="both", expand=True)

        ttk.Label(main, text="Cup database populator", style="Title.TLabel").pack(anchor="w")
        ttk.Label(main, text="Advanced Database Technology project  ·  PostgreSQL",
                  style="Sub.TLabel").pack(anchor="w", pady=(0, 14))

        conn = ttk.Frame(main, style="Card.TFrame", padding=(16, 12))
        conn.pack(fill="x")
        self.vars = {}
        for i, (label, key, default, show, width) in enumerate([
                ("Host", "host", "localhost", "", 16), ("Port", "port", "5432", "", 7),
                ("User", "user", "postgres", "", 14), ("Password", "password", "", "•", 16)]):
            ttk.Label(conn, text=label, style="Muted.TLabel").grid(
                row=0, column=2 * i, sticky="w", padx=(0, 6))
            v = tk.StringVar(value=default)
            ttk.Entry(conn, textvariable=v, width=width, show=show).grid(
                row=0, column=2 * i + 1, padx=(0, 14))
            self.vars[key] = v
        self.btn_all = ttk.Button(conn, text="Check both",
                                  command=lambda: self.start_check(self.cards))
        self.btn_all.grid(row=0, column=8, sticky="e")
        conn.columnconfigure(8, weight=1)

        cards = ttk.Frame(main)
        cards.pack(fill="x", pady=14)
        self.cards = []
        for i, key in enumerate(["small", "large"]):
            c = Card(self, cards, DATASETS[key])
            c.frame.grid(row=0, column=i, sticky="nsew",
                         padx=(0, 7) if i == 0 else (7, 0))
            cards.columnconfigure(i, weight=1, uniform="c")
            self.cards.append(c)

        pr = ttk.Frame(main)
        pr.pack(fill="x")
        self.progress = ttk.Progressbar(pr, maximum=100)
        self.progress.pack(side="left", fill="x", expand=True)
        self.btn_cancel = ttk.Button(pr, text="Cancel", state="disabled",
                                     command=self.cancel.set)
        self.btn_cancel.pack(side="right", padx=(10, 0))
        self.progress_text = tk.StringVar(value="Idle")
        ttk.Label(main, textvariable=self.progress_text, style="Sub.TLabel").pack(
            anchor="w", pady=(4, 10))

        ttk.Label(main, text="Log", style="Sub.TLabel").pack(anchor="w")
        logf = ttk.Frame(main)
        logf.pack(fill="both", expand=True)
        self.log = tk.Text(logf, height=9, wrap="word", state="disabled",
                           font=("Consolas", 9), bg=FIELD, fg="#cbd5e1", relief="flat",
                           padx=10, pady=8, insertbackground=TEXT,
                           highlightthickness=1, highlightbackground=LINE)
        sb = ttk.Scrollbar(logf, command=self.log.yview)
        self.log.config(yscrollcommand=sb.set)
        self.log.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")

        self.write("Python: %s" % sys.executable)
        root.after(100, self.pump)
        root.after(300, self.ensure_driver)

    # ---- missing-package handling --------------------------------------
    def ensure_driver(self):
        """Offer to install psycopg2 into THIS Python if it is missing."""
        global psycopg2
        if psycopg2 is not None:
            self.write("Enter the password of your postgres user, then press "
                       "'Check both' or 'Populate'.")
            return True
        self.write("The package psycopg2 is not installed for this Python.")
        if not messagebox.askyesno(
                "Missing package",
                "The package 'psycopg2-binary' is not installed for the Python that is "
                "running this program:\n\n    %s\n\nInstall it now? (needs internet, takes a few seconds)"
                % sys.executable, icon="question"):
            self.write("Not installed. Without it the program cannot talk to PostgreSQL.")
            return False
        self.set_busy("checking")
        self.progress_text.set("Installing psycopg2-binary...")
        self.progress.config(mode="indeterminate")
        self.progress.start(12)

        def work():
            r = subprocess.run([sys.executable, "-m", "pip", "install", "psycopg2-binary"],
                               capture_output=True, text=True)
            self.q.put(("installed", r.returncode, (r.stdout + r.stderr)[-600:]))
        self.run_in_thread(work)
        return False

    def ev_installed(self, code, output):
        global psycopg2
        self.progress.stop()
        self.progress.config(mode="determinate", value=0)
        self.set_busy(False)
        self.progress_text.set("Idle")
        if code == 0:
            try:
                import importlib
                importlib.invalidate_caches()
                psycopg2 = importlib.import_module("psycopg2")
                self.write("psycopg2 installed. Enter the password, then press 'Check both'.")
                return
            except ImportError:
                pass
        self.write("Install failed:\n" + output)
        messagebox.showerror("Install failed",
                             "Could not install psycopg2-binary automatically.\n\n"
                             "Open a terminal and run:\n\n    \"%s\" -m pip install psycopg2-binary"
                             % sys.executable)

    # ---- helpers ------------------------------------------------------
    def params(self):
        p = {k: v.get().strip() for k, v in self.vars.items()}
        p["password"] = self.vars["password"].get()  # keep exactly as typed
        return p

    def write(self, text):
        self.log.config(state="normal")
        self.log.insert("end", time.strftime("[%H:%M:%S] ") + text + "\n")
        self.log.see("end")
        self.log.config(state="disabled")

    def set_busy(self, on):
        self.busy = bool(on)
        for c in self.cards:
            c.enable(not on)
        self.btn_all.config(state="disabled" if on else "normal")
        self.btn_cancel.config(state="normal" if on == "loading" else "disabled")

    def friendly(self, e):
        s = str(e).strip()
        if "password authentication failed" in s:
            return "Wrong password for this PostgreSQL user."
        if "could not connect" in s or "Connection refused" in s or "timeout" in s.lower():
            return "Cannot reach PostgreSQL. Check that the server is running and the host/port are right."
        return s

    def driver_ok(self):
        if psycopg2 is None:
            self.ensure_driver()
            return False
        return True

    # ---- worker plumbing ---------------------------------------------
    def run_in_thread(self, fn):
        threading.Thread(target=fn, daemon=True).start()

    def pump(self):
        try:
            while True:
                kind, *rest = self.q.get_nowait()
                getattr(self, "ev_" + kind)(*rest)
        except queue.Empty:
            pass
        self.root.after(100, self.pump)

    def ev_log(self, text):
        self.write(text)

    def ev_progress(self, frac, text):
        self.progress["value"] = frac * 100
        self.progress_text.set(text)

    def ev_state(self, key, state, counts):
        next(c for c in self.cards if c.ds["key"] == key).set_state(state, counts)

    def ev_idle(self):
        self.set_busy(False)
        self.progress_text.set("Idle")

    def ev_popup(self, kind, title, msg):
        (messagebox.showinfo if kind == "info" else messagebox.showerror)(title, msg)

    # ---- actions -------------------------------------------------------
    def start_check(self, cards):
        if self.busy or not self.driver_ok():
            return
        p = self.params()
        self.set_busy("checking")
        for c in cards:
            c.set_state("checking")
        self.progress["value"] = 0
        self.progress_text.set("Checking... (counting the large dataset can take a minute or more)")

        def work():
            for c in cards:
                ds = c.ds
                try:
                    self.q.put(("log", "Checking %s (database %s)..." % (ds["title"], ds["db"])))
                    state, counts = check_status(p, ds)
                    self.q.put(("state", ds["key"], state, counts))
                    self.q.put(("log", self.describe(ds, state, counts)))
                except Exception as e:  # noqa
                    self.q.put(("state", ds["key"], "error", None))
                    self.q.put(("log", "Error: " + self.friendly(e)))
            self.q.put(("idle",))
        self.run_in_thread(work)

    @staticmethod
    def describe(ds, state, counts):
        if state == "populated":
            return ("%s is already populated: cup_matches=%s, played_in=%s, pele=%s"
                    % ((ds["title"],) + tuple(format(x, ",") for x in counts)))
        if state == "different":
            return ("%s has data but the counts differ from the expected ones: "
                    "cup_matches=%s, played_in=%s, pele=%s"
                    % ((ds["title"],) + tuple(format(x, ",") for x in counts)))
        return "%s is not populated yet." % ds["title"]

    def on_populate(self, card):
        if self.busy or not self.driver_ok():
            return
        ds = card.ds
        p = self.params()
        self.set_busy("checking")
        card.set_state("checking")
        self.progress_text.set("Checking whether the %s is already populated..." % ds["title"].lower())

        def check():
            try:
                state, counts = check_status(p, ds)
            except Exception as e:  # noqa
                self.q.put(("state", ds["key"], "error", None))
                self.q.put(("log", "Error: " + self.friendly(e)))
                self.q.put(("popup", "error", "Connection problem", self.friendly(e)))
                self.q.put(("idle",))
                return
            self.q.put(("state", ds["key"], state, counts))
            self.q.put(("log", self.describe(ds, state, counts)))
            self.q.put(("decide", ds["key"], state, counts))
        self.run_in_thread(check)

    def ev_decide(self, key, state, counts):
        ds = DATASETS[key]
        if state == "populated":
            c = tuple(format(x, ",") for x in counts)
            if not messagebox.askyesno(
                    "Already populated",
                    "The %s is already populated:\n\n"
                    "    cup_matches:  %s\n    played_in:  %s\n    names with 'pele':  %s\n\n"
                    "Delete it and load it again?" % ((ds["title"].lower(),) + c),
                    default="no", icon="info"):
                return self.ev_idle()
        elif state == "different":
            c = tuple(format(x, ",") for x in counts)
            if not messagebox.askyesno(
                    "Existing data differs",
                    "Database %s already has tables with different counts "
                    "(%s / %s / %s).\n\nDelete them and load the %s again?"
                    % ((ds["db"],) + c + (ds["title"].lower(),)), default="no"):
                return self.ev_idle()
        if key == "large" and not messagebox.askyesno(
                "Large dataset",
                "This creates 15,000,000 matches and 150,000,000 players.\n\n"
                "  - It needs roughly 15-20 GB of free disk space.\n"
                "  - It can take from tens of minutes to a few hours.\n"
                "  - Your small dataset is NOT touched (different database).\n\n"
                "Start?", default="no", icon="warning"):
            return self.ev_idle()
        self.start_populate(ds)

    def start_populate(self, ds):
        p = self.params()
        self.cancel.clear()
        self.set_busy("loading")
        self.ev_state(ds["key"], "loading", None)
        self.progress["value"] = 0
        self.write("Populating %s (database %s)..." % (ds["title"].lower(), ds["db"]))
        t0 = time.time()

        def prog(frac, text):
            el = time.time() - t0
            self.q.put(("progress", frac, "%s   (elapsed %d:%02d)" % (text, el // 60, el % 60)))

        def work():
            try:
                counts = populate(p, ds, prog, self.cancel)
                expected = (ds["matches"], ds["players"], ds["pele"])
                state = "populated" if counts == expected else "different"
                self.q.put(("state", ds["key"], state, counts))
                self.q.put(("log", self.describe(ds, state, counts)))
                self.q.put(("log", "Finished in %.0f seconds." % (time.time() - t0)))
                c = tuple(format(x, ",") for x in counts)
                self.q.put(("popup", "info", "Done",
                            "%s loaded in %.0f s.\n\n    cup_matches:  %s\n    played_in:  %s\n"
                            "    names with 'pele':  %s" % ((ds["title"], time.time() - t0) + c)))
            except Cancelled:
                self.q.put(("state", ds["key"], "different", None))
                self.q.put(("log", "Cancelled. The tables are incomplete; populate again to rebuild them."))
            except Exception as e:  # noqa
                self.q.put(("state", ds["key"], "error", None))
                self.q.put(("log", "Error: " + self.friendly(e)))
                self.q.put(("popup", "error", "Error", self.friendly(e)))
            self.q.put(("idle",))
        self.run_in_thread(work)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
