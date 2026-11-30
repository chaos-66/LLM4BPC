"""Fill the GDPR-33 relation review one requirement at a time in a local window."""

import json
import re
import tkinter as tk
from itertools import permutations, product
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import messagebox, ttk
from tkinter.scrolledtext import ScrolledText

import score_gdpr33_table1_structure_v1 as scoring


SLOT = re.compile(r"^(" + "|".join(re.escape(label + " = ") for label in scoring.REVIEW_LABELS.values())
                  + r")([^\n]*)$", re.M)


def load_inputs():
    baseline = json.loads(scoring.gdpr.REPORT.read_bytes())
    rules_data = scoring.gdpr.SOURCE.read_bytes()
    reference_data = scoring.PROJECTION.read_bytes()
    if (scoring.gdpr.digest(rules_data) != baseline["inputs"]["requirements"]["sha256"]
            or scoring.gdpr.digest(reference_data) != baseline["reference_projection_sha256"]):
        raise ValueError("法规或六要素审核记录与本次表 I 使用的版本不一致。")
    rules = json.loads(rules_data)["rules"]
    reference = {record["sample_id"]: record for record in json.loads(reference_data)["records"]}
    if len(rules) != 33 or {rule["rule_id"] for rule in rules} != reference.keys():
        raise ValueError("需要同一批 33 条法规及其审核记录。")
    return rules, reference


def choices_for(endpoints):
    actors = [code for code in endpoints if code.startswith("A")]
    actions = [code for code in endpoints if code.startswith("X")]
    return [[f"{left} > {right}" for left, right in pairs]
            for pairs in (product(actors, actions), permutations(actions, 2))]


class ReviewSheet:
    def __init__(self, path, rules, reference):
        self.path = path
        self.template = scoring.render_review(rules, reference)
        self.saved = path.read_bytes() if path.exists() else None
        text = self.saved.decode("utf-8-sig").replace("\r\n", "\n") if self.saved is not None else self.template
        # Reuse the scorer's parser for the exact packet and answers. Pending slots
        # are temporarily treated as empty for validation of a partial file.
        def fill_pending(match):
            answer = match[2].strip()
            return match[1] + ("-" if answer in (scoring.PENDING, "") else answer)

        scoring.parse_review(SLOT.sub(fill_pending, text), rules, reference)
        values = []
        for _, answer in SLOT.findall(text):
            answer = answer.strip()
            if answer in (scoring.PENDING, "", "-"):
                values.append(answer or scoring.PENDING)
            else:
                values.append(", ".join(re.sub(r"\s*[>→]\s*", " > ", pair.strip())
                                        for pair in re.split("[,，]", answer)))
        self.rows = [values[i:i + 2] for i in range(0, len(values), 2)]

    def save(self, index, values):
        if self.rows[index] == values:
            return
        current = self.path.read_bytes() if self.path.exists() else None
        if current != self.saved:
            raise ValueError("标注文件已在其他窗口改动。请从已保存的标注重新打开。")
        rows = self.rows.copy()
        rows[index] = values
        answers = (answer for row in rows for answer in row)
        content = SLOT.sub(lambda match: match[1] + next(answers), self.template).encode("utf-8")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(dir=self.path.parent, delete=False) as handle:
            temporary_path = Path(handle.name)
        try:
            temporary_path.write_bytes(content)
            temporary_path.replace(self.path)
        finally:
            temporary_path.unlink(missing_ok=True)
        self.saved = content
        self.rows = rows


class RelationChoices(ttk.LabelFrame):
    def __init__(self, parent, label, no_choices):
        super().__init__(parent, text=label, padding=8)
        self.no_choices = no_choices
        self.choices = ttk.Frame(self)
        self.choices.pack(fill="x", expand=True, anchor="nw")
        self.empty = tk.BooleanVar(self)
        ttk.Checkbutton(self, text="确认无关系", variable=self.empty,
                        command=self.select_empty).pack(anchor="w", pady=(8, 2))
        self.status = ttk.Label(self)
        self.status.pack(anchor="w")
        self.options = {}

    def show(self, candidates, value):
        for widget in self.choices.winfo_children():
            widget.destroy()
        current = value.split(", ")
        self.options = {pair: tk.BooleanVar(self, value=pair in current) for pair in candidates}
        for pair, selected in self.options.items():
            ttk.Checkbutton(self.choices, text=pair.replace(" > ", " → "), variable=selected,
                            command=self.select_pair).pack(anchor="w")
        if not candidates:
            ttk.Label(self.choices, text=self.no_choices, wraplength=230).pack(anchor="w")
        self.empty.set(value == "-")
        self.update_status()

    def select_empty(self):
        if self.empty.get():
            for selected in self.options.values():
                selected.set(False)
        self.update_status()

    def select_pair(self):
        self.empty.set(False)
        self.update_status()

    def update_status(self):
        count = sum(selected.get() for selected in self.options.values())
        status = f"已选 {count} 项" if count else scoring.PENDING
        if self.empty.get():
            status = "已确认无关系"
        self.status.configure(text=status)

    def value(self):
        if self.empty.get():
            return "-"
        return ", ".join(pair for pair, selected in self.options.items() if selected.get()) or scoring.PENDING


