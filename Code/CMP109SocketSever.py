#!/usr/bin/env python3
"""
CMP109 Coursework – Cross-platform Socket Server (Python edition)

Based on Ethan Blane's original C# version. Converted to Python by
Adam Greatrix.

It exposes two services:

• **UDP quick-maths** on UDP_PORT - clients send an arithmetic expression
  (ASCII) and receive the evaluated result.

• **TCP word-count** on TCP_PORT - clients send up to BUFFER bytes of text
  (ASCII) and receive the number of whitespace-delimited words.

A lightweight Tkinter GUI keeps the user informed and allows the services
to be started, stopped, or restarted at will. All network I/O runs on
background threads so the interface never blocks.
"""

# ──────────────────────────────────────────────────────────────────────────────
# Imports
# ──────────────────────────────────────────────────────────────────────────────
import socket                # low-level networking
import threading             # background workers for each service
import queue                 # thread-safe message passing to the GUI
import ast, operator         # safe arithmetic evaluator
import tkinter as tk         # GUI toolkit
from tkinter import ttk, messagebox

# ──────────────────────────────────────────────────────────────────────────────
# Global configuration – adjust here, nowhere else
# ──────────────────────────────────────────────────────────────────────────────
TCP_PORT = 11000             # word-count service
UDP_PORT = 11001             # maths service
BUFFER   = 512               # max payload expected from a client
HOST     = "127.0.0.1"       # loopback; change to "" to listen on all IFs

# ──────────────────────────────────────────────────────────────────────────────
# Safe arithmetic evaluator
#   • Builds an AST from the incoming expression
#   • Walks the tree and executes only whitelisted operations
#   • Rejects anything that is not a plain int/float expression
# ──────────────────────────────────────────────────────────────────────────────
_ALLOWED_NODES = {
    ast.Expression, ast.BinOp, ast.UnaryOp, ast.Constant,
    ast.Add, ast.Sub, ast.Mult, ast.Div, ast.Mod, ast.Pow,
    ast.FloorDiv, ast.USub, ast.UAdd
}

_OPERATORS = {
    ast.Add:       operator.add,
    ast.Sub:       operator.sub,
    ast.Mult:      operator.mul,
    ast.Div:       operator.truediv,
    ast.Mod:       operator.mod,
    ast.Pow:       operator.pow,
    ast.FloorDiv:  operator.floordiv
}

def _eval_node(node):
    """Recursively evaluate an AST node that is known to be safe."""
    if type(node) not in _ALLOWED_NODES:
        raise ValueError("Unsupported expression")

    if isinstance(node, ast.Constant):
        if not isinstance(node.value, (int, float)):
            raise ValueError("Only numeric literals are permitted")
        return node.value

    if isinstance(node, ast.UnaryOp):
        operand = _eval_node(node.operand)
        return -operand if isinstance(node.op, ast.USub) else +operand

    if isinstance(node, ast.BinOp):
        left  = _eval_node(node.left)
        right = _eval_node(node.right)
        return _OPERATORS[type(node.op)](left, right)

    raise ValueError("Invalid syntax")

def safe_eval(expr: str):
    """Public wrapper – parse text then hand the root of the AST to _eval_node."""
    tree = ast.parse(expr, mode="eval")
    return _eval_node(tree.body)

# ──────────────────────────────────────────────────────────────────────────────
# UDP quick-maths server
# ──────────────────────────────────────────────────────────────────────────────
class UDPServer(threading.Thread):
    """Background thread that handles one UDP socket for the maths service."""

    def __init__(self, log_cb, stop_evt):
        super().__init__(daemon=True)
        self.log      = log_cb
        self.stop_evt = stop_evt
        self.sock     = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((HOST, UDP_PORT))

    def run(self):
        self.log(f"[UDP] Server online at {HOST}:{UDP_PORT}")
        while not self.stop_evt.is_set():
            try:
                self.sock.settimeout(0.5)
                data, addr = self.sock.recvfrom(BUFFER)
            except socket.timeout:
                continue      # check stop_evt regularly
            except OSError:
                break         # socket was closed during shutdown

            msg = data.decode("ascii", errors="ignore").strip()
            self.log(f"[UDP] Datagram received from {addr}: {msg}")

            try:
                result = safe_eval(msg)
                reply  = f"{msg} = {result}"
                self.log(f"[UDP] Quick-maths: {reply}")
            except Exception:
                reply = "Invalid input - try again."
                self.log(f"[UDP] Invalid input: {msg}")

            self.sock.sendto(reply.encode("ascii"), addr)
            self.log(f"[UDP] Datagram sent to {addr}: {reply}")

        self.sock.close()
        self.log("[UDP] Server offline.")

