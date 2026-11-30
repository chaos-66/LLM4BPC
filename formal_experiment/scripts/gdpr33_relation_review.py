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


def run(window, rules, reference, sheet):
    index = next((i for i, row in enumerate(sheet.rows) if scoring.PENDING in row), 0)
    window.title("GDPR-33 关系标注")
    window.geometry("920x705")
    window.minsize(650, 575)
    panel = ttk.Frame(window, padding=16)
    panel.pack(fill="both", expand=True)
    heading = ttk.Label(panel, font=("Microsoft YaHei UI", 14, "bold"))
    heading.pack(anchor="w", pady=(0, 8))
    source_box = ScrolledText(panel, height=13, wrap="word", padx=10, pady=7, font=("Segoe UI", 11))
    source_box.pack(fill="both", expand=True)
    source_box.tag_configure("label", font=("Microsoft YaHei UI", 10, "bold"))

    groups = ttk.Frame(panel)
    groups.pack(fill="x", pady=9)
    lists, empty_flags = [], []
    for kind, label in enumerate(scoring.REVIEW_LABELS.values()):
        group = ttk.LabelFrame(groups, text=label, padding=8)
        group.grid(row=0, column=kind, sticky="nsew", padx=(0, 8) if kind == 0 else 0)
        groups.columnconfigure(kind, weight=1, uniform="relation")
        box = tk.Listbox(group, selectmode="multiple", exportselection=False, height=5, font=("Segoe UI", 11))
        scrollbar = ttk.Scrollbar(group, orient="vertical", command=box.yview)
        box.configure(yscrollcommand=scrollbar.set)
        box.grid(row=0, column=0, sticky="ew")
        scrollbar.grid(row=0, column=1, sticky="ns")
        group.columnconfigure(0, weight=1)
        empty = tk.BooleanVar(window)
        ttk.Checkbutton(group, text="确认无关系", variable=empty,
                        command=lambda b=box: b.selection_clear(0, "end")).grid(row=1, column=0, sticky="w", pady=(6, 0))
        box.bind("<<ListboxSelect>>", lambda _, b=box, v=empty: v.set(False) if b.curselection() else None)
        lists.append(box)
        empty_flags.append(empty)

    ttk.Label(panel, text="点击成立的编号组合，可多选。拿不准可留空，普通 and 不自动算先后。",
              wraplength=600).pack(anchor="w", pady=(0, 8))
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
        for box, empty, candidates, value in zip(lists, empty_flags, choices_for(endpoints), sheet.rows[index]):
            box.delete(0, "end")
            if candidates:
                box.insert("end", *[pair.replace(" > ", " → ") for pair in candidates])
            for i, pair in enumerate(candidates):
                if pair in value.split(", "):
                    box.selection_set(i)
            empty.set(value == "-")
        previous.configure(state="normal" if index else "disabled")
        next_button.configure(text="保存" if index == len(rules) - 1 else "保存并下一条")
        labelled = sum(scoring.PENDING not in row for row in sheet.rows)
        progress.configure(text=f"已完成 {labelled} / {len(rules)} 条")

    def save():
        values = []
        for box, empty in zip(lists, empty_flags):
            selected = [box.get(i).replace(" → ", " > ") for i in box.curselection()]
            values.append("-" if empty.get() else ", ".join(selected) or scoring.PENDING)
        try:
            sheet.save(index, values)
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