def run(window, rules, reference, sheet):
    index = next((i for i, row in enumerate(sheet.rows) if scoring.PENDING in row), 0)
    window.title("GDPR-33 关系标注")
    window.geometry("920x650")
    window.minsize(650, 570)
    panel = ttk.Frame(window, padding=16)
    panel.pack(fill="both", expand=True)
    heading = ttk.Label(panel, font=("Microsoft YaHei UI", 14, "bold"))
    heading.pack(anchor="w", pady=(0, 8))
    source_box = ScrolledText(panel, height=13, wrap="word", padx=10, pady=7, font=("Segoe UI", 11))
    source_box.pack(fill="both", expand=True)
    source_box.tag_configure("label", font=("Microsoft YaHei UI", 10, "bold"))

    ttk.Label(panel, text="在下方勾选成立的关系，可多选。拿不准或缺少主体、动作时，可先留待标注。",
              wraplength=600).pack(anchor="w", pady=(10, 0))
    groups = ttk.Frame(panel)
    groups.pack(fill="x", pady=8)
    no_choices = ("现有标注无法组成主体—动作对。", "现有标注少于两个动作，无法组成先后对。")
    relation_fields = [RelationChoices(groups, label, note)
                       for label, note in zip(scoring.REVIEW_LABELS.values(), no_choices)]
    for column, field in enumerate(relation_fields):
        groups.columnconfigure(column, weight=1, uniform="relation")
        field.grid(row=0, column=column, sticky="nsew", padx=(0, 8) if column == 0 else 0)

    footer = ttk.Frame(panel)
    footer.pack(fill="x")
    progress = ttk.Label(footer)
    progress.pack(side="left")

    def show():
        rule = rules[index]
        rid, source = rule["rule_id"], rule["text"]
        heading.configure(text=f"{index + 1} / {len(rules)}    {rid}")
        endpoints = scoring.review_endpoints(reference[rid], source)
        source_box.configure(state="normal")
        source_box.delete("1.0", "end")
        source_box.insert("end", "法规原文\n", "label")
        source_box.insert("end", source + "\n\n")
        source_box.insert("end", "已确认的主体与动作\n", "label")
        for code, (_, start, end) in endpoints.items():
            source_box.insert("end", f"{code}  ", "label")
            source_box.insert("end", f"{source[start:end]}  [{start}, {end})\n")
        source_box.configure(state="disabled")
        source_box.yview_moveto(0)
        for field, candidates, value in zip(relation_fields, choices_for(endpoints), sheet.rows[index]):
            field.show(candidates, value)
        previous.configure(state="normal" if index else "disabled")
        next_button.configure(text="保存" if index == len(rules) - 1 else "保存并下一条")
        labelled = sum(scoring.PENDING not in row for row in sheet.rows)
        progress.configure(text=f"已完成 {labelled} / {len(rules)} 条")

    def save():
        try:
            sheet.save(index, [field.value() for field in relation_fields])
        except (OSError, ValueError) as error:
            messagebox.showerror("保存失败", str(error), parent=window)
            return False
        return True

    def navigate(step):
        nonlocal index
        if save():
            index = min(max(0, index + step), len(rules) - 1)
            show()

    def close():
        if save():
            window.destroy()

    ttk.Button(footer, text="保存并退出", command=close).pack(side="right")
    next_button = ttk.Button(footer, command=lambda: navigate(1))
    next_button.pack(side="right", padx=8)
    previous = ttk.Button(footer, text="上一条", command=lambda: navigate(-1))
    previous.pack(side="right")
    window.protocol("WM_DELETE_WINDOW", close)
    show()


def main():
    window = tk.Tk()
    try:
        rules, reference = load_inputs()
        sheet = ReviewSheet(scoring.REVIEW, rules, reference)
    except (OSError, ValueError, KeyError) as error:
        window.withdraw()
        messagebox.showerror("无法打开标注", str(error), parent=window)
        window.destroy()
        return
    run(window, rules, reference, sheet)
    window.mainloop()


if __name__ == "__main__":
    main()
