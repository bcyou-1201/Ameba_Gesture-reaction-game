import re
import tkinter as tk
from collections import deque
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

try:
    import serial
    from serial.tools import list_ports
except ImportError:
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror("缺少 pyserial", "請在 PowerShell 執行 python -m pip install pyserial。")
    root.destroy()
    raise SystemExit(1)


ROUND_LINE = re.compile(r"Round (\d+)/(\d+) \| Target: (NEAR|MID|FAR) \[(\d+), (\d+)\) cm \| (\d+) s")
TARGET_STYLES = {
    "NEAR": ("近距離", "#84f4d0"),
    "MID": ("中距離", "#ffd98a"),
    "FAR": ("遠距離", "#b9d2ff"),
}
RESULT_STYLES = {
    "HIT": ("答對了", "#84f4d0"),
    "WRONG": ("答錯了", "#ffbdb2"),
    "TIMEOUT": ("時間到", "#ffd98a"),
}
CARD_BG = "#142839"
IDLE_PROMPT = ("遊戲題目", "等待出題", "按「開始遊戲」，移開手，等候第一題。", "#ffffff")


class GameMonitor:
    def __init__(self, root):
        self.root = root
        self.connection = None
        self.partial_line = b""
        self.latest_distance = ""
        self.pending_events = deque(maxlen=300)
        self.paused = False
        self.round_caption = "遊戲題目"
        self.prompt = IDLE_PROMPT
        self.displayed_prompt = None

        root.title("手勢反應遊戲｜題目與序列監控")
        root.geometry("820x650")
        root.minsize(670, 510)
        root.protocol("WM_DELETE_WINDOW", self.close)
        root.option_add("*Font", ("Microsoft JhengHei UI", 11))

        frame = ttk.Frame(root, padding=16)
        frame.pack(fill="both", expand=True)
        connection_bar = ttk.Frame(frame)
        connection_bar.pack(fill="x")
        ttk.Label(connection_bar, text="連接埠").pack(side="left", padx=(0, 8))
        self.port = ttk.Combobox(connection_bar, width=12, state="readonly")
        self.port.pack(side="left")
        ttk.Button(connection_bar, text="重新掃描", command=self.refresh_ports).pack(side="left", padx=8)
        self.connect_button = ttk.Button(connection_bar, text="連線", command=self.toggle_connection)
        self.connect_button.pack(side="left")
        self.pause_button = ttk.Button(connection_bar, text="暫停畫面", command=self.toggle_pause)
        self.pause_button.pack(side="right")

        self.status = tk.StringVar(value="請先關閉 Arduino IDE 的序列監控視窗，再按連線。")
        ttk.Label(frame, textvariable=self.status, wraplength=620).pack(anchor="w", pady=(9, 12))

        question_card = tk.Frame(frame, bg=CARD_BG, padx=24, pady=15)
        question_card.pack(fill="x", pady=(0, 12))
        self.question_caption = tk.Label(
            question_card, bg=CARD_BG, fg="#b6c9d6", font=("Microsoft JhengHei UI", 12, "bold"),
        )
        self.question_caption.pack()
        self.question_title = tk.Label(question_card, bg=CARD_BG, font=("Microsoft JhengHei UI", 38, "bold"))
        self.question_title.pack(pady=2)
        self.question_details = tk.Label(
            question_card, bg=CARD_BG, fg="#eef5fa", font=("Microsoft JhengHei UI", 14),
        )
        self.question_details.pack()

        ttk.Label(frame, text="最新距離", font=("Microsoft JhengHei UI", 12, "bold")).pack(anchor="w")
        self.distance = tk.StringVar(value="等待讀值")
        ttk.Label(frame, textvariable=self.distance, font=("Consolas", 14)).pack(anchor="w", pady=(4, 12))

        command_bar = ttk.Frame(frame)
        command_bar.pack(fill="x", pady=(0, 12))
        self.command_buttons = []
        for label, command in (("測距", "m"), ("開始遊戲", "s"), ("停止", "q"), ("切換停留模式", "t")):
            button = ttk.Button(command_bar, text=label, command=lambda key=command: self.send(key))
            button.pack(side="left", padx=(0, 8))
            button.state(["disabled"])
            self.command_buttons.append(button)

        ttk.Label(frame, text="遊戲事件", font=("Microsoft JhengHei UI", 12, "bold")).pack(anchor="w")
        self.events = ScrolledText(frame, state="disabled", wrap="word", font=("Consolas", 11), padx=10, pady=8)
        self.events.pack(fill="both", expand=True, pady=(4, 0))
        self.refresh_ports()
        self.refresh_display()
        root.after(60, self.poll)

    def refresh_ports(self):
        if self.connection is not None:
            return
        choices = [port.device for port in sorted(list_ports.comports())]
        selected = self.port.get()
        self.port.configure(values=choices)
        self.port.set(selected if selected in choices else (choices[0] if choices else ""))

    def toggle_connection(self):
        if self.connection is not None:
            self.disconnect("已中斷連線。")
            return
        port = self.port.get()
        if not port:
            self.status.set("沒有可用的 COM 埠。請接好 USB 並重新掃描。")
            return

        connection = serial.Serial(baudrate=115200, timeout=0, write_timeout=0.2)
        connection.port = port
        connection.dtr = False
        connection.rts = False
        try:
            connection.open()
        except (serial.SerialException, OSError) as error:
            connection.close()
            self.status.set(f"{port} 連線失敗。請關閉其他序列監控後再試。\n{error}")
            return
        self.connection = connection
        self.partial_line = b""
        self.latest_distance = ""
        self.round_caption = "遊戲題目"
        self.prompt = IDLE_PROMPT
        self.refresh_display()
        self.connect_button.configure(text="中斷")
        self.port.state(["disabled"])
        for button in self.command_buttons:
            button.state(["!disabled"])
        self.status.set(f"已連線至 {port}（115200）。按「測距」或「開始遊戲」。")

    def disconnect(self, message):
        if self.connection is not None:
            self.connection.close()
            self.connection = None
        self.connect_button.configure(text="連線")
        self.port.state(["!disabled"])
        for button in self.command_buttons:
            button.state(["disabled"])
        self.status.set(message)

    def send(self, command):
        if self.connection is not None:
            try:
                self.connection.write((command + "\n").encode("ascii"))
            except (serial.SerialException, OSError) as error:
                self.disconnect(f"傳送失敗，請重新連線。{error}")

    def poll(self):
        if self.connection is not None:
            try:
                data = self.connection.read(4096)
                if data:
                    *lines, self.partial_line = (self.partial_line + data).split(b"\n")
                    self.partial_line = self.partial_line[-4096:]
                    for raw in lines:
                        line = raw.decode("utf-8", errors="replace").strip()
                        if line.startswith("raw_cm="):
                            self.latest_distance = line
                        elif line:
                            self.update_prompt(line)
                            self.pending_events.append(line)
                    self.refresh_display()
            except (serial.SerialException, OSError) as error:
                self.disconnect(f"讀取失敗，請重新連線。{error}")
        self.root.after(60, self.poll)

    def update_prompt(self, line):
        round_match = ROUND_LINE.fullmatch(line)
        if round_match:
            number, total, zone, lower, upper, seconds = round_match.groups()
            name, color = TARGET_STYLES[zone]
            self.round_caption = f"第 {number} / {total} 題"
            self.prompt = (self.round_caption, f"{name} {zone}",
                           f"{lower} cm ≤ 距離 < {upper} cm　·　作答時間 {seconds} 秒", color)
            return

        result = line.partition(" | ")[0]
        if result in RESULT_STYLES:
            title, color = RESULT_STYLES[result]
            self.prompt = (self.round_caption, title, "移開手，等待下一題。", color)
        elif line.startswith("Final score: "):
            score = result.removeprefix("Final score: ")
            self.prompt = ("本局結束", f"總分 {score}", "按「開始遊戲」再玩一局。", "#ffffff")
        elif line.startswith("Clear the sensing area") and (
            self.prompt == IDLE_PROMPT or self.prompt[0] == "本局結束"
        ):
            self.round_caption = IDLE_PROMPT[0]
            self.prompt = (self.round_caption, "請移開手", "感測區清空後就會出題。", "#ffffff")
        elif line.startswith(("Distance monitor |", "Stopped.")):
            self.round_caption = IDLE_PROMPT[0]
            self.prompt = IDLE_PROMPT

    def refresh_display(self):
        if self.paused:
            return
        if self.prompt != self.displayed_prompt:
            caption, title, details, color = self.prompt
            self.question_caption.configure(text=caption)
            self.question_title.configure(text=title, fg=color)
            self.question_details.configure(text=details)
            self.displayed_prompt = self.prompt
        self.distance.set(self.latest_distance or "等待讀值")
        if not self.pending_events:
            return
        at_bottom = self.events.yview()[1] >= 0.999
        self.events.configure(state="normal")
        self.events.insert("end", "\n".join(self.pending_events) + "\n")
        self.pending_events.clear()
        line_count = int(self.events.index("end-1c").split(".")[0]) - 1
        if line_count > 1000:
            self.events.delete("1.0", f"{line_count - 999}.0")
        if at_bottom:
            self.events.see("end")
        self.events.configure(state="disabled")

    def toggle_pause(self):
        self.paused = not self.paused
        self.pause_button.configure(text="繼續更新" if self.paused else "暫停畫面")
        self.refresh_display()

    def close(self):
        if self.connection is not None:
            self.connection.close()
        self.root.destroy()


if __name__ == "__main__":
    window = tk.Tk()
    GameMonitor(window)
    window.mainloop()
