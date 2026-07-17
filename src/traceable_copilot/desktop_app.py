"""CodeTrace AI — desktop GUI (tabbed, multimodal).

A self-contained Tkinter application (no third-party UI dependency, so it
packages into one executable). Workflow:

  1. Pick a project (or use the default).
  2. Upload a shop drawing / plan view (CAD, vector PDF, BIM/IFC, image, JSON).
  3. Run the traceable review.
  4. Inspect findings, see them overlaid on the plan, export a PDF, and watch
     project- and portfolio-level risk accumulate across drawings.

All analysis runs in ``engine_service.review_drawing`` on a worker thread; this
module only renders. The multimodal (vision) and LLM-explanation backends turn
on when an Anthropic API key is provided in Settings; otherwise the app stays
fully functional on the deterministic path.
"""

from __future__ import annotations

import os
import queue
import threading
import webbrowser
from pathlib import Path
from typing import Any

import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

from .engine_service import format_supported_filetypes, review_drawing
from .project_store import ProjectStore
from .review_diff import diff_latest_reviews

INK = "#1f2933"
ACCENT = "#2563a8"
ACCENT_DK = "#1b4a82"
BG = "#f4f6f9"
PANEL = "#ffffff"
MUTED = "#5a6b7b"
SEV_COLORS = {"fail": "#c0392b", "warning": "#c98a00", "info": "#2d7d46", "pass": "#2d7d46"}

APP_DIR = Path.home() / "CodeTraceAI"
REPORTS_DIR = APP_DIR / "reports"
DB_PATH = APP_DIR / "codetrace.db"


class CodeTraceApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("CodeTrace AI — Traceable Compliance Copilot")
        self.root.geometry("1180x780")
        self.root.minsize(1000, 660)
        self.root.configure(bg=BG)

        APP_DIR.mkdir(parents=True, exist_ok=True)
        REPORTS_DIR.mkdir(parents=True, exist_ok=True)
        self.store = ProjectStore(DB_PATH)
        self.project_id = self.store.get_or_create_project("Default project")
        self.project_name = "Default project"

        self.selected_path: str | None = None
        self.result: dict[str, Any] | None = None
        self._findings: list[dict[str, Any]] = []
        self._plan_imgtk = None  # keep a ref so Tk doesn't garbage-collect it
        self._queue: "queue.Queue[tuple[str, Any]]" = queue.Queue()

        self._build_styles()
        self._build_header()
        self._build_controls()
        self._build_tabs()
        self._build_statusbar()
        self._refresh_project_tab()
        self.root.after(120, self._poll_queue)

    # ---- styling -----------------------------------------------------------
    def _build_styles(self) -> None:
        style = ttk.Style()
        try:
            style.theme_use("clam")
        except tk.TclError:
            pass
        style.configure("TFrame", background=BG)
        style.configure("Panel.TFrame", background=PANEL)
        style.configure("TLabel", background=BG, foreground=INK, font=("Segoe UI", 10))
        style.configure("Muted.TLabel", background=BG, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("PanelMuted.TLabel", background=PANEL, foreground=MUTED, font=("Segoe UI", 9))
        style.configure("Heading.TLabel", background=PANEL, foreground=INK, font=("Segoe UI", 11, "bold"))
        style.configure("Accent.TButton", font=("Segoe UI", 10, "bold"), padding=8)
        style.map("Accent.TButton",
                  background=[("!disabled", ACCENT), ("active", ACCENT_DK)],
                  foreground=[("!disabled", "white")])
        style.configure("TButton", font=("Segoe UI", 10), padding=6)
        style.configure("Treeview", rowheight=24, font=("Segoe UI", 9))
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("TNotebook", background=BG)
        style.configure("TNotebook.Tab", font=("Segoe UI", 10), padding=(14, 6))

    # ---- header ------------------------------------------------------------
    def _build_header(self) -> None:
        head = tk.Frame(self.root, bg=ACCENT, height=62)
        head.pack(fill="x")
        head.pack_propagate(False)
        tk.Label(head, text="CodeTrace AI", bg=ACCENT, fg="white",
                 font=("Segoe UI", 18, "bold")).pack(side="left", padx=18)
        tk.Label(head, text="Multimodal, traceable code-compliance & design-risk review",
                 bg=ACCENT, fg="#dfeaf5", font=("Segoe UI", 10)).pack(side="left", pady=4)
        tk.Button(head, text="Settings", command=self._settings, bg=ACCENT, fg="white", relief="flat",
                  font=("Segoe UI", 9), activebackground=ACCENT_DK, activeforeground="white",
                  bd=0, cursor="hand2").pack(side="right", padx=(4, 16))
        tk.Button(head, text="About", command=self._about, bg=ACCENT, fg="white", relief="flat",
                  font=("Segoe UI", 9), activebackground=ACCENT_DK, activeforeground="white",
                  bd=0, cursor="hand2").pack(side="right", padx=4)

        tk.Label(self.root,
                 text="Demonstration profile — thresholds are illustrative, not legal code. "
                      "A deterministic engine decides; AI narrates cited evidence and (for images) "
                      "proposes structure for the engine to check.",
                 bg="#fff8e6", fg="#7a5c00", font=("Segoe UI", 9), anchor="w",
                 padx=14, pady=5).pack(fill="x")

    # ---- controls ----------------------------------------------------------
    def _build_controls(self) -> None:
        bar = ttk.Frame(self.root, padding=(14, 10))
        bar.pack(fill="x")

        ttk.Label(bar, text="Project:").grid(row=0, column=0, sticky="e", padx=(0, 6))
        self.project_var = tk.StringVar(value=self.project_name)
        self.project_combo = ttk.Combobox(bar, textvariable=self.project_var, width=24, state="readonly")
        self.project_combo.grid(row=0, column=1, sticky="w")
        self.project_combo.bind("<<ComboboxSelected>>", self._on_project_change)
        ttk.Button(bar, text="New project…", command=self._new_project).grid(row=0, column=2, padx=8, sticky="w")

        ttk.Button(bar, text="Upload drawing…", style="Accent.TButton",
                   command=self._choose_file).grid(row=0, column=3, padx=(18, 10), sticky="w")
        self.file_label = ttk.Label(bar, text="No file selected", style="Muted.TLabel")
        self.file_label.grid(row=0, column=4, columnspan=4, sticky="w")

        ttk.Label(bar, text=f"Supported: {format_supported_filetypes()}",
                  style="Muted.TLabel").grid(row=1, column=0, columnspan=8, sticky="w", pady=(4, 8))

        ttk.Label(bar, text="Scale (m/unit):").grid(row=2, column=0, sticky="e", padx=(0, 6))
        self.scale_var = tk.StringVar(value="")
        ttk.Entry(bar, textvariable=self.scale_var, width=9).grid(row=2, column=1, sticky="w")
        ttk.Label(bar, text="PDF page:").grid(row=2, column=2, sticky="e")
        self.page_var = tk.StringVar(value="1")
        ttk.Entry(bar, textvariable=self.page_var, width=4).grid(row=2, column=3, sticky="w")

        ttk.Label(bar, text="Explanations:").grid(row=2, column=4, sticky="e", padx=(12, 6))
        self.backend_var = tk.StringVar(value="deterministic")
        ttk.Combobox(bar, textvariable=self.backend_var, width=13, state="readonly",
                     values=["deterministic", "auto", "llm"]).grid(row=2, column=5, sticky="w")

        self.vision_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Multimodal (vision)",
                        variable=self.vision_var).grid(row=2, column=6, sticky="w", padx=(12, 0))

        self.run_btn = ttk.Button(bar, text="Run compliance review", style="Accent.TButton",
                                   command=self._run_review, state="disabled")
        self.run_btn.grid(row=3, column=0, columnspan=4, sticky="w", pady=(10, 0))

    # ---- tabs --------------------------------------------------------------
    def _build_tabs(self) -> None:
        body = ttk.Frame(self.root, padding=(14, 2, 14, 6))
        body.pack(fill="both", expand=True)

        # summary strip
        self.summary_frame = tk.Frame(body, bg=BG)
        self.summary_frame.pack(fill="x", pady=(0, 6))
        self.summary_labels: dict[str, tk.Label] = {}
        for key, text in [("fail", "Failures"), ("warning", "Warnings"),
                          ("info", "Info"), ("max_risk_score", "Max risk"),
                          ("finding_count", "Findings")]:
            card = tk.Frame(self.summary_frame, bg=PANEL, highlightthickness=1, highlightbackground="#d7dee6")
            card.pack(side="left", padx=(0, 10), ipadx=14, ipady=5)
            val = tk.Label(card, text="–", bg=PANEL, fg=INK, font=("Segoe UI", 16, "bold"))
            val.pack()
            tk.Label(card, text=text, bg=PANEL, fg=MUTED, font=("Segoe UI", 8)).pack()
            self.summary_labels[key] = val

        self.nb = ttk.Notebook(body)
        self.nb.pack(fill="both", expand=True)
        self._build_findings_tab()
        self._build_plan_tab()
        self._build_project_tab()
        self._build_revisions_tab()

    def _build_findings_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Findings")
        paned = ttk.PanedWindow(tab, orient="horizontal")
        paned.pack(fill="both", expand=True)

        left = ttk.Frame(paned, style="Panel.TFrame", padding=6)
        paned.add(left, weight=3)
        cols = ("severity", "discipline", "rule", "element", "basis")
        self.tree = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse")
        for c, w in [("severity", 72), ("discipline", 105), ("rule", 220), ("element", 95), ("basis", 95)]:
            self.tree.heading(c, text=c.title())
            self.tree.column(c, width=w, anchor="w")
        for sev, color in SEV_COLORS.items():
            self.tree.tag_configure(sev, foreground=color)
        vsb = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vsb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vsb.pack(side="right", fill="y")
        self.tree.bind("<<TreeviewSelect>>", self._on_select)

        right = ttk.Frame(paned, style="Panel.TFrame", padding=8)
        paned.add(right, weight=4)
        ttk.Label(right, text="Finding detail", style="Heading.TLabel").pack(anchor="w")
        self.detail = tk.Text(right, wrap="word", font=("Segoe UI", 10), bg=PANEL, relief="flat", padx=4, pady=4)
        self.detail.pack(fill="both", expand=True, pady=(4, 6))
        self.detail.configure(state="disabled")
        self._configure_detail_tags()
        exp = ttk.Frame(right, style="Panel.TFrame")
        exp.pack(fill="x")
        self.open_html_btn = ttk.Button(exp, text="Open HTML report", command=self._open_html, state="disabled")
        self.open_html_btn.pack(side="left", padx=(0, 8))
        self.open_pdf_btn = ttk.Button(exp, text="Open PDF report", command=self._open_pdf, state="disabled")
        self.open_pdf_btn.pack(side="left", padx=(0, 8))
        self.open_folder_btn = ttk.Button(exp, text="Open folder", command=self._open_folder, state="disabled")
        self.open_folder_btn.pack(side="left")

    def _build_plan_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Plan view")
        self.plan_canvas = tk.Canvas(tab, bg=PANEL, highlightthickness=1, highlightbackground="#d7dee6")
        self.plan_canvas.pack(fill="both", expand=True)
        self.plan_canvas.create_text(
            20, 20, anchor="nw", fill=MUTED, font=("Segoe UI", 11),
            text="The annotated plan view appears here after a review.")
        self.plan_canvas.bind("<Configure>", lambda e: self._redraw_plan())
        self._plan_png_path: str | None = None

    def _build_project_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Project & portfolio")
        top = ttk.Frame(tab, style="Panel.TFrame", padding=8)
        top.pack(fill="x")
        self.portfolio_label = ttk.Label(top, text="", style="Heading.TLabel")
        self.portfolio_label.pack(anchor="w")

        body = ttk.Frame(tab, style="Panel.TFrame", padding=8)
        body.pack(fill="both", expand=True, pady=(6, 0))
        ttk.Label(body, text="Reviews in this project", style="Heading.TLabel").pack(anchor="w")
        cols = ("drawing", "format", "fail", "warning", "max_risk")
        self.proj_tree = ttk.Treeview(body, columns=cols, show="headings", selectmode="browse")
        for c, w in [("drawing", 280), ("format", 120), ("fail", 70), ("warning", 80), ("max_risk", 90)]:
            self.proj_tree.heading(c, text=c.replace("_", " ").title())
            self.proj_tree.column(c, width=w, anchor="w")
        self.proj_tree.pack(fill="both", expand=True, pady=(4, 0))

    def _build_revisions_tab(self) -> None:
        tab = ttk.Frame(self.nb, padding=6)
        self.nb.add(tab, text="Revisions")
        top = ttk.Frame(tab, style="Panel.TFrame", padding=8)
        top.pack(fill="x")
        ttk.Label(top, text="Revision comparison", style="Heading.TLabel").pack(anchor="w")
        ttk.Label(top, style="PanelMuted.TLabel",
                  text="Compares the two most recent reviews in this project: which code risks "
                       "the latest revision introduced, resolved, or left open.").pack(anchor="w")
        self.rev_verdict = tk.Label(top, text="Run two reviews in a project to enable comparison.",
                                    bg=PANEL, fg=MUTED, font=("Segoe UI", 11, "bold"))
        self.rev_verdict.pack(anchor="w", pady=(6, 0))

        body = ttk.Frame(tab, style="Panel.TFrame", padding=8)
        body.pack(fill="both", expand=True, pady=(6, 0))
        cols = ("change", "rule", "element", "detail", "risk")
        self.rev_tree = ttk.Treeview(body, columns=cols, show="headings", selectmode="browse")
        for c, w in [("change", 110), ("rule", 220), ("element", 110), ("detail", 260), ("risk", 70)]:
            self.rev_tree.heading(c, text=c.title())
            self.rev_tree.column(c, width=w, anchor="w")
        self.rev_tree.tag_configure("introduced", foreground=SEV_COLORS["fail"])
        self.rev_tree.tag_configure("resolved", foreground=SEV_COLORS["info"])
        self.rev_tree.tag_configure("changed", foreground=SEV_COLORS["warning"])
        self.rev_tree.pack(fill="both", expand=True, pady=(4, 0))

    def _refresh_revisions(self) -> None:
        if not hasattr(self, "rev_tree"):
            return
        self.rev_tree.delete(*self.rev_tree.get_children())
        diff = None
        try:
            diff = diff_latest_reviews(self.store, self.project_id)
        except Exception:
            diff = None
        if diff is None:
            self.rev_verdict.configure(text="Run at least two reviews in this project to compare revisions.",
                                       fg=MUTED)
            return
        s = diff["summary"]
        verdict_color = {"improvement": SEV_COLORS["info"], "net_improvement": SEV_COLORS["info"],
                         "regression": SEV_COLORS["fail"], "net_regression": SEV_COLORS["fail"]}.get(
            s["verdict"], INK)
        self.rev_verdict.configure(
            text=f"Verdict: {s['verdict'].replace('_',' ')}  ·  "
                 f"introduced {s['introduced']} · resolved {s['resolved']} · "
                 f"persisting {s['persisting']} · changed {s['changed']}  ·  "
                 f"net risk {s['net_risk_delta']:+.1f}", fg=verdict_color)
        rows = ([("INTRODUCED", "introduced", x) for x in diff["introduced"]]
                + [("CHANGED", "changed", x) for x in diff["changed"]]
                + [("RESOLVED", "resolved", x) for x in diff["resolved"]])
        for label, tag, x in rows:
            el = x.get("element", {}) or {}
            unit = x.get("unit") or ""
            if tag == "changed" and x.get("from"):
                detail = (f"{x['from'].get('measured_value')}→{x.get('measured_value')} {unit} "
                          f"({x.get('direction','')})")
            else:
                detail = f"measured {x.get('measured_value')} {unit} / req {x.get('required_value')} {unit}"
            self.rev_tree.insert("", "end", tags=(tag,), values=(
                label, x.get("rule_name", ""), f"{el.get('type','')} {el.get('id','')}".strip(),
                detail, round(x.get("risk_score") or 0, 1)))

    def _configure_detail_tags(self) -> None:
        self.detail.tag_configure("h", font=("Segoe UI", 12, "bold"), foreground=INK, spacing3=4)
        self.detail.tag_configure("label", font=("Segoe UI", 9, "bold"), foreground=ACCENT, spacing1=6)
        self.detail.tag_configure("body", font=("Segoe UI", 10), foreground=INK)
        self.detail.tag_configure("mono", font=("Consolas", 9), foreground="#444")
        for sev, color in SEV_COLORS.items():
            self.detail.tag_configure(sev, foreground=color, font=("Segoe UI", 10, "bold"))

    # ---- status ------------------------------------------------------------
    def _build_statusbar(self) -> None:
        self.status_var = tk.StringVar(value="Ready. Pick a project and upload a drawing.")
        bar = tk.Frame(self.root, bg="#e8edf2")
        bar.pack(fill="x", side="bottom")
        tk.Label(bar, textvariable=self.status_var, bg="#e8edf2", fg=MUTED, anchor="w",
                 font=("Segoe UI", 9), padx=12, pady=4).pack(side="left")
        self.key_status = tk.Label(bar, text="", bg="#e8edf2", fg=MUTED, font=("Segoe UI", 9), padx=12)
        self.key_status.pack(side="right")
        self.progress = ttk.Progressbar(bar, mode="indeterminate", length=150)
        self._update_key_status()

    def _update_key_status(self) -> None:
        on = bool(os.environ.get("ANTHROPIC_API_KEY"))
        self.key_status.configure(text=("AI backends: ON" if on else "AI backends: off (deterministic)"))

    # ---- project handling --------------------------------------------------
    def _refresh_project_tab(self) -> None:
        projects = self.store.list_projects()
        names = [p["name"] for p in projects]
        self.project_combo.configure(values=names)
        if self.project_name in names:
            self.project_var.set(self.project_name)
        port = self.store.portfolio()
        self.portfolio_label.configure(
            text=f"Portfolio: {port['project_count']} project(s) · {port['total_reviews']} reviews · "
                 f"{port['total_open_failures']} open failures · portfolio risk {port['portfolio_risk']}")
        self.proj_tree.delete(*self.proj_tree.get_children())
        for r in self.store.list_reviews(self.project_id):
            self.proj_tree.insert("", "end", values=(
                r["drawing_name"], r["ingestion_format"], r["fail"], r["warning"], round(r["max_risk"], 1)))

    def _on_project_change(self, _e: Any) -> None:
        self.project_name = self.project_var.get()
        self.project_id = self.store.get_or_create_project(self.project_name)
        self._refresh_project_tab()
        self._refresh_revisions()

    def _new_project(self) -> None:
        name = simpledialog.askstring("New project", "Project name:", parent=self.root)
        if name:
            self.project_name = name.strip()
            self.project_id = self.store.get_or_create_project(self.project_name)
            self._refresh_project_tab()

    # ---- review ------------------------------------------------------------
    def _choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Select a drawing or design file",
            filetypes=[
                ("All supported", "*.dxf *.pdf *.ifc *.json *.png *.jpg *.jpeg *.bmp *.tif *.tiff"),
                ("CAD drawing", "*.dxf"), ("PDF plan", "*.pdf"), ("BIM / IFC", "*.ifc"),
                ("Design / floor plan", "*.json"),
                ("Image", "*.png *.jpg *.jpeg *.bmp *.tif *.tiff"), ("All files", "*.*")],
        )
        if not path:
            return
        self.selected_path = path
        self.file_label.configure(text=os.path.basename(path), style="TLabel")
        self.run_btn.configure(state="normal")
        self.status_var.set(f"Selected {os.path.basename(path)}.")

    def _run_review(self) -> None:
        if not self.selected_path:
            return
        scale = None
        if self.scale_var.get().strip():
            try:
                scale = float(self.scale_var.get().strip())
            except ValueError:
                messagebox.showerror("Invalid scale", "Scale must be a number (metres per unit).")
                return
        try:
            page = int(self.page_var.get().strip() or "1")
        except ValueError:
            page = 1
        self.run_btn.configure(state="disabled")
        self.progress.pack(side="right", padx=12, pady=3)
        self.progress.start(12)
        self.status_var.set("Reviewing… ingesting geometry, running checks, retrieving clauses.")
        threading.Thread(target=self._worker, daemon=True, kwargs=dict(
            drawing_path=self.selected_path, scale_m_per_unit=scale, page_number=page,
            explainer_backend=self.backend_var.get(), use_vision=self.vision_var.get(),
            out_dir=str(REPORTS_DIR))).start()

    def _worker(self, **kwargs: Any) -> None:
        try:
            self._queue.put(("done", review_drawing(**kwargs)))
        except Exception as exc:
            self._queue.put(("error", exc))

    def _poll_queue(self) -> None:
        try:
            kind, payload = self._queue.get_nowait()
        except queue.Empty:
            self.root.after(120, self._poll_queue)
            return
        self.progress.stop()
        self.progress.pack_forget()
        if kind == "error":
            self.run_btn.configure(state="normal")
            self.status_var.set("Review failed.")
            messagebox.showerror("Review error", f"{type(payload).__name__}: {payload}")
        else:
            self.result = payload
            try:
                self.store.add_review(self.project_id, payload)
            except Exception:
                pass
            self._render_result(payload)
            self._refresh_project_tab()
            self._refresh_revisions()
            self.run_btn.configure(state="normal")
        self.root.after(120, self._poll_queue)

    # ---- rendering ---------------------------------------------------------
    def _render_result(self, result: dict[str, Any]) -> None:
        summary = result.get("summary", {})
        for key, label in self.summary_labels.items():
            label.configure(text=str(summary.get(key, 0)))
        self.summary_labels["fail"].configure(fg=SEV_COLORS["fail"] if summary.get("fail") else INK)

        self.tree.delete(*self.tree.get_children())
        self._findings = result.get("findings", [])
        for idx, f in enumerate(self._findings):
            sev = f.get("status", "info")
            el = f.get("element", {})
            disc = f.get("discipline", "architectural").replace("_", "-")
            basis = {"code": "code", "good_practice": "practice"}.get(f.get("basis", ""), "")
            self.tree.insert("", "end", iid=str(idx),
                             values=(sev.upper(), disc, f.get("rule_name", ""),
                                     f"{el.get('type','')} {el.get('id','')}".strip(),
                                     basis), tags=(sev,))

        ing = result.get("ingestion", {})
        self.status_var.set(
            f"Done — {ing.get('format','?')} ingestion (confidence {ing.get('confidence','?')}); "
            f"{summary.get('finding_count',0)} findings, {summary.get('fail',0)} failures. "
            f"Saved to {REPORTS_DIR}.")
        reports = result.get("reports", {})
        self.open_html_btn.configure(state="normal" if reports.get("html") else "disabled")
        self.open_pdf_btn.configure(state="normal" if reports.get("pdf") else "disabled")
        self.open_folder_btn.configure(state="normal")
        self._plan_png_path = reports.get("plan_png")
        self._redraw_plan()
        if self._findings:
            self.tree.selection_set("0")
            self._show_detail(self._findings[0])
        else:
            self._show_ingestion_only(result)

    def _redraw_plan(self) -> None:
        if not getattr(self, "_plan_png_path", None) or not os.path.exists(self._plan_png_path):
            return
        try:
            from PIL import Image, ImageTk
        except Exception:
            return
        cw = max(self.plan_canvas.winfo_width(), 100)
        ch = max(self.plan_canvas.winfo_height(), 100)
        img = Image.open(self._plan_png_path)
        scale = min(cw / img.width, ch / img.height)
        new = img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))))
        self._plan_imgtk = ImageTk.PhotoImage(new)
        self.plan_canvas.delete("all")
        self.plan_canvas.create_image(cw // 2, ch // 2, image=self._plan_imgtk)

    def _on_select(self, _e: Any) -> None:
        sel = self.tree.selection()
        if sel and 0 <= int(sel[0]) < len(self._findings):
            self._show_detail(self._findings[int(sel[0])])

    def _set_detail(self, segs: list[tuple[str, str]]) -> None:
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        for text, tag in segs:
            self.detail.insert("end", text, tag)
        self.detail.configure(state="disabled")

    def _show_detail(self, f: dict[str, Any]) -> None:
        sev = f.get("status", "info")
        unit = f.get("unit") or ""
        clause = f.get("clause", {})
        expl = f.get("explanation", {})
        disc = f.get("discipline", "architectural").replace("_", "-")
        basis = f.get("basis")
        basis_txt = {"code": "code-based", "good_practice": "engineering good practice"}.get(basis, "—")
        segs: list[tuple[str, str]] = [
            (f"{f.get('rule_name','Finding')}\n", "h"),
            (f"{sev.upper()}", sev if sev in SEV_COLORS else "body"),
            (f"   priority {f.get('priority','–')}   risk {f.get('risk_score','–')}   "
             f"confidence {f.get('confidence','–')}\n", "mono"),
            (f"discipline: {disc}   ·   basis: {basis_txt}\n", "mono"),
            ("\nWhat was checked\n", "label"), (f"{f.get('message','')}\n", "body"),
            ("\nMeasured vs required\n", "label"),
            (f"measured: {f.get('measured_value','–')} {unit}    "
             f"required: {f.get('required_value','–')} {unit}\n", "mono"),
            ("\nCited clause\n", "label"),
            (f"{clause.get('reference', f.get('clause_reference','–'))} — {clause.get('title','')}\n", "body"),
            (f"{clause.get('text','')}\n", "body"),
            (f"[source: {clause.get('source_type','demo')} · code family: {clause.get('code_family','–')}]\n", "mono"),
            ("\nReasoning (grounded explanation)\n", "label"),
            (f"{expl.get('answer', f.get('rationale',''))}\n", "body"),
        ]
        if expl:
            segs.append((f"[groundedness {expl.get('groundedness_score','–')} · "
                         f"backend {expl.get('generation_backend','–')}]\n", "mono"))
        for a in (f.get("suggested_actions") or []):
            if a == (f.get("suggested_actions") or [None])[0]:
                segs.append(("\nSuggested corrective actions\n", "label"))
            segs.append((f"  • {a}\n", "body"))
        self._set_detail(segs)

    def _show_ingestion_only(self, result: dict[str, Any]) -> None:
        ing = result.get("ingestion", {})
        segs = [("No findings produced\n", "h"),
                (f"Ingestion: {ing.get('format','–')} (confidence {ing.get('confidence','–')})\n", "body"),
                ("\nNotes\n", "label")]
        for w in ing.get("warnings", []):
            segs.append((f"  • {w}\n", "body"))
        self._set_detail(segs)

    # ---- exports / settings ------------------------------------------------
    def _open_report(self, key: str) -> None:
        path = (self.result or {}).get("reports", {}).get(key)
        if path and os.path.exists(path):
            webbrowser.open(Path(path).as_uri())

    def _open_html(self) -> None:
        self._open_report("html")

    def _open_pdf(self) -> None:
        self._open_report("pdf")

    def _open_folder(self) -> None:
        try:
            if os.name == "nt":
                os.startfile(str(REPORTS_DIR))  # type: ignore[attr-defined]
            elif sys_platform() == "darwin":
                os.system(f'open "{REPORTS_DIR}"')
            else:
                os.system(f'xdg-open "{REPORTS_DIR}"')
        except Exception:
            messagebox.showinfo("Reports", f"Reports are in:\n{REPORTS_DIR}")

    def _settings(self) -> None:
        current = os.environ.get("ANTHROPIC_API_KEY", "")
        masked = (current[:6] + "…") if current else ""
        key = simpledialog.askstring(
            "Settings", "Anthropic API key (enables multimodal vision + LLM explanations).\n"
            "Leave blank to stay on the deterministic path.",
            parent=self.root, initialvalue=masked, show="*")
        if key is not None:
            key = key.strip()
            if key and not key.endswith("…"):
                os.environ["ANTHROPIC_API_KEY"] = key
            elif key == "":
                os.environ.pop("ANTHROPIC_API_KEY", None)
            self._update_key_status()

    def _about(self) -> None:
        messagebox.showinfo(
            "About CodeTrace AI",
            "CodeTrace AI — Traceable AI Copilot for Early-Stage Building-Code Compliance and "
            "Design-Risk Review.\n\n"
            "Hybrid pipeline: a deterministic rule engine decides; retrieval-augmented generation "
            "narrates cited evidence; a vision model can read plan images into a structured schedule "
            "for the engine to check. Upload CAD (DXF), vector PDF, BIM/IFC, plan images, or "
            "structured cases.\n\n"
            "Thresholds here are a demonstration profile, not legal code.")


def sys_platform() -> str:
    import sys
    return sys.platform


def main() -> None:
    root = tk.Tk()
    CodeTraceApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
