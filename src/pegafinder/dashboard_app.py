from __future__ import annotations

import json
import queue
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

import tkinter as tk
from tkinter import ttk

from pegafinder.config_loader import load_yaml


class DashboardApp:
    def __init__(self, project_root: Path) -> None:
        self.project_root = project_root
        self.root = tk.Tk()
        self.root.title("PegaFinder Dashboard")
        self.root.geometry("1200x760")

        self.log_queue: queue.Queue[str] = queue.Queue()
        self.command_lock = threading.Lock()
        self.listener_stop_event = threading.Event()
        self.listener_thread: threading.Thread | None = None
        self.listener_process: subprocess.Popen[str] | None = None

        self._build_layout()
        self._render_module_buttons()
        self._refresh_status()
        self._pump_logs()

    def _build_layout(self) -> None:
        self.root.columnconfigure(0, weight=2)
        self.root.columnconfigure(1, weight=3)
        self.root.rowconfigure(0, weight=1)

        left_frame = ttk.Frame(self.root, padding=10)
        left_frame.grid(row=0, column=0, sticky="nsew")
        left_frame.columnconfigure(0, weight=1)

        right_frame = ttk.Frame(self.root, padding=10)
        right_frame.grid(row=0, column=1, sticky="nsew")
        right_frame.columnconfigure(0, weight=1)
        right_frame.rowconfigure(1, weight=1)

        status_box = ttk.LabelFrame(left_frame, text="Estado", padding=10)
        status_box.grid(row=0, column=0, sticky="ew", pady=(0, 8))
        status_box.columnconfigure(0, weight=1)

        self.status_label = ttk.Label(status_box, text="Cargando estado...")
        self.status_label.grid(row=0, column=0, sticky="w")

        ttk.Button(status_box, text="Actualizar estado", command=self._refresh_status).grid(
            row=1,
            column=0,
            sticky="w",
            pady=(8, 0),
        )

        listener_box = ttk.LabelFrame(left_frame, text="Escucha de botones", padding=10)
        listener_box.grid(row=1, column=0, sticky="ew", pady=(0, 8))
        listener_box.columnconfigure(1, weight=1)

        ttk.Label(listener_box, text="Duracion por ciclo (seg):").grid(row=0, column=0, sticky="w")
        self.listener_duration = tk.StringVar(value="120")
        ttk.Entry(listener_box, textvariable=self.listener_duration, width=12).grid(
            row=0,
            column=1,
            sticky="w",
        )

        self.listener_continuous = tk.BooleanVar(value=False)
        ttk.Checkbutton(
            listener_box,
            text="Modo continuo seguro (ciclos)",
            variable=self.listener_continuous,
        ).grid(row=1, column=0, columnspan=2, sticky="w", pady=(8, 0))

        self.listener_status_label = ttk.Label(listener_box, text="Estado listener: detenido")
        self.listener_status_label.grid(row=2, column=0, columnspan=2, sticky="w", pady=(8, 0))

        ttk.Button(listener_box, text="Iniciar escucha", command=self._start_listener).grid(
            row=3,
            column=0,
            sticky="w",
            pady=(8, 0),
        )
        ttk.Button(listener_box, text="Detener escucha", command=self._stop_listener).grid(
            row=3,
            column=1,
            sticky="w",
            pady=(8, 0),
        )

        modules_box = ttk.LabelFrame(left_frame, text="Pruebas y modulos", padding=10)
        modules_box.grid(row=2, column=0, sticky="nsew")
        modules_box.columnconfigure(0, weight=1)
        left_frame.rowconfigure(2, weight=1)

        self.modules_container = ttk.Frame(modules_box)
        self.modules_container.grid(row=0, column=0, sticky="nsew")
        self.modules_container.columnconfigure(0, weight=1)
        modules_box.rowconfigure(0, weight=1)

        manual_box = ttk.LabelFrame(right_frame, text="Comando manual", padding=10)
        manual_box.grid(row=0, column=0, sticky="ew")
        manual_box.columnconfigure(0, weight=1)

        self.manual_command = tk.StringVar(value="pegafinder test-scoring --project-root .")
        ttk.Entry(manual_box, textvariable=self.manual_command).grid(row=0, column=0, sticky="ew")
        ttk.Button(manual_box, text="Ejecutar", command=self._run_manual_command).grid(
            row=0,
            column=1,
            padx=(8, 0),
        )

        log_box = ttk.LabelFrame(right_frame, text="Consola", padding=10)
        log_box.grid(row=1, column=0, sticky="nsew", pady=(8, 0))
        log_box.columnconfigure(0, weight=1)
        log_box.rowconfigure(0, weight=1)

        self.log_text = tk.Text(log_box, height=20, wrap="word")
        self.log_text.grid(row=0, column=0, sticky="nsew")
        scroll = ttk.Scrollbar(log_box, command=self.log_text.yview)
        scroll.grid(row=0, column=1, sticky="ns")
        self.log_text.configure(yscrollcommand=scroll.set)

    def _render_module_buttons(self) -> None:
        for child in self.modules_container.winfo_children():
            child.destroy()

        config_file = self.project_root / "config" / "dashboard_modules.yaml"
        modules = []
        if config_file.exists():
            parsed = load_yaml(config_file)
            raw_modules = parsed.get("modules", [])
            if isinstance(raw_modules, list):
                modules = [item for item in raw_modules if isinstance(item, dict)]

        if not modules:
            ttk.Label(self.modules_container, text="No hay modulos en config/dashboard_modules.yaml").grid(
                row=0,
                column=0,
                sticky="w",
            )
            return

        for idx, module in enumerate(modules):
            name = str(module.get("name", f"mod-{idx + 1}"))
            command = str(module.get("command", "")).strip()

            row = ttk.Frame(self.modules_container)
            row.grid(row=idx, column=0, sticky="ew", pady=4)
            row.columnconfigure(0, weight=1)

            ttk.Label(row, text=name).grid(row=0, column=0, sticky="w")
            ttk.Button(
                row,
                text="Ejecutar",
                command=lambda c=command, n=name: self._run_config_command(c, n),
            ).grid(row=0, column=1, padx=(8, 0))

    def _refresh_status(self) -> None:
        data_dir = self.project_root / "data"
        last_digest = data_dir / "last_digest.json"
        decisions = data_dir / "telegram_decisions.jsonl"
        drafts = data_dir / "email_drafts"

        digest_text = "Sin digest"
        if last_digest.exists():
            try:
                parsed = json.loads(last_digest.read_text(encoding="utf-8"))
                offers = parsed.get("offers", [])
                digest_text = f"Digest listo: {len(offers) if isinstance(offers, list) else 0} ofertas"
            except json.JSONDecodeError:
                digest_text = "Digest con formato invalido"

        decision_count = 0
        if decisions.exists():
            decision_count = len([line for line in decisions.read_text(encoding="utf-8").splitlines() if line.strip()])

        draft_count = 0
        if drafts.exists():
            draft_count = len(list(drafts.glob("*.txt")))

        listener_state = "activo" if self.listener_thread and self.listener_thread.is_alive() else "detenido"
        lines = [
            f"- {digest_text}",
            f"- Decisiones guardadas: {decision_count}",
            f"- Borradores de correo: {draft_count}",
            f"- Listener: {listener_state}",
        ]
        self.status_label.configure(text="\n".join(lines))

    def _enqueue_log(self, text: str) -> None:
        self.log_queue.put(text)

    def _pump_logs(self) -> None:
        while not self.log_queue.empty():
            chunk = self.log_queue.get_nowait()
            self.log_text.insert(tk.END, chunk)
            self.log_text.see(tk.END)
        self.root.after(200, self._pump_logs)

    def _run_process_stream(self, args: list[str], tag: str) -> int:
        self._enqueue_log(f"\n[{tag}] Ejecutando: {' '.join(args)}\n")
        process = subprocess.Popen(
            args,
            cwd=self.project_root,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
        )

        for line in iter(process.stdout.readline, ""):
            self._enqueue_log(line)

        process.wait()
        self._enqueue_log(f"[{tag}] Finalizo con codigo {process.returncode}\n")
        self.root.after(0, self._refresh_status)
        return process.returncode

    def _run_in_thread(self, args: list[str], tag: str) -> None:
        def worker() -> None:
            if not self.command_lock.acquire(blocking=False):
                self._enqueue_log(f"[{tag}] Ya hay una tarea en ejecucion.\n")
                return
            try:
                self._run_process_stream(args=args, tag=tag)
            finally:
                self.command_lock.release()

        threading.Thread(target=worker, daemon=True).start()

    def _run_config_command(self, command: str, name: str) -> None:
        if not command:
            self._enqueue_log(f"[{name}] Comando vacio.\n")
            return
        args = [sys.executable, "-m", "pegafinder.cli", *command.split()]
        self._run_in_thread(args=args, tag=name)

    def _run_manual_command(self) -> None:
        raw = self.manual_command.get().strip()
        if not raw:
            return

        if raw.startswith("pegafinder "):
            raw = raw[len("pegafinder ") :]

        args = [sys.executable, "-m", "pegafinder.cli", *raw.split()]
        self._run_in_thread(args=args, tag="manual")

    def _start_listener(self) -> None:
        if self.listener_thread and self.listener_thread.is_alive():
            self._enqueue_log("[listener] Ya esta activo.\n")
            return

        try:
            duration = int(self.listener_duration.get().strip())
        except ValueError:
            self._enqueue_log("[listener] Duracion invalida. Usa numero entero de segundos.\n")
            return

        if duration < 10:
            self._enqueue_log("[listener] Duracion minima recomendada: 10 segundos.\n")
            return

        self.listener_stop_event.clear()
        continuous = self.listener_continuous.get()

        def run_listener_loop() -> None:
            self.root.after(0, lambda: self.listener_status_label.configure(text="Estado listener: activo"))
            cycle = 0
            while not self.listener_stop_event.is_set():
                cycle += 1
                args = [
                    sys.executable,
                    "-m",
                    "pegafinder.cli",
                    "listen-buttons",
                    "--project-root",
                    ".",
                    "--duration-seconds",
                    str(duration),
                ]
                self._enqueue_log(f"[listener] Iniciando ciclo {cycle} ({duration}s)\n")

                self.listener_process = subprocess.Popen(
                    args,
                    cwd=self.project_root,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )

                for line in iter(self.listener_process.stdout.readline, ""):
                    self._enqueue_log(line)

                self.listener_process.wait()
                self.listener_process = None
                self.root.after(0, self._refresh_status)

                if not continuous:
                    break

            self.root.after(0, lambda: self.listener_status_label.configure(text="Estado listener: detenido"))

        self.listener_thread = threading.Thread(target=run_listener_loop, daemon=True)
        self.listener_thread.start()

    def _stop_listener(self) -> None:
        self.listener_stop_event.set()
        if self.listener_process and self.listener_process.poll() is None:
            self.listener_process.terminate()
            self._enqueue_log("[listener] Solicitud de detencion enviada.\n")
        self.listener_status_label.configure(text="Estado listener: deteniendo...")

    def run(self) -> None:
        self.root.mainloop()


def launch_dashboard(project_root: Path) -> int:
    app = DashboardApp(project_root=project_root)
    app.run()
    return 0