# ──────────────────────────────────────────────────────────────────────────────
# TCP word-count server
# ──────────────────────────────────────────────────────────────────────────────
class TCPServer(threading.Thread):
    """Background thread that listens for TCP connections and spawns
    a tiny worker thread per client to count words in the received text.
    """

    def __init__(self, log_cb, stop_evt):
        super().__init__(daemon=True)
        self.log      = log_cb
        self.stop_evt = stop_evt
        self.sock     = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((HOST, TCP_PORT))
        self.sock.listen()

    def run(self):
        self.log(f"[TCP] Server online at {HOST}:{TCP_PORT}")
        self.sock.settimeout(0.5)
        while not self.stop_evt.is_set():
            try:
                client, addr = self.sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break

            threading.Thread(target=self.handle_client,
                             args=(client, addr),
                             daemon=True).start()

        self.sock.close()
        self.log("[TCP] Server offline.")

    # -----------------------------------------------------------------
    # Per-connection handler
    # -----------------------------------------------------------------
    def handle_client(self, client, addr):
        self.log(f"[TCP] Connected to {addr}")
        with client:
            while True:
                try:
                    data = client.recv(BUFFER)
                    if not data:
                        break    # orderly close from client
                except ConnectionResetError:
                    break        # abrupt close

                text  = data.decode("ascii", errors="ignore")
                count = len(text.split())
                self.log(f"[TCP] Packet from {addr!s}: '{text}'")
                self.log(f"[TCP] Word count: {count}")
                client.sendall(str(count).encode("ascii"))
                self.log(f"[TCP] Reply sent to {addr}: {count}")

        self.log(f"[TCP] Connection closed with {addr}")

