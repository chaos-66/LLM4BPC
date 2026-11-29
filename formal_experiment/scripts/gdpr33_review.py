"""Review six semantic elements for the 33 GDPR requirements in the paper."""

import hashlib
import json
import tkinter as tk
from pathlib import Path
from tempfile import NamedTemporaryFile
from tkinter import messagebox, ttk


ROOT = Path(__file__).resolve().parents[1]
PAPER = ROOT / "paper_experiments/04_gdpr_table_III_and_fig3"
DRAFT = ROOT / "data/development/human_review/gdpr33_six_element_draft_v1.json"
PROGRESS = ROOT / "outputs/development/human_review/gdpr33_review_progress.json"
FIELDS = {
    "modality": "情态",
    "actor": "主体",
    "action": "动作",
    "condition": "条件",
    "constraint": "约束",
    "exception": "例外",
}


def load_review(progress_path=PROGRESS):
    rules = json.loads((PAPER / "requirements_33.json").read_text(encoding="utf-8"))["rules"]
    source_hash = hashlib.sha256(
        json.dumps(rules, ensure_ascii=False, sort_keys=True).encode("utf-8")
    ).hexdigest()
    reference = json.loads((PAPER / "development_reference.json").read_text(encoding="utf-8"))
    citations = {case["requirement_id"]: case["citation"] for case in reference["cases"]}
    drafts = json.loads(DRAFT.read_text(encoding="utf-8"))["drafts"]
    ids = {rule["rule_id"] for rule in rules}
    if len(rules) != 33 or ids != drafts.keys() or ids != citations.keys():
        raise ValueError("法规、出处和预填答案的条目不一致。")
    if any(set(answers) != FIELDS.keys() for answers in drafts.values()):
        raise ValueError("预填答案缺少语义字段。")
    progress = {"source_sha256": source_hash, "reviews": {}}
    if progress_path.exists():
        progress = json.loads(progress_path.read_text(encoding="utf-8"))
        if progress["source_sha256"] != source_hash or progress["reviews"].keys() - ids:
            raise ValueError("已有审核进度与当前 33 条法规不匹配。")
    return rules, citations, drafts, progress


def save_review(path, progress, rule_id, answers, confirmed):
    reviews = {**progress["reviews"], rule_id: {"confirmed": confirmed, "answers": answers}}
    updated = {**progress, "reviews": reviews}
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as file:
        temporary = Path(file.name)
        json.dump(updated, file, ensure_ascii=False, indent=2)
        file.write("\n")
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
    progress.update(updated)


def run(window, progress_path=PROGRESS):
    rules, citations, drafts, progress = load_review(progress_path)
    reviews = progress["reviews"]
    index = next(
        (i for i, rule in enumerate(rules) if not reviews.get(rule["rule_id"], {}).get("confirmed")),
        len(rules) - 1,
    )
    window.title("GDPR 六要素审核")
    window.geometry("900x650")
    window.minsize(650, 530)
    panel = ttk.Frame(window, padding=14)
    panel.pack(fill="both", expand=True)
    panel.columnconfigure(1, weight=1)
    heading = ttk.Label(panel, font=("Microsoft YaHei UI", 13, "bold"))
    heading.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
    source = tk.Text(panel, height=6, width=1, wrap="word", padx=8, pady=6,
                     font=("Segoe UI", 11), background="#f1f4f8", relief="flat")
    source.grid(row=1, column=0, columnspan=2, sticky="nsew")
    panel.rowconfigure(1, weight=2)
    ttk.Label(panel, text="多项可每行填一项。原文没有的要素留空。").grid(
        row=2, column=0, columnspan=2, sticky="w", pady=(8, 6)
    )
    boxes = {}
    for row, (field, label) in enumerate(FIELDS.items(), start=3):
        ttk.Label(panel, text=label).grid(row=row, column=0, sticky="nw", padx=(0, 14), pady=5)
        box = tk.Text(panel, height=2, width=1, wrap="word", padx=5, pady=3,
                      font=("Segoe UI", 10), undo=True)
        box.grid(row=row, column=1, sticky="nsew", pady=2)
        panel.rowconfigure(row, weight=1)
        boxes[field] = box

    def show():
        rule = rules[index]
        rule_id = rule["rule_id"]
        heading.configure(text=f"{index + 1} / {len(rules)}   {citations[rule_id]}   ·   {rule_id}")
        source.configure(state="normal")
        source.delete("1.0", "end")
        source.insert("1.0", rule["text"])
        source.configure(state="disabled")
        current = progress["reviews"].get(rule_id, {}).get("answers", drafts[rule_id])
        for field, box in boxes.items():
            box.delete("1.0", "end")
            box.insert("1.0", "\n".join(current[field]))
            box.edit_reset()
        previous.configure(state="normal" if index else "disabled")
        next_button.configure(text="保存并完成" if index == len(rules) - 1 else "保存并下一条")
        status.configure(text=f"已确认 {sum(row['confirmed'] for row in progress['reviews'].values())} / {len(rules)}")

    def save(confirmed):
        rule_id = rules[index]["rule_id"]
        answers = {
            field: [line.strip() for line in box.get("1.0", "end-1c").splitlines() if line.strip()]
            for field, box in boxes.items()
        }
        prior = progress["reviews"].get(rule_id, {})
        if confirmed or answers != prior.get("answers", drafts[rule_id]):
            try:
                save_review(progress_path, progress, rule_id, answers, confirmed)
            except OSError as error:
                messagebox.showerror("保存失败", str(error), parent=window)
                return False
        return True

    def navigate(step):
        nonlocal index
        if not save(confirmed=step > 0):
            return
        index = min(index + step, len(rules) - 1)
        show()

    def close():
        if save(confirmed=False):
            window.destroy()

    footer = ttk.Frame(panel)
    footer.grid(row=9, column=0, columnspan=2, sticky="ew", pady=(12, 0))
    previous = ttk.Button(footer, text="上一条", command=lambda: navigate(-1))
    previous.pack(side="left")
    status = ttk.Label(footer)
    status.pack(side="left", padx=12)
    next_button = ttk.Button(footer, command=lambda: navigate(1))
    next_button.pack(side="right")
    window.protocol("WM_DELETE_WINDOW", close)
    show()


if __name__ == "__main__":
    app = tk.Tk()
    try:
        run(app)
    except (OSError, ValueError, KeyError) as error:
        app.withdraw()
        messagebox.showerror("无法打开审核", str(error), parent=app)
    else:
        app.mainloop()
