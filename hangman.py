"""Hangman GUI - windowed version using tkinter (ships with Python).

Run in VS Code: open this file and press the Run button, or use
    python hangman_gui.py
Click the letter buttons or just type on your keyboard.
Optional: put 'words.txt' (google-10000-english list) in the same folder.
"""

import os
import random
import string
import tkinter as tk
from tkinter import messagebox

MAX_MISTAKES = 6
MIN_WORD_LENGTH = 4
WORDS_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "words.txt")
FALLBACK_WORDS = [
    "python", "keyboard", "function", "variable", "algorithm", "compiler",
    "terminal", "database", "network", "program", "developer", "software",
    "interface", "exception", "iterator", "library", "package", "runtime",
    "debugger", "syntax", "integer", "boolean", "string", "module",
]

BG = "#1e1e2e"
FG = "#cdd6f4"
ACCENT = "#89b4fa"
GOOD = "#a6e3a1"
BAD = "#f38ba8"


def load_words(path=WORDS_FILE):
    try:
        with open(path, encoding="utf-8") as f:
            words = [w.strip().lower() for w in f]
        words = [w for w in words if w.isalpha() and len(w) >= MIN_WORD_LENGTH]
        if words:
            return words
    except OSError:
        pass
    return FALLBACK_WORDS


class HangmanApp:
    def __init__(self, root):
        self.root = root
        self.words = load_words()
        root.title("Hangman")
        root.configure(bg=BG)
        root.resizable(False, False)

        self.canvas = tk.Canvas(root, width=260, height=280, bg=BG, highlightthickness=0)
        self.canvas.pack(pady=(15, 5))

        self.word_var = tk.StringVar()
        tk.Label(root, textvariable=self.word_var, font=("Consolas", 28, "bold"),
                 bg=BG, fg=FG).pack(pady=5)

        self.info_var = tk.StringVar()
        tk.Label(root, textvariable=self.info_var, font=("Consolas", 12),
                 bg=BG, fg=FG).pack()

        self.status_var = tk.StringVar()
        self.status_label = tk.Label(root, textvariable=self.status_var,
                                     font=("Consolas", 12, "bold"), bg=BG, fg=ACCENT)
        self.status_label.pack(pady=5)

        keys = tk.Frame(root, bg=BG)
        keys.pack(padx=15, pady=5)
        self.buttons = {}
        for i, letter in enumerate(string.ascii_lowercase):
            btn = tk.Button(keys, text=letter.upper(), width=3, font=("Consolas", 11, "bold"),
                            bg="#313244", fg=FG, activebackground=ACCENT,
                            command=lambda l=letter: self.guess(l))
            btn.grid(row=i // 9, column=i % 9, padx=2, pady=2)
            self.buttons[letter] = btn

        tk.Button(root, text="New Game", font=("Consolas", 11, "bold"), bg=ACCENT, fg=BG,
                  command=self.new_game).pack(pady=(8, 15))

        root.bind("<Key>", self.on_key)
        self.wins = self.losses = 0
        self.new_game()

    # ---------- game logic ----------
    def new_game(self):
        self.secret = random.choice(self.words)
        self.correct, self.wrong = set(), set()
        self.over = False
        for b in self.buttons.values():
            b.config(state="normal", bg="#313244")
        self.status_var.set("Guess a letter!")
        self.status_label.config(fg=ACCENT)
        self.refresh()

    def on_key(self, event):
        if event.char and event.char.lower() in string.ascii_lowercase:
            self.guess(event.char.lower())

    def guess(self, letter):
        # Already-guessed letters are ignored, so no duplicate penalty.
        if self.over or letter in self.correct or letter in self.wrong:
            return
        btn = self.buttons[letter]
        if letter in self.secret:
            self.correct.add(letter)
            btn.config(state="disabled", bg=GOOD)
        else:
            self.wrong.add(letter)
            btn.config(state="disabled", bg=BAD)
        self.refresh()
        self.check_end()

    def check_end(self):
        if set(self.secret) <= self.correct:
            self.over = True
            self.wins += 1
            self.status_var.set("You won!")
            self.status_label.config(fg=GOOD)
            self.refresh()
            messagebox.showinfo("Hangman", f"You won! The word was '{self.secret.upper()}'.")
        elif len(self.wrong) >= MAX_MISTAKES:
            self.over = True
            self.losses += 1
            self.status_var.set(f"You lost! Word: {self.secret.upper()}")
            self.status_label.config(fg=BAD)
            self.refresh()
            messagebox.showinfo("Hangman", f"You lost. The word was '{self.secret.upper()}'.")

    # ---------- display ----------
    def refresh(self):
        shown = self.secret if self.over else None
        self.word_var.set(" ".join(
            ch.upper() if ch in self.correct or shown else "_" for ch in self.secret))
        self.info_var.set(
            f"Wrong: {' '.join(sorted(l.upper() for l in self.wrong)) or '-'}   "
            f"Left: {MAX_MISTAKES - len(self.wrong)}   "
            f"W:{self.wins} L:{self.losses}")
        self.draw_figure(len(self.wrong))

    def draw_figure(self, mistakes):
        c = self.canvas
        c.delete("all")
        kw = dict(fill=FG, width=4, capstyle="round")
        # gallows
        c.create_line(30, 260, 200, 260, **kw)
        c.create_line(70, 260, 70, 30, **kw)
        c.create_line(70, 30, 160, 30, **kw)
        c.create_line(160, 30, 160, 60, **kw)
        # body parts appear one per mistake
        if mistakes >= 1:
            c.create_oval(140, 60, 180, 100, outline=BAD, width=4)
        if mistakes >= 2:
            c.create_line(160, 100, 160, 170, fill=BAD, width=4, capstyle="round")
        if mistakes >= 3:
            c.create_line(160, 115, 130, 150, fill=BAD, width=4, capstyle="round")
        if mistakes >= 4:
            c.create_line(160, 115, 190, 150, fill=BAD, width=4, capstyle="round")
        if mistakes >= 5:
            c.create_line(160, 170, 135, 215, fill=BAD, width=4, capstyle="round")
        if mistakes >= 6:
            c.create_line(160, 170, 185, 215, fill=BAD, width=4, capstyle="round")


def main():
    root = tk.Tk()
    HangmanApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()