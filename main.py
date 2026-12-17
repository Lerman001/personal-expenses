"""Графическое приложение «Учёт личных расходов»."""

from datetime import date
from pathlib import Path
import sqlite3
import tkinter as tk
from tkinter import messagebox, ttk

from journal import ALL_CATEGORIES, CATEGORIES, Journal
from journal import current_period, format_amount, parse_date, parse_expense


APP_NAME = "Учёт личных расходов"
DATE_FORMAT = "%d.%m.%Y"
DB_PATH = Path(__file__).resolve().parent / "data" / "expenses.db"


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
        root.geometry("1080x665")
        root.minsize(900, 590)
        root.configure(background="#edf2f5")
        root.protocol("WM_DELETE_WINDOW", self.close)
        self._style()
        self._build()
        self.clear_form()
        self.reset_filter()

    def _style(self) -> None:
        self.root.option_add("*Font", ("Segoe UI", 10))
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure("TFrame", background="#edf2f5")
        style.configure("Surface.TFrame", background="#ffffff")
        style.configure("TLabel", background="#ffffff", foreground="#172c37")
        style.configure("Heading.TLabel", font=("Segoe UI", 12, "bold"))
        style.configure("Summary.TLabel", font=("Segoe UI", 18, "bold"), foreground="#075c52")
        style.configure("Status.TLabel", background="#edf2f5", foreground="#2c4857")
        style.configure("Error.TLabel", background="#edf2f5", foreground="#af2118")
        style.configure("TButton", padding=(12, 6))
        style.configure("Accent.TButton", background="#097566", foreground="#ffffff")
        style.map("Accent.TButton", background=[("active", "#075f53")])
        style.configure("Treeview", rowheight=27, fieldbackground="#ffffff", background="#ffffff")
        style.configure("Treeview.Heading", background="#e8eef2", foreground="#172c37",
                        font=("Segoe UI", 10, "bold"), padding=5)
        style.map("Treeview", background=[("selected", "#d0ebe7")],
                  foreground=[("selected", "#163c38")])

    def _field(self, parent, column, label, variable, values=None):
        ttk.Label(parent, text=label).grid(row=0, column=column, padx=(0, 12), pady=(0, 4), sticky="w")
        if values is not None:
            field = ttk.Combobox(parent, textvariable=variable, values=values, state="readonly", width=17)
        else:
            field = ttk.Entry(parent, textvariable=variable, width=15)
        field.grid(row=1, column=column, padx=(0, 12), sticky="ew")
        return field

    def _build(self) -> None:
        banner = tk.Frame(self.root, background="#143341", padx=22, pady=12)
        banner.pack(fill="x")
        tk.Label(banner, text=APP_NAME, background="#143341", foreground="#ffffff",
                 font=("Segoe UI", 18, "bold")).pack(anchor="w")

        form = ttk.Frame(self.root, style="Surface.TFrame", padding=(14, 8))
        form.pack(fill="x", padx=18, pady=(12, 6))
        form.columnconfigure(3, weight=1)
        self.day_entry = self._field(form, 0, "Дата (дд.мм.гггг)", self.day)
        self._field(form, 1, "Сумма, руб.", self.amount)
        self._field(form, 2, "Категория", self.category, CATEGORIES)
        self._field(form, 3, "Комментарий", self.note)
        self.save_button = ttk.Button(form, text="Добавить", command=self.save, style="Accent.TButton")
        self.save_button.grid(row=1, column=4, padx=(0, 6))
        ttk.Button(form, text="Сбросить ввод", command=self.clear_form).grid(row=1, column=5)

        filters = ttk.Frame(self.root, style="Surface.TFrame", padding=(14, 7))
        filters.pack(fill="x", padx=18, pady=(0, 7))
        self._field(filters, 0, "Период с", self.filter_start)
        self._field(filters, 1, "По", self.filter_end)
        self._field(filters, 2, "Категория в таблице", self.filter_category,
                    (ALL_CATEGORIES, *CATEGORIES))
        self.filter_button = ttk.Button(filters, text="Применить", command=self.apply_filter)
        self.filter_button.grid(row=1, column=3, padx=(0, 6))
        self.reset_button = ttk.Button(filters, text="Текущий месяц", command=self.reset_filter)
        self.reset_button.grid(row=1, column=4)
        filters.columnconfigure(5, weight=1)

        content = ttk.Frame(self.root, padding=(18, 0, 18, 0))
        content.pack(fill="both", expand=True)
        journal = ttk.Frame(content, style="Surface.TFrame", padding=(12, 8))
        journal.pack(side="left", fill="both", expand=True)
        journal.columnconfigure(0, weight=1)
        journal.rowconfigure(1, weight=1)
        ttk.Label(journal, text="Журнал расходов", style="Heading.TLabel").grid(
            row=0, column=0, sticky="w", pady=(0, 7)
        )
        self.table = ttk.Treeview(journal, columns=("day", "category", "note", "amount"),
                                  show="headings", selectmode="browse", height=7)
        self.table.grid(row=1, column=0, sticky="nsew")
        scroller = ttk.Scrollbar(journal, orient="vertical", command=self.table.yview)
        scroller.grid(row=1, column=1, sticky="ns")
        self.table.configure(yscrollcommand=scroller.set)
        for key, title, width, stretch in (
            ("day", "Дата", 92, False), ("category", "Категория", 112, False),
            ("note", "Комментарий", 180, True), ("amount", "Сумма, руб.", 95, False),
        ):
            anchor = "e" if key == "amount" else "w"
            self.table.heading(key, text=title, anchor=anchor)
            self.table.column(key, width=width, anchor=anchor, stretch=stretch)
        self.table.tag_configure("alternate", background="#f2f6f8")
        self.table.bind("<Double-1>", self.begin_edit)
        actions = ttk.Frame(journal, style="Surface.TFrame")
        actions.grid(row=2, column=0, sticky="w", pady=(8, 0))
        self.edit_button = ttk.Button(actions, text="Изменить", command=self.begin_edit)
        self.edit_button.pack(side="left", padx=(0, 6))
        self.delete_button = ttk.Button(actions, text="Удалить", command=self.delete)
        self.delete_button.pack(side="left")

        summary = ttk.Frame(content, style="Surface.TFrame", padding=(14, 10))
        summary.pack(side="right", fill="y", padx=(9, 0))
        ttk.Label(summary, text="Итого за период", font=("Segoe UI", 11, "bold")).grid(
            row=0, column=0, columnspan=2, sticky="w"
        )
        ttk.Label(summary, textvariable=self.total, style="Summary.TLabel",
                  font=("Segoe UI", 17, "bold")).grid(
            row=1, column=0, columnspan=2, sticky="w", pady=(3, 2)
        )
        ttk.Label(summary, textvariable=self.count).grid(
            row=2, column=0, columnspan=2, sticky="w", pady=(0, 8)
        )
        ttk.Separator(summary).grid(row=3, column=0, columnspan=2, sticky="ew", pady=(0, 5))
        self.category_totals = {}
        for row, name in enumerate(CATEGORIES, start=4):
            value = tk.StringVar()
            self.category_totals[name] = value
            ttk.Label(summary, text=name).grid(row=row, column=0, sticky="w", pady=3)
            ttk.Label(summary, textvariable=value).grid(row=row, column=1, sticky="e", padx=(10, 0))

        self.status_label = ttk.Label(self.root, textvariable=self.status, style="Status.TLabel")
        self.status_label.pack(fill="x", padx=20, pady=7)

    def _message(self, text: str, error: bool = False) -> None:
        self.status_label.configure(style="Error.TLabel" if error else "Status.TLabel")
        self.status.set(text)

    def clear_form(self) -> None:
        self.edit_id = None
        self.day.set(date.today().strftime(DATE_FORMAT))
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
        self.save_button.configure(text="Сохранить изменения")
        self._message("Измените поля и нажмите «Сохранить изменения».")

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
            self._message(result)

    def delete(self) -> None:
        selected = self.table.selection()
        if not selected:
            self._message("Выберите запись для удаления.", error=True)
            return
        record = self.rows[selected[0]]
        prompt = f"Удалить расход «{record.data.category}» на {format_amount(record.data.kopecks)} руб.?"
        if not messagebox.askyesno("Удаление расхода", prompt, parent=self.root):
            return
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
        start, end = current_period(date.today())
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

    def refresh(self, period: tuple[date, date, str]) -> bool:
        try:
            records = self.journal.select(*period)
        except (sqlite3.Error, ValueError):
            self._message("Не удалось прочитать расходы из базы данных.", error=True)
            return False

        self.period = period
        self.rows = {str(record.id): record for record in records}
        children = self.table.get_children()
        if children:
            self.table.delete(*children)
        by_category = dict.fromkeys(CATEGORIES, 0)
        for index, (key, record) in enumerate(self.rows.items()):
            data = record.data
            self.table.insert("", "end", iid=key, values=(
                data.day.strftime(DATE_FORMAT), data.category, data.note, format_amount(data.kopecks)
            ), tags=("alternate",) if index % 2 else ())
            by_category[data.category] += data.kopecks

        self.total.set(f"{format_amount(sum(by_category.values()))} руб.")
        self.count.set(f"Количество расходов: {len(records)}")
        for name, value in self.category_totals.items():
            value.set(format_amount(by_category[name]))
        return True

    def close(self) -> None:
        self.journal.close()
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    root.withdraw()
    try:
        journal = Journal(DB_PATH)
    except (sqlite3.Error, OSError):
        messagebox.showerror(
            APP_NAME, "Не удалось открыть базу расходов. Проверьте папку data и файл expenses.db.",
            parent=root,
        )
        root.destroy()
        return
    ExpenseApp(root, journal)
    root.deiconify()
    root.mainloop()


if __name__ == "__main__":
    main()

