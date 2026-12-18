"""Графическое приложение «Учёт личных расходов»."""

from datetime import date
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
import sys
import os
from analysis import Month, money, previous, totals
from journal import parse_amount
from demo import fill
import tkinter as tk
from tkinter import messagebox, ttk

from journal import ALL_CATEGORIES, CATEGORIES, Journal
from journal import current_period, format_amount, parse_date, parse_expense


APP_NAME = "Учёт личных расходов 2.0"
DATE_FORMAT = "%d.%m.%Y"
BASE = Path(sys.executable if getattr(sys, "frozen", False) else __file__).resolve().parent
NAVY = "#142c45"
TEAL = "#007567"
MUTED = "#52697f"
BG = "#ecf1f6"
RED = "#ad3434"
WHITE = "#ffffff"


def label(frame, text, size=15, color=NAVY, bold=False):
    return tk.Label(frame, text=text, bg=WHITE if isinstance(frame, ttk.Treeview) else frame["bg"], fg=color, anchor="w",
                    font=("Segoe UI", -size, "bold" if bold else "normal"))


def button(frame, text, action, accent=False):
    return tk.Button(frame, text=text, command=action, relief="flat", bd=0, padx=13, pady=7,
                     font=("Segoe UI", -15, "bold"), cursor="hand2",
                     bg=TEAL if accent else "#e4edf5", fg=WHITE if accent else NAVY,
                     activebackground="#075b59", activeforeground=WHITE)


HELP = """Новая запись
Введите дату ДД.ММ.ГГГГ не позднее сегодняшней. Сумма от 0,01 до 999 999,99 ₽ без пробелов, с точкой или запятой. Выберите категорию. Комментарий до 200 символов можно оставить пустым. Нажмите «Добавить».

Работа со строкой
Двойной щелчок открывает запись целиком. После правки нажмите «Сохранить». Кнопка «Очистить» отменит правку. Удаление требует подтверждения.

Период
Обе границы включены. Задайте даты и категорию, затем нажмите «Применить». «Итоги периода» покажут разбивку выборки. «Текущий месяц» сбросит фильтры. «Месяцем ранее» отсчитывается от начала применённого периода.

Бюджет и отчёт
Правая колонка учитывает все категории месяца первой даты фильтра. Укажите лимит и нажмите «Задать». С 80 % появится предупреждение. Разница рассчитана по всем записям двух месяцев. «Отчёт за месяц» открывает сводку. Файл HTML сохраняется в reports рядом с программой. Его можно открыть в браузере и распечатать."""