# ──────────────────────────────────────────────────────────────────────────────
# Tkinter GUI
# ──────────────────────────────────────────────────────────────────────────────
class App(tk.Tk):
    """Main window – manages log display, buttons, and server threads."""

    def __init__(self):
        super().__init__()
        self.title("CMP109 Socket Server")
        self.minsize(700, 400)

        # Layout: left-hand pane grows, right-hand button column stays fixed
        self.grid_columnconfigure(0, weight=1)
        self.grid_columnconfigure(1, weight=0)
        self.grid_rowconfigure(0,  weight=1)

        # ── Log panel (Listbox + Scrollbar)
        log_frame = ttk.Frame(self)
        log_frame.grid(row=0, column=0, sticky="nsew", padx=(5, 0), pady=5)
        log_frame.grid_rowconfigure(0, weight=1)
        log_frame.grid_columnconfigure(0, weight=1)

        self.log_list = tk.Listbox(log_frame, font=("Consolas", 10))
        self.log_scroll = ttk.Scrollbar(log_frame, orient="vertical",
                                        command=self.log_list.yview)
        self.log_list.configure(yscrollcommand=self.log_scroll.set)
        self.log_list.grid(row=0, column=0, sticky="nsew")
        self.log_scroll.grid(row=0, column=1, sticky="ns")

        # ── Button column
        btn_frame = ttk.Frame(self)
        btn_frame.grid(row=0, column=1, sticky="ns", padx=5, pady=5)

        self.btn_tcp     = ttk.Button(btn_frame, text="Stop TCP Server",
                                      command=self.toggle_tcp)
        self.btn_udp     = ttk.Button(btn_frame, text="Stop UDP Server",
                                      command=self.toggle_udp)
        self.btn_restart = ttk.Button(btn_frame, text="Restart Both",
                                      command=self.restart_servers)
        self.btn_quit    = ttk.Button(btn_frame, text="Quit",
                                      command=self.on_quit)

        for b in (self.btn_tcp, self.btn_udp, self.btn_restart, self.btn_quit):
            b.pack(fill="x", pady=4)

        # Thread-safe log queue – producers are network threads, consumer is GUI
        self.q = queue.Queue()
        self.after(100, self.process_queue)

        # Create and start server threads
        self.tcp_stop = threading.Event()
        self.udp_stop = threading.Event()
        self.tcp_thread = TCPServer(self.thread_log, self.tcp_stop)
        self.udp_thread = UDPServer(self.thread_log, self.udp_stop)
        self.tcp_running = self.udp_running = False
        self.start_servers()

    # ──────────────────────────────
    # Thread-safe logging utilities
    # ──────────────────────────────
    def thread_log(self, msg: str):
        """Called from background threads – place message in queue."""
        self.q.put(msg)

    def process_queue(self):
        """Periodic callback (100 ms) – drain queue into the Listbox."""
        try:
            while True:
                self.log_list.insert(tk.END, self.q.get_nowait())
                self.log_list.yview_moveto(1.0)
        except queue.Empty:
            pass
        self.after(100, self.process_queue)

    # ──────────────────────────────
    # Server-lifecycle helpers
    # ──────────────────────────────
    def start_servers(self):
        """Launch both services if they are not already running."""
        if not self.tcp_running:
            self.tcp_stop.clear()
            self.tcp_thread = TCPServer(self.thread_log, self.tcp_stop)
            self.tcp_thread.start()
            self.tcp_running = True
            self.btn_tcp.config(text="Stop TCP Server")

        if not self.udp_running:
            self.udp_stop.clear()
            self.udp_thread = UDPServer(self.thread_log, self.udp_stop)
            self.udp_thread.start()
            self.udp_running = True
            self.btn_udp.config(text="Stop UDP Server")

    def stop_servers(self):
        """Signal both threads to exit and update button labels."""
        if self.tcp_running:
            self.tcp_stop.set()
            self.tcp_running = False
            self.btn_tcp.config(text="Start TCP Server")

        if self.udp_running:
            self.udp_stop.set()
            self.udp_running = False
            self.btn_udp.config(text="Start UDP Server")

    def toggle_tcp(self):
        """Start or stop the TCP service according to current state."""
        if self.tcp_running:
            self.tcp_stop.set()
            self.tcp_running = False
            self.btn_tcp.config(text="Start TCP Server")
        else:
            self.tcp_stop.clear()
            self.tcp_thread = TCPServer(self.thread_log, self.tcp_stop)
            self.tcp_thread.start()
            self.tcp_running = True
            self.btn_tcp.config(text="Stop TCP Server")

    def toggle_udp(self):
        """Start or stop the UDP service according to current state."""
        if self.udp_running:
            self.udp_stop.set()
            self.udp_running = False
            self.btn_udp.config(text="Start UDP Server")
        else:
            self.udp_stop.clear()
            self.udp_thread = UDPServer(self.thread_log, self.udp_stop)
            self.udp_thread.start()
            self.udp_running = True
            self.btn_udp.config(text="Stop UDP Server")

    def restart_servers(self):
        """Graceful one-click restart of both services."""
        self.thread_log("[!] Restarting TCP and UDP servers")
        self.stop_servers()
        self.after(200, self.start_servers)   # small delay lets sockets close

    # ──────────────────────────────
    # Application shutdown
    # ──────────────────────────────
    def on_quit(self):
        """Ask for confirmation, then close down servers and exit GUI."""
        if messagebox.askokcancel("Quit", "Really quit the server?"):
            self.stop_servers()
            self.after(300, self.destroy)

# ──────────────────────────────────────────────────────────────────────────────
# Main entry-point
# ──────────────────────────────────────────────────────────────────────────────
if __name__ == "__main__":
    App().mainloop()
