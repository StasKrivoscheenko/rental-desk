"""Панель керування сервером RentalDesk."""
import argparse
import os
import queue
import threading
import tkinter as tk
import webbrowser
from datetime import datetime
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from rentaldesk.i18n import LANGUAGES
from server_admin import PROGRAM_DIR, ServerAdmin, create_local_config, device_ip, read_version

BG, CARD, INK, MUTED, LINE = "#f3f7f6", "#ffffff", "#25393b", "#5a6e70", "#dfe9e6"
ACCENT, ACCENT_DARK, SOFT = "#33756c", "#2a635b", "#e4efec"
STATES = {"running": ("#dcf1ea", "#25614f", "#3fa98c"), "stopped": ("#fbe4e7", "#95394a", "#d9707f"),
          "foreign": ("#fdecd6", "#83540f", "#e0a04c"), "checking": ("#ebe7f7", "#574a86", "#a596d6")}
BUTTONS = {"primary": (ACCENT, "#ffffff", ACCENT_DARK), "light": (SOFT, INK, "#d3e6e1"), "danger": ("#fbe4e7", "#95394a", "#f5ced4")}
FONT = "Segoe UI"


class ServerManager:
    def __init__(self, config_path):
        self.admin = ServerAdmin(config_path)
        self.t = self.admin.t
        self.root = tk.Tk()
        self.root.configure(bg=BG)
        self.root.geometry("860x680")
        self.root.minsize(830, 640)
        self.results = queue.Queue()
        self.busy = False
        self.state = "checking"
        self.page = "control"
        self.style()
        self.build()
        self.poll_results()
        self.poll_status()

    def style(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("Treeview", background=CARD, fieldbackground=CARD, foreground=INK, rowheight=30, borderwidth=0, font=(FONT, 10))
        style.configure("Treeview.Heading", background=BG, foreground=MUTED, relief="flat", font=(FONT, 9, "bold"), padding=6)
        style.map("Treeview", background=[("selected", "#cfe8e1")], foreground=[("selected", INK)])
        style.configure("TCombobox", padding=6, fieldbackground=CARD, background=SOFT, foreground=INK, bordercolor=LINE, arrowcolor=INK)
        style.map("TCombobox", fieldbackground=[("readonly", CARD)], foreground=[("readonly", INK)])
        style.configure("Busy.Horizontal.TProgressbar", background="#8fcdbd", troughcolor=BG, borderwidth=0, thickness=4)

    # --- складники -------------------------------------------------------------------
    def button(self, parent, text, command, kind="light"):
        bg, fg, hover = BUTTONS[kind]
        widget = tk.Button(parent, text=text, command=command, bg=bg, fg=fg, activebackground=hover, activeforeground=fg, disabledforeground="#9fb0ad",
                           relief="flat", bd=0, padx=16, pady=9, cursor="hand2", font=(FONT, 10, "bold"))
        widget.bind("<Enter>", lambda _event: widget["state"] == "normal" and widget.configure(bg=hover))
        widget.bind("<Leave>", lambda _event: widget.configure(bg=bg))
        self.actions.append(widget)
        return widget

    def label(self, parent, text, size=10, color=INK, bold=False, **options):
        return tk.Label(parent, text=text, bg=parent["bg"], fg=color, font=(FONT, size, "bold" if bold else "normal"), justify="left", anchor="w", **options)

    def card(self, parent, title=None, **pack):
        frame = tk.Frame(parent, bg=CARD, highlightthickness=1, highlightbackground=LINE, padx=20, pady=16)
        frame.pack(**{"fill": "x", "pady": (0, 14), **pack})
        if title:
            self.label(frame, title, 12, bold=True).pack(anchor="w", pady=(0, 10))
        return frame

    def entry(self, parent, variable, width, **options):
        return tk.Entry(parent, textvariable=variable, width=width, font=(FONT, 11), relief="flat", bd=4, fg=INK, bg=CARD,
                        disabledbackground=BG, highlightthickness=1, highlightbackground="#c5d6d1", highlightcolor=ACCENT, **options)

    def check(self, parent, text, variable, command=None):
        return tk.Checkbutton(parent, text=text, variable=variable, command=command, bg=parent["bg"], fg=INK, activebackground=parent["bg"],
                              selectcolor=CARD, font=(FONT, 10), anchor="w", cursor="hand2")

    # --- вікно -----------------------------------------------------------------------
    def build(self):
        for child in self.root.winfo_children():
            child.destroy()
        self.actions = []
        self.root.title("RentalDesk · " + self.t("Панель сервера"))
        side = tk.Frame(self.root, bg=CARD, width=200, padx=12, pady=20)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        self.label(side, "RentalDesk", 16, bold=True).pack(anchor="w", padx=8)
        self.label(side, self.t("Версія {version}", version=read_version(PROGRAM_DIR)), 9, MUTED).pack(anchor="w", padx=8, pady=(0, 20))
        self.tabs = {}
        for key, title in (("control", self.t("Керування")), ("backups", self.t("Резервні копії")), ("settings", self.t("Налаштування")),
                           ("users", self.t("Паролі")), ("log", self.t("Журнал"))):
            tab = tk.Button(side, text=title, command=lambda k=key: self.show(k), relief="flat", bd=0, anchor="w", padx=12, pady=9,
                            cursor="hand2", font=(FONT, 10, "bold"))
            tab.pack(fill="x", pady=2)
            self.tabs[key] = tab
        language = ttk.Combobox(side, values=list(LANGUAGES.values()), state="readonly", font=(FONT, 10))
        language.set(LANGUAGES[self.admin.language])
        language.bind("<<ComboboxSelected>>", lambda _event: self.change_language(list(LANGUAGES)[language.current()]))
        language.pack(side="bottom", fill="x")
        self.label(side, self.t("Мова"), 9, MUTED).pack(side="bottom", anchor="w", pady=(0, 4))

        main = tk.Frame(self.root, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.progress = ttk.Progressbar(main, mode="indeterminate", style="Busy.Horizontal.TProgressbar")
        self.message = self.label(main, "", 9, MUTED)
        self.message.pack(side="bottom", fill="x", padx=24, pady=(0, 10))
        self.content = tk.Frame(main, bg=BG, padx=24, pady=20)
        self.content.pack(fill="both", expand=True)
        self.show(self.page)

    def show(self, page):
        self.page = page
        for key, tab in self.tabs.items():
            on = key == page
            tab.configure(bg="#dff0ec" if on else CARD, fg=ACCENT_DARK if on else MUTED, activebackground="#eaf3f0")
        for child in self.content.winfo_children():
            child.destroy()
        self.actions = []
        self.banner = None
        getattr(self, f"build_{page}")()
        self.refresh_buttons()

    def refresh_buttons(self):
        for widget in self.actions:
            if widget.winfo_exists():
                widget.configure(state="disabled" if self.busy else "normal")

    def build_control(self):
        self.banner = tk.Frame(self.content, padx=20, pady=18)
        self.banner.pack(fill="x", pady=(0, 14))
        self.dot = tk.Label(self.banner, text="●", font=(FONT, 20))
        self.dot.pack(side="left", padx=(0, 12))
        texts = tk.Frame(self.banner)
        texts.pack(side="left", fill="x", expand=True)
        self.banner_texts = texts
        self.state_title = tk.Label(texts, font=(FONT, 15, "bold"), anchor="w")
        self.state_title.pack(anchor="w")
        self.state_detail = tk.Label(texts, font=(FONT, 10), anchor="w", justify="left", wraplength=520)
        self.state_detail.pack(anchor="w")

        card = self.card(self.content, self.t("Сервер"))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.button(row, "▶  " + self.t("Запустити"), lambda: self.run(self.admin.start, self.t("Сервер запущено.")), "primary").pack(side="left", padx=(0, 8))
        self.button(row, self.t("Перезапустити"), lambda: self.run(self.admin.restart, self.t("Сервер перезапущено."))).pack(side="left", padx=(0, 8))
        self.button(row, self.t("Зупинити"), self.stop, "danger").pack(side="left", padx=(0, 8))
        self.button(row, self.t("Відкрити сайт"), lambda: webbrowser.open(self.admin.local_url)).pack(side="right")

        card = self.card(self.content, self.t("Адреса для працівників"))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.label(row, self.admin.url if self.admin.lan_access else self.t("Лише цей комп’ютер: {url}", url=self.admin.local_url), 12, ACCENT_DARK, True).pack(side="left")
        if self.admin.lan_access:
            self.button(row, self.t("Копіювати"), self.copy_url).pack(side="right")
        else:
            self.button(row, self.t("Відкрити доступ"), lambda: self.show("settings")).pack(side="right")

        card = self.card(self.content, self.t("Обслуговування"))
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x")
        self.button(row, self.t("Створити копію бази"), self.create_backup).pack(side="left", padx=(0, 12))
        copies = self.admin.backups()
        last = datetime.fromtimestamp(copies[0][1]).strftime("%d.%m.%Y %H:%M") if copies else self.t("ще немає")
        self.label(row, self.t("Остання копія: {date}", date=last), 9, MUTED).pack(side="left")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", pady=(8, 0))
        self.button(row, self.t("Перевірити оновлення"), self.check_update).pack(side="left", padx=(0, 8))
        self.button(row, self.t("Оновити з файлу…"), self.choose_update).pack(side="left")
        self.show_state()

    def show_state(self):
        if not self.banner or not self.banner.winfo_exists():
            return
        bg, fg, dot = STATES[self.state]
        title, detail = {
            "running": (self.t("Сервер працює"), self.t("Панель можна закрити: сервер працюватиме далі.")),
            "stopped": (self.t("Сервер зупинено"), self.t("Сайт недоступний, доки ви його не запустите.")),
            "foreign": (self.t("Порт {port} зайнятий", port=self.admin.port), self.t("Його використовує інша програма або старіша версія RentalDesk. Змініть порт у налаштуваннях.")),
            "checking": (self.t("Перевіряю стан…"), ""),
        }[self.state]
        for widget in (self.banner, self.banner_texts, self.dot, self.state_title, self.state_detail):
            widget.configure(bg=bg)
        self.dot.configure(fg=dot)
        self.state_title.configure(text=title, fg=fg)
        self.state_detail.configure(text=detail, fg=fg)

    def build_backups(self):
        self.label(self.content, self.t("Резервні копії"), 17, bold=True).pack(anchor="w", pady=(0, 12))
        row = tk.Frame(self.content, bg=BG)
        row.pack(side="bottom", fill="x", pady=(12, 0))
        self.button(row, self.t("Створити копію бази"), self.create_backup, "primary").pack(side="left", padx=(0, 8))
        self.button(row, self.t("Відновити вибрану…"), self.restore, "danger").pack(side="left", padx=(0, 8))
        self.button(row, self.t("Відкрити папку"), lambda: self.open_folder(self.admin.backup_dir)).pack(side="right")
        columns = {"date": (self.t("Дата"), 150), "kind": (self.t("Причина"), 170), "size": (self.t("Розмір"), 90)}
        self.copies = ttk.Treeview(self.content, columns=list(columns), show="headings", selectmode="browse")
        for key, (title, width) in columns.items():
            self.copies.heading(key, text=title, anchor="w")
            self.copies.column(key, width=width, anchor="w")
        self.copies.pack(fill="both", expand=True)
        kinds = {"manual": self.t("вручну"), "before_restore": self.t("перед відновленням"), "before_update": self.t("перед оновленням"), "before_demo": self.t("перед демо-даними")}
        for path, modified, size in self.admin.backups():
            kind = next((text for label, text in kinds.items() if path.stem.endswith(label)), self.t("за розкладом"))
            self.copies.insert("", "end", iid=str(path), values=(datetime.fromtimestamp(modified).strftime("%d.%m.%Y %H:%M"), kind, f"{size / 1024:.0f} KB"))

    def build_settings(self):
        config = self.admin.config
        self.label(self.content, self.t("Налаштування"), 17, bold=True).pack(anchor="w", pady=(0, 12))
        self.host = tk.StringVar(value=config.get("advertised_host") if self.admin.lan_access else device_ip())
        self.port = tk.StringVar(value=str(self.admin.port))
        self.lan = tk.BooleanVar(value=self.admin.lan_access)
        self.auto = tk.BooleanVar(value=bool(config.get("auto_start")))
        self.daily = tk.BooleanVar(value=bool(config.get("backup_enabled")))
        self.time = tk.StringVar(value=config.get("backup_time", "06:00"))

        card = self.card(self.content, self.t("Доступ"))
        self.check(card, self.t("Дозволити вхід з інших комп’ютерів мережі"), self.lan, self.toggle_fields).pack(anchor="w")
        row = tk.Frame(card, bg=CARD)
        row.pack(fill="x", pady=(10, 0))
        for column, text in enumerate((self.t("Адреса сервера"), self.t("Порт"))):
            self.label(row, text, 9, MUTED).grid(row=0, column=column, sticky="w", padx=(0, 10))
        self.host_entry = self.entry(row, self.host, 24)
        self.host_entry.grid(row=1, column=0, padx=(0, 10), ipady=6)
        self.entry(row, self.port, 8).grid(row=1, column=1, padx=(0, 10), ipady=6)
        self.button(row, self.t("IP цього комп’ютера"), lambda: self.host.set(device_ip())).grid(row=1, column=2)
        self.label(card, self.t("Програма розрахована на локальну мережу. Не відкривайте її порт в інтернет."), 9, MUTED, wraplength=540).pack(anchor="w", pady=(10, 0))

        card = self.card(self.content, self.t("Автоматизація"))
        if self.admin.local:
            self.label(card, self.t("Автозапуск разом із Windows і щоденні копії доступні після встановлення: запустіть install_server.ps1 від імені адміністратора."), 10, MUTED, wraplength=540).pack(anchor="w")
        else:
            self.check(card, self.t("Запускати сервер разом із Windows"), self.auto).pack(anchor="w")
            row = tk.Frame(card, bg=CARD)
            row.pack(anchor="w", pady=(4, 0))
            self.check(row, self.t("Щоденна копія бази о"), self.daily, self.toggle_fields).pack(side="left")
        self.time_entry = self.entry(row if not self.admin.local else card, self.time, 7)
        if not self.admin.local:
            self.time_entry.pack(side="left", padx=8, ipady=4)
        self.button(self.content, self.t("Зберегти"), self.save_settings, "primary").pack(anchor="w")
        self.toggle_fields()

    def toggle_fields(self):
        self.host_entry.configure(state="normal" if self.lan.get() else "disabled")
        self.time_entry.configure(state="normal" if self.daily.get() else "disabled")

    def build_users(self):
        self.label(self.content, self.t("Паролі"), 17, bold=True).pack(anchor="w", pady=(0, 12))
        card = self.card(self.content, self.t("Задати новий пароль"))
        try:
            users = self.admin.users()
        except (RuntimeError, OSError, ValueError) as exc:
            self.label(card, str(exc), 10, MUTED, wraplength=540).pack(anchor="w")
            return
        except Exception:  # база є, але таблиць ще немає
            users = []
        if not users:
            self.label(card, self.t("Бази ще немає. Запустіть сервер і створіть адміністратора."), 10, MUTED, wraplength=540).pack(anchor="w")
            return
        self.label(card, self.t("Допоможе, якщо адміністратор забув пароль. Користувача буде виведено з програми на всіх пристроях."), 10, MUTED, wraplength=540).pack(anchor="w", pady=(0, 10))
        self.label(card, self.t("Користувач"), 9, MUTED).pack(anchor="w")
        names = [name for name, _role, _active in users]
        user = ttk.Combobox(card, values=names, state="readonly", width=30, font=(FONT, 10))
        user.current(0)
        user.pack(anchor="w", pady=(2, 10))
        password, repeat = tk.StringVar(), tk.StringVar()
        for text, variable in ((self.t("Новий пароль, щонайменше 10 символів"), password), (self.t("Повторіть новий пароль"), repeat)):
            self.label(card, text, 9, MUTED).pack(anchor="w")
            self.entry(card, variable, 32, show="•").pack(anchor="w", ipady=6, pady=(2, 10))

        def change():
            self.admin.reset_password(user.get(), password.get(), repeat.get())
            password.set("")
            repeat.set("")
            self.say(self.t("Пароль змінено."))
        self.button(card, self.t("Змінити пароль"), lambda: self.guard(change), "primary").pack(anchor="w")

    def build_log(self):
        head = tk.Frame(self.content, bg=BG)
        head.pack(fill="x", pady=(0, 12))
        self.label(head, self.t("Журнал"), 17, bold=True).pack(side="left")
        self.button(head, self.t("Відкрити папку"), lambda: self.open_folder(self.admin.log_file.parent)).pack(side="right")
        self.button(head, self.t("Оновити"), lambda: self.show("log")).pack(side="right", padx=8)
        text = tk.Text(self.content, wrap="none", font=("Consolas", 9), bg=CARD, fg=INK, relief="flat", padx=12, pady=10)
        text.insert("1.0", self.admin.log_tail() or self.t("Записів ще немає."))
        text.configure(state="disabled")
        text.see("end")
        text.pack(fill="both", expand=True)

    # --- дії ---------------------------------------------------------------------------
    def say(self, text):
        self.message.configure(text=text)

    def guard(self, action):
        """Помилка в обробнику tkinter інакше зникла б непомітно: у панелі немає консолі."""
        try:
            return action()
        except Exception as exc:
            messagebox.showerror("RentalDesk", str(exc), parent=self.root)

    def run(self, action, done, after=None):
        """Довгі дії йдуть у фоні, щоб вікно не завмирало. Віджетів фоновий потік не торкається."""
        if self.busy:
            return
        self.busy = True
        self.refresh_buttons()
        self.say(self.t("Зачекайте…"))
        self.progress.pack(side="bottom", fill="x", padx=24, pady=(0, 6))
        self.progress.start(12)

        def work():
            try:
                result, error = action(), None
            except Exception as exc:
                result, error = None, exc
            self.results.put(lambda: self.finish(result, error, done, after))
        threading.Thread(target=work, daemon=True).start()

    def finish(self, result, error, done, after):
        self.busy = False
        self.progress.stop()
        self.progress.pack_forget()
        self.show(self.page)
        if error:
            self.say("")
            messagebox.showerror("RentalDesk", str(error), parent=self.root)
        else:
            self.say(done(result) if callable(done) else done)
            if after:
                after()

    def poll_results(self):
        while not self.results.empty():
            self.results.get()()
        self.root.after(100, self.poll_results)

    def poll_status(self):
        def work():
            state = self.admin.status()[0]
            self.results.put(lambda: self.set_state(state))
        if not self.busy:
            threading.Thread(target=work, daemon=True).start()
        self.root.after(2500, self.poll_status)

    def set_state(self, state):
        self.state = state
        self.show_state()

    def confirm(self, title, text):
        return messagebox.askyesno(title, text, parent=self.root, icon="warning", default="no")

    def stop(self):
        if self.confirm(self.t("Зупинити сервер?"), self.t("Працівники не зможуть користуватися сайтом, доки ви не запустите сервер знову.")):
            self.run(self.admin.stop, self.t("Сервер зупинено."))

    def copy_url(self):
        self.root.clipboard_clear()
        self.root.clipboard_append(self.admin.url)
        self.say(self.t("Адресу скопійовано."))

    def create_backup(self):
        self.run(self.admin.create_backup, lambda path: self.t("Резервну копію створено: {file}", file=path.name))

    def restore(self):
        chosen = self.copies.selection()
        if not chosen:
            messagebox.showinfo("RentalDesk", self.t("Спочатку виберіть копію у списку."), parent=self.root)
        elif self.confirm(self.t("Відновити базу?"), self.t("Поточні дані буде замінено вибраною копією. Перед цим програма збереже їх окремою копією, а всі користувачі вийдуть із системи.")):
            self.run(lambda: self.admin.restore_backup(chosen[0]), self.t("Базу відновлено."))

    def check_update(self):
        found = []  # результат потрібен і рядку стану, і наступному кроку

        def done(update):
            found.append(update)
            if update:
                return self.t("Доступна версія {version}.", version=update[0])
            return self.t("Встановлено останню версію: {version}.", version=read_version(PROGRAM_DIR))

        def offer():
            if found[0]:
                version, commit = found[0]
                versions = self.t("Зараз: {current}. На GitHub: {new}.", current=read_version(PROGRAM_DIR), new=version)
                self.offer_update(versions, lambda progress: self.admin.update_online(commit, progress))
        self.run(self.admin.check_update, done, offer)

    def choose_update(self):
        source = filedialog.askopenfilename(parent=self.root, title=self.t("Виберіть архів із новою версією"), filetypes=[("ZIP", "*.zip")])
        if source:
            self.guard(lambda: self.confirm_update(source))

    def confirm_update(self, source):
        current, new = read_version(PROGRAM_DIR), self.admin.package_version(source)
        self.offer_update(self.t("Зараз: {current}. В архіві: {new}.", current=current, new=new) + " " + self.t("Вибирайте лише архів, якому довіряєте."),
                          lambda progress: self.admin.update(source, progress))

    def offer_update(self, versions, update):
        text = versions + "\n\n" + self.t("Файли програми буде замінено, база та налаштування залишаться. Сайт ненадовго зупиниться. Якщо нова версія не запуститься, програма поверне поточну.")
        if self.confirm(self.t("Оновити програму?"), text):
            progress = lambda message: self.results.put(lambda: self.say(message))
            self.run(lambda: update(progress), lambda version: self.t("Програму оновлено до версії {version}.", version=version),
                     lambda: messagebox.showinfo("RentalDesk", self.t("Готово. Закрийте панель і відкрийте її знову, щоб оновилася й вона."), parent=self.root))

    def save_settings(self):
        values = (self.host.get(), self.port.get(), self.time.get(), self.lan.get(), self.auto.get(), self.daily.get())
        self.run(lambda: self.admin.apply_settings(*values), self.t("Налаштування збережено."))

    def change_language(self, language):
        def apply():
            self.admin.set_language(language)
            self.build()
            self.say(self.t("Мова сайту за замовчуванням зміниться після перезапуску сервера."))
        if not self.busy:
            self.guard(apply)

    def open_folder(self, folder):
        Path(folder).mkdir(parents=True, exist_ok=True)
        os.startfile(folder)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--config", help="без цього параметра сервер працює просто з папки програми")
    args = parser.parse_args()
    config = Path(args.config) if args.config else PROGRAM_DIR / "config.json"
    if not args.config and not config.is_file():
        create_local_config(config)
    try:
        ServerManager(config).root.mainloop()
    except Exception as exc:
        messagebox.showerror("RentalDesk", str(exc))
        raise


if __name__ == "__main__":
    main()