class ExpenseApp:
    def __init__(self, root: tk.Tk, journal: Journal):
        self.root = root
        self.journal = journal
        self.rows = {}
        self.edit_id = None
        self.period = (*current_period(date.today()), ALL_CATEGORIES)
        self.day = tk.StringVar()
        self.amount = tk.StringVar()
        self.category = tk.StringVar()
        self.note = tk.StringVar()
        self.filter_start = tk.StringVar()
        self.filter_end = tk.StringVar()
        self.filter_category = tk.StringVar()
        self.total = tk.StringVar()
        self.count = tk.StringVar()
        self.status = tk.StringVar()

        root.title(APP_NAME)
        root.geometry("1220x723")
        root.minsize(1100, 660)
        root.configure(bg=BG)
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.demo = journal.path.name == "demo.db"
        self.page = None
        self.limit = tk.StringVar()
        self._build()
        self.clear_form()
        self.choose(date(2026, 10, 1) if self.demo else date.today())
        root.bind("<F1>", lambda event: self.help())
        root.bind("<Escape>", lambda event: self.back())

    def _build(self):
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("Treeview", font=("Segoe UI", -15), rowheight=34,
                        foreground=NAVY, borderwidth=0, background=WHITE, fieldbackground=WHITE)
        style.configure("Treeview.Heading", font=("Segoe UI", -14, "bold"),
                        foreground=MUTED, background=BG, relief="flat", padding=6)
        style.map("Treeview", background=[("selected", "#c1e8e3")], foreground=[("selected", NAVY)])
        style.configure("TEntry", padding=6)
        style.configure("TCombobox", padding=6)
        self.root.option_add("*TCombobox*Listbox.font", ("Segoe UI", -16))
        self.home = tk.Frame(self.root, bg=BG)
        self.home.pack(fill="both", expand=True)
        header = tk.Frame(self.home, bg=NAVY, padx=21, pady=10)
        header.pack(fill="x")
        label(header, APP_NAME, 23, WHITE, True).pack(side="left")
        if self.demo:
            label(header, "   /   Демонстрация", 16, "#8de6d4").pack(side="left")
        button(header, "Справка    F1", self.help).pack(side="right")
        self.status_label = label(self.home, "", 15, TEAL, True)
        self.status_label.config(textvariable=self.status)
        self.status_label.pack(side="bottom", fill="x", padx=21, pady=6)
        self._form()
        body = tk.Frame(self.home, bg=BG)
        body.pack(fill="both", expand=True, padx=16)
        self.side = tk.Frame(body, bg=WHITE, width=342, padx=16, pady=10)
        self.side.pack(side="right", fill="y", padx=(12, 0))
        self.side.pack_propagate(False)
        left = tk.Frame(body, bg=WHITE, padx=13, pady=12)
        left.pack(fill="both", expand=True)
        self._filters(left)
        self._table(left)
        self._budget()

    def _field(self, frame, col, var, width, values=None, title=None):
        if title:
            label(frame, title, 14, MUTED, True).grid(row=0, column=col, sticky="w", pady=(0, 3))
        if values:
            widget = ttk.Combobox(frame, textvariable=var, values=values, state="readonly")
        else:
            widget = ttk.Entry(frame, textvariable=var)
        widget.configure(width=width, font=("Segoe UI", -16))
        widget.grid(row=1, column=col, sticky="ew", padx=(0, 8))
        return widget

    def _form(self):
        frame = tk.Frame(self.home, bg=WHITE, padx=15, pady=11)
        frame.pack(fill="x", padx=16, pady=12)
        frame.columnconfigure(3, weight=1)
        self.date_box = self._field(frame, 0, self.day, 12, title="Дата")
        self.amount_box = self._field(frame, 1, self.amount, 12, title="Сумма, ₽")
        self._field(frame, 2, self.category, 14, CATEGORIES, "Категория")
        self._field(frame, 3, self.note, 13, title="Комментарий")
        self.save_button = button(frame, "Добавить", self.save, True)
        self.save_button.grid(row=1, column=4)
        button(frame, "Очистить", self.clear_form).grid(row=1, column=5, padx=(8, 0))

    def _filters(self, left):
        top = tk.Frame(left, bg=WHITE)
        top.pack(fill="x")
        label(top, "Журнал", 21, NAVY, True).pack(side="left")
        button(top, "Текущий месяц", self.reset_filter).pack(side="right")
        button(top, "Месяцем ранее", self.earlier).pack(side="right", padx=7)
        button(top, "Итоги периода", self.breakdown).pack(side="right")
        filters = tk.Frame(left, bg=WHITE)
        filters.pack(fill="x", pady=10)
        self._field(filters, 0, self.filter_start, 11)
        self._field(filters, 1, self.filter_end, 11)
        self._field(filters, 2, self.filter_category, 15, (ALL_CATEGORIES, *CATEGORIES))
        filters.columnconfigure(2, weight=1)
        button(filters, "Применить", self.apply_filter, True).grid(row=1, column=3)
        self.active = label(left, "", 14, MUTED)
        self.active.pack(fill="x", pady=(0, 6))

    def _table(self, left):
        bottom = tk.Frame(left, bg=WHITE)
        bottom.pack(side="bottom", fill="x", pady=(9, 0))
        self.summary = label(bottom, "", 17, NAVY, True)
        self.summary.pack(side="left")
        button(bottom, "Удалить", self.delete).pack(side="right")
        button(bottom, "Изменить", self.begin_edit).pack(side="right", padx=6)
        scroll = ttk.Scrollbar(left)
        scroll.pack(side="right", fill="y")
        cols = ("Дата", "Категория", "Комментарий", "Сумма, ₽")
        self.table = ttk.Treeview(left, columns=cols, show="headings", selectmode="browse",
                                  height=3, yscrollcommand=scroll.set)
        for col, width in zip(cols, (118, 135, 110, 143)):
            anchor = "e" if col == cols[-1] else "w"
            self.table.heading(col, text=col, anchor=anchor)
            self.table.column(col, width=width, anchor=anchor, stretch=col == cols[2])
        self.table.tag_configure("alternate", background="#f3f7fa")
        self.table.pack(fill="both", expand=True)
        self.table.bind("<Double-1>", self.begin_edit)
        self.table.bind("<Return>", self.begin_edit)
        scroll.config(command=self.table.yview)
        self.empty = label(self.table, "За этот период записей нет", 17, MUTED)
        self.table.bind("<Configure>", self.defer_fit)
        self.table.bind("<ButtonRelease-1>", self.defer_fit)
        self.fit_job = None
        self.table.configure(yscrollcommand=lambda first, last: self.scrolled(scroll, first, last))

    def scrolled(self, scroll, first, last):
        scroll.set(first, last)
        self.defer_fit()

    def defer_fit(self, event=None):
        if self.fit_job:
            self.root.after_cancel(self.fit_job)
        self.fit_job = self.root.after_idle(self.fit_notes)

    def fit_notes(self, event=None):
        # В форме редактирования всегда доступен исходный комментарий.
        import tkinter.font as font
        face = font.Font(family="Segoe UI", size=-15)
        width = self.table.column("Комментарий", "width") - 13
        self.fit_job = None
        # Измерение текста средствами Tk нужно только для видимых строк.
        visible = {self.table.identify_row(y) for y in range(0, self.table.winfo_height(), 12)}
        visible.add(self.table.identify_row(self.table.winfo_height() - 1))
        for key in visible:
            if key not in self.rows:
                continue
            text = self.rows[key].data.note
            if len(text) * 18 > width and face.measure(text) > width:
                lo, hi = 0, len(text)
                while lo < hi:
                    mid = (lo + hi + 1) // 2
                    if face.measure(text[:mid] + "…") <= width:
                        lo = mid
                    else:
                        hi = mid - 1
                text = text[:lo] + "…"
            if text and self.table.set(key, "Комментарий") != text:
                self.table.set(key, "Комментарий", text)

    def _budget(self):
        f = self.side
        self.heading = label(f, "", 18, NAVY, True)
        self.heading.pack(fill="x")
        self.spent = label(f, "", 23, TEAL, True)
        self.spent.pack(fill="x")
        self.compare = label(f, "", 14, MUTED)
        self.compare.pack(fill="x")
        self.chart = tk.Canvas(f, bg=WHITE, highlightthickness=0, height=141)
        self.chart.pack(fill="x", pady=4)
        self.caption = label(f, "", 15, NAVY, True)
        self.caption.pack(fill="x")
        row = tk.Frame(f, bg=WHITE)
        row.pack(fill="x", pady=5)
        row.columnconfigure(0, weight=1)
        self._field(row, 0, self.limit, 10)
        button(row, "Задать", self.set_limit).grid(row=1, column=1)
        self.alert = label(f, "", 15, TEAL, True)
        self.alert.pack(fill="x")
        self.advice = label(f, "", 14, MUTED)
        self.advice.pack(fill="x")
        button(f, "Отчёт за месяц", self.report, True).pack(side="bottom", fill="x", pady=3)

    def _message(self, text, error=False):
        self.status_label.configure(fg=RED if error else TEAL)
        self.status.set(text)

    def clear_form(self) -> None:
        self.edit_id = None
        self.day.set("20.10.2026" if self.demo else date.today().strftime(DATE_FORMAT))
        self.amount.set("")
        self.category.set(CATEGORIES[0])
        self.note.set("")
        self.save_button.configure(text="Добавить")
        self._message("")

    def begin_edit(self, event=None) -> None:
        selected = self.table.selection()
        if not selected:
            self._message("Выберите запись для изменения.", error=True)
            return
        record = self.rows[selected[0]]
        data = record.data
        self.edit_id = record.id
        self.day.set(data.day.strftime(DATE_FORMAT))
        self.amount.set(format_amount(data.kopecks, grouped=False))
        self.category.set(data.category)
        self.note.set(data.note)
        self.save_button.configure(text="Сохранить")
        self._message("Измените поля и нажмите «Сохранить».")

    def save(self) -> None:
        try:
            data = parse_expense(self.day.get(), self.amount.get(), self.category.get(), self.note.get())
            if self.edit_id is None:
                self.journal.add(data)
                result = "Расход добавлен."
            else:
                self.journal.update(self.edit_id, data)
                result = "Изменения сохранены."
        except ValueError as error:
            self._message(str(error), error=True)
            return
        except sqlite3.Error:
            self._message("Не удалось сохранить запись. Проверьте доступ к базе данных.", error=True)
            return
        self.clear_form()
        if self.refresh(self.period):
            start, end, category = self.period
            if not start <= data.day <= end or category not in (ALL_CATEGORIES, data.category):
                result += " Запись за пределами фильтра."
            self._message(result)

    def delete(self) -> None:
        selected = self.table.selection()
        if not selected:
            self._message("Выберите запись для удаления.", error=True)
            return
        record = self.rows[selected[0]]
        prompt = f"Удалить расход «{record.data.category}» на {format_amount(record.data.kopecks)} руб.?"
        self.show_page("Подтвердите удаление", prompt, "Удалить", lambda: self.remove(record))

    def remove(self, record):
        self.back()
        try:
            self.journal.delete(record.id)
        except ValueError as error:
            self._message(str(error), error=True)
            return
        except sqlite3.Error:
            self._message("Не удалось удалить запись. Проверьте доступ к базе данных.", error=True)
            return
        if self.edit_id == record.id:
            self.clear_form()
        if self.refresh(self.period):
            self._message("Расход удалён.")

    def reset_filter(self) -> None:
        self.choose(date.today())

    def earlier(self):
        day = previous(self.period[0])
        if day:
            self.choose(day)

    def choose(self, day):
        start, end = current_period(day)
        self.filter_start.set(start.strftime(DATE_FORMAT))
        self.filter_end.set(end.strftime(DATE_FORMAT))
        self.filter_category.set(ALL_CATEGORIES)
        self.apply_filter()

    def apply_filter(self) -> None:
        try:
            start = parse_date(self.filter_start.get(), "Начало периода")
            end = parse_date(self.filter_end.get(), "Конец периода")
            category = self.filter_category.get()
            if start > end:
                raise ValueError("Начало периода должно быть не позже окончания.")
            if category not in (ALL_CATEGORIES, *CATEGORIES):
                raise ValueError("Выберите категорию фильтра из списка.")
        except ValueError as error:
            self._message(str(error), error=True)
            return
        if self.refresh((start, end, category)):
            self._message("Фильтр применён.")



    def refresh(self, period):
        try:
            records = self.journal.select(*period)
            month = Month(self.journal, period[0])
        except (sqlite3.Error, ValueError, OverflowError):
            self._message("Ошибка чтения. Проверьте файл базы и повторите попытку.", True)
            return False
        self.period = period
        start, end, name = period
        self.active.config(text=f"{start:%d.%m.%Y}  —  {end:%d.%m.%Y}    /    {name}")
        self.rows = {str(r.id): r for r in records}
        self.table.delete(*self.table.get_children())
        for index, (key, row) in enumerate(self.rows.items()):
            d = row.data
            self.table.insert("", "end", iid=key, values=(
                d.day.strftime(DATE_FORMAT), d.category, d.note, format_amount(d.kopecks)
            ), tags=("alternate",) if index % 2 else ())
        self.defer_fit()
        self.empty.place_forget()
        if not records:
            self.empty.place(relx=.5, rely=.57, anchor="center")
        self.count.set(str(len(records)))
        self.total.set(money(sum(totals(records).values())))
        self.summary.config(text=f"{self.total.get()}    /    записей: {self.count.get()}")
        self.month = month
        self.draw_month()
        return True

    def draw_month(self):
        m = self.month
        self.heading.config(text=f"{m.start:%m.%Y}   /   Все категории")
        self.spent.config(text=money(m.total))
        self.compare.config(text=m.comparison)
        self.chart.delete("all")
        for i, (name, amount) in enumerate(m.amounts.items()):
            y = i * 23 + 12
            self.chart.create_text(0, y, text=name, anchor="w", font=("Segoe UI", -14), fill=NAVY)
            bar = amount / max(1, max(m.amounts.values()))
            if amount:
                self.chart.create_rectangle(93, y-4, 93+83*bar, y+4, fill=TEAL, width=0)
            amount_text = format_amount(amount)
            self.chart.create_text(306, y, text=amount_text, anchor="e",
                                   font=("Segoe UI", -12 if len(amount_text) > 16 else -14), fill=NAVY)
        self.caption.config(text="Бюджет, ₽" if not m.budget else f"Бюджет, ₽    /    остаток {money(m.balance)}")
        self.limit.set(format_amount(m.budget, False) if m.budget else "")
        color = RED if m.budget and m.total >= m.budget else TEAL
        if m.budget and m.budget * 80 <= m.total * 100 < m.budget * 100:
            color = "#965400"
        self.alert.config(text=m.state, fg=color)
        self.advice.config(text=m.advice)

    def breakdown(self):
        start, end, name = self.period
        amounts = totals(self.rows.values())
        text = f"{name}\t{self.total.get()}\nЗаписей\t{self.count.get()}\n\n"
        text += "\n".join(f"{k}\t{money(v)}" for k, v in amounts.items())
        self.show_page(f"Итоги периода   /   {start:%d.%m.%Y} — {end:%d.%m.%Y}", text)

    def set_limit(self):
        try:
            self.journal.set_budget(self.period[0], parse_amount(self.limit.get()))
        except ValueError as exc:
            self._message(str(exc), True)
            return
        except sqlite3.Error:
            self._message("Не удалось записать бюджет.", True)
            return
        if self.refresh(self.period):
            self._message("Бюджет месяца сохранён.")

    def back(self):
        if self.page:
            self.page.destroy()
            self.page = None
            self.home.pack(fill="both", expand=True)

    def show_page(self, title, text, action=None, callback=None):
        self.back()
        self.home.pack_forget()
        page = self.page = tk.Frame(self.root, bg=WHITE, padx=42, pady=24)
        page.pack(fill="both", expand=True, padx=20, pady=18)
        label(page, title, 26, NAVY, True).pack(fill="x", pady=(0, 13))
        bottom = tk.Frame(page, bg=WHITE)
        bottom.pack(side="bottom", fill="x", pady=8)
        button(bottom, "Вернуться в журнал", self.back).pack(side="left")
        if action:
            self.action = button(bottom, action, callback, True)
            self.action.pack(side="right")
        self.feedback = label(page, "", 15, TEAL)
        self.feedback.pack(side="bottom", fill="x")
        info = tk.Text(page, font=("Segoe UI", -18), fg=NAVY, relief="flat", wrap="word",
                       spacing3=4, tabs=("360",))
        scroll = ttk.Scrollbar(page, command=info.yview)
        scroll.pack(side="right", fill="y")
        info.config(yscrollcommand=scroll.set)
        info.insert("1.0", text)
        info.config(state="disabled")
        info.pack(fill="both", expand=True)

    def help(self):
        self.show_page("Справка", HELP)

    def report(self):
        if not self.refresh(self.period):
            return
        m = self.month
        text = "\n".join(f"{name}\t{value}" for name, value in m.facts())
        text += "\n\n" + "\n".join(f"{name}\t{money(value)}" for name, value in m.amounts.items())
        self.show_page(f"Отчёт за {m.start:%m.%Y}    /    Все категории", text, "Сохранить HTML", self.export)

    def export(self):
        try:
            path = self.month.export(self.journal.path.parent.parent / "reports")
        except OSError:
            self.feedback.config(text="Ошибка записи. Проверьте доступ к папке reports.", fg=RED)
            return
        self.feedback.config(text=f"Сохранено в reports  /  {path.name}", fg=TEAL)
        self.action.config(text="Открыть отчёт", command=lambda: self.open_file(path))

    def open_file(self, path):
        try:
            os.startfile(path)
        except OSError:
            self.feedback.config(text="Откройте файл из папки reports в браузере.", fg=RED)

    def close(self):
        self.journal.close()
        self.root.destroy()


def open_journal(path, demo):
    if demo and not path.exists():
        # Публикуем заполненный файл только после успешного создания всех примеров.
        path.parent.mkdir(parents=True, exist_ok=True)
        with TemporaryDirectory(dir=path.parent) as folder:
            sample = Path(folder) / "demo.db"
            journal = Journal(sample)
            try:
                fill(journal)
            finally:
                journal.close()
            if not path.exists():
                sample.rename(path)
    return Journal(path)


def main():
    root = tk.Tk()
    root.withdraw()
    demo = "--demo" in sys.argv
    path = BASE / "data" / ("demo.db" if demo else "expenses_v2.db")
    try:
        journal = open_journal(path, demo)
    except (sqlite3.Error, OSError, ValueError):
        messagebox.showerror(APP_NAME, f"Не удалось открыть {path.name}. Проверьте доступ к папке data и целостность базы.", parent=root)
        root.destroy()
        return
    ExpenseApp(root, journal)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()

