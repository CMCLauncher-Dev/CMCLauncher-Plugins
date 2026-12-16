"""Offline-capable CPTS manager. Only operates on local files."""
import json
import tkinter as tk
from datetime import datetime, timedelta, timezone
from tkinter import ttk, filedialog, messagebox, simpledialog

from pathlib import Path
from cryptography.hazmat.primitives import serialization as pem

from cpts_trust import (ROOT, ID, TIERS, atomic, drafts, fingerprint,
                        new_root, read_public, require, save, sign_policy,
                        validate, verified_policy)


class Manager:
    def __init__(self, window, folder=ROOT / "trust"):
        self.window, self.folder = window, folder
        self.anchor = folder / "root.pub"
        self.data = drafts(folder)
        window.title("CPTS Manager  ·  CMCLauncher 插件信任管理")
        window.geometry("1010x690")
        window.minsize(880, 610)
        window.report_callback_exception = lambda _, e, tb: messagebox.showerror("操作未完成", str(e))
        style = ttk.Style()
        style.configure("Treeview", rowheight=30)
        style.configure("Title.TLabel", font=("Microsoft YaHei UI", 17, "bold"))
        frame = ttk.Frame(window, padding=20)
        frame.pack(fill="both", expand=True)
        title = ttk.Frame(frame)
        title.pack(fill="x")
        ttk.Label(title, text="插件信任管理", style="Title.TLabel").pack(side="left")
        for label, action in [("离线签署…", self.sign), ("核验策略", self.check),
                              ("保存草稿", self.store), ("创建离线根密钥…", self.init_root)]:
            ttk.Button(title, text=label, command=action).pack(side="right", padx=3)
        self.status = tk.StringVar()
        ttk.Label(frame, textvariable=self.status, foreground="#166795").pack(anchor="w", pady=(14, 6))
        self.pin = tk.StringVar()
        ttk.Entry(frame, textvariable=self.pin, state="readonly").pack(fill="x")
        line = ttk.Frame(frame)
        line.pack(fill="x", pady=12)
        self.epoch = tk.StringVar()
        self.expiry = tk.StringVar()
        for label, var in [("策略版本 epoch", self.epoch), ("到期日期 UTC 00:00", self.expiry)]:
            ttk.Label(line, text=label).pack(side="left")
            ttk.Entry(line, textvariable=var, width=15).pack(side="left", padx=(8, 20))
        ttk.Button(line, text="下一版本", command=self.increment).pack(side="left")
        ttk.Button(line, text="打开 trust 目录…", command=self.open_folder).pack(side="right")
        self.book = ttk.Notebook(frame)
        self.book.pack(fill="both", expand=True)
        self.tables = []
        for i, (name, cols, action) in enumerate([
                ("公钥", ["密钥 ID", "用途", "SHA-256 指纹"], self.add_key),
                ("发布者授权", ["插件 ID", "发布者", "等级", "允许的密钥"], self.authorize),
                ("取消认证", ["类型", "密钥 ID / 发布者名称 / 插件 ID 或 ID@版本"], self.revoke)]):
            panel = ttk.Frame(self.book, padding=10)
            self.book.add(panel, text="  " + name + "  ")
            actions = ttk.Frame(panel)
            actions.pack(fill="x", pady=(0, 10))
            ttk.Button(actions, text=["登记公钥…", "添加或编辑授权…", "新增撤销…"][i],
                       command=action).pack(side="left")
            if i < 2:
                ttk.Button(actions, text="撤销所选" + ("密钥" if not i else "插件"),
                           command=lambda tab=i: self.revoke(tab)).pack(side="left", padx=8)
            ttk.Button(actions, text="移除所选记录", command=lambda tab=i: self.remove(tab)).pack(side="right")
            tree = ttk.Treeview(panel, columns=cols, show="headings", selectmode="browse")
            scroll = ttk.Scrollbar(panel, command=tree.yview)
            tree.configure(yscrollcommand=scroll.set)
            horizontal = ttk.Scrollbar(panel, orient="horizontal", command=tree.xview)
            tree.configure(xscrollcommand=horizontal.set)
            horizontal.pack(side="bottom", fill="x")
            scroll.pack(side="right", fill="y")
            tree.pack(fill="both", expand=True)
            for n, col in enumerate(cols):
                tree.heading(col, text=col)
                tree.column(col, width=165 if n < len(cols)-1 else (560 if not i else 370), minwidth=90)
            self.tables.append(tree)
        ttk.Label(frame, text="保存草稿不会生效。请在断网设备核对策略并签署，仅传回 trust 目录的公开文件。").pack(
            anchor="w", pady=(12, 0))
        self.reset()
        for var in (self.epoch, self.expiry):
            var.trace_add("write", self.date_changed)
        window.protocol("WM_DELETE_WINDOW", self.close)

    def date_changed(self, *_):
        self.dirty = True
        self.status.set("有未保存的更改")

    def reset(self):
        keys = self.data["keys"]
        self.epoch.set(str(max(keys["epoch"], 1)))
        expiry = (datetime.fromtimestamp(keys["expires"], timezone.utc) if keys["expires"]
                  else datetime.now(timezone.utc) + timedelta(days=90))
        self.expiry.set(expiry.strftime("%Y-%m-%d"))
        self.dirty = False
        self.pin.set("未初始化 · 请在离线设备上创建根密钥，或导入含 root.pub 的 trust 目录")
        if self.anchor.exists():
            self.pin.set("Root SHA-256   " + fingerprint(self.anchor.read_text("ascii").strip()))
        self.refresh("本地草稿 · " + str(self.folder))

    def close(self):
        if not self.dirty or messagebox.askyesno("退出", "放弃未保存的改动？"):
            self.window.destroy()

    def open_folder(self):
        if self.dirty and not messagebox.askyesno("切换目录", "放弃未保存的改动？"):
            return
        name = filedialog.askdirectory(title="选择包含三份公开列表的 trust 目录")
        if name:
            self.data = drafts(Path(name))
            self.folder = Path(name)
            self.anchor = self.folder / "root.pub"
            self.reset()

    def refresh(self, status="有未保存的更改"):
        self.status.set(status)
        for tree in self.tables:
            tree.delete(*tree.get_children())
        for kid, value in self.data["keys"]["public"].items():
            role = "Registry" if kid.startswith("registry-") else "插件签名"
            self.tables[0].insert("", "end", values=(kid, role, fingerprint(value)))
        for pid, item in self.data["publishers"]["plugins"].items():
            self.tables[1].insert("", "end", values=(pid, item["name"], item["tier"], ", ".join(item["keys"])))
        for kind in ("keys", "publishers", "plugins"):
            for value in self.data["revocations"][kind]:
                self.tables[2].insert("", "end", values=(kind, value))

    def changed(self):
        self.dirty = True
        self.refresh()

    def increment(self):
        self.epoch.set(str(int(self.epoch.get()) + 1))
        self.changed()

    def form(self, title, fields, submit):
        panel = tk.Toplevel(self.window)
        panel.title(title)
        panel.transient(self.window)
        panel.grab_set()
        fields_ui = []
        for title, default, choices in fields:
            ttk.Label(panel, text=title).pack(anchor="w", padx=18, pady=(12, 3))
            box = (ttk.Combobox(panel, values=choices, width=65, state="readonly")
                   if choices else ttk.Entry(panel, width=68))
            if choices:
                box.set(default)
            else:
                box.insert(0, default)
            box.pack(fill="x", padx=18)
            fields_ui.append(box)

        def apply():
            values = [widget.get().strip() for widget in fields_ui]
            try:
                require(all(values), "请填写所有字段")
                submit(*values)
            except Exception as exc:
                messagebox.showerror("无法保存", str(exc), parent=panel)
                return
            panel.destroy()
            self.changed()
        ttk.Button(panel, text="应用到草稿", command=apply).pack(pady=16)
        fields_ui[0].focus_set()

    def add_key(self):
        def add(kid, value):
            keys = self.data["keys"]["public"]
            require(ID.fullmatch(kid) and kid not in keys, "无效或重复的 ID，轮换时请使用新 ID")
            read_public(value)
            require(value not in keys.values(), "已登记此公钥")
            keys[kid] = value
        self.form("登记公钥", [("密钥 ID（市场密钥以 registry- 开头）", "", None),
                            ("SPKI Base64 公钥，禁止粘贴私钥", "", None)], add)

    def selection(self, i):
        tree = self.tables[i]
        return [str(tree.set(tree.focus(), c)) for c in tree["columns"]] if tree.selection() else []

    def authorize(self):
        row = self.selection(1) or ["", "", "verified", ""]
        def put(pid, name, tier, ids):
            keys = [s.strip() for s in ids.split(",")]
            require(len(keys) == len(set(keys)), "密钥 ID 重复")
            require(ID.fullmatch(pid) and all(k in self.data["keys"]["public"] and
                    not k.startswith("registry-") for k in keys), "请先登记有效的发布者密钥并确认插件 ID")
            records = self.data["publishers"]["plugins"]
            if pid in records:
                require(messagebox.askyesno("更新授权", f"将 {pid} 的授权更新为 {name} ({tier})？"), "保留原有授权")
            records[pid] = dict(name=name, tier=tier, keys=keys)
        self.form("发布者授权", [("插件 ID（同 ID 将更新原记录）", row[0], None),
                 ("发布者名称", row[1], None), ("身份等级", row[2], TIERS),
                 ("密钥 ID，轮换期间用英文逗号分隔", row[3], None)], put)

    def revoke(self, tab=None):
        def add(kind, value):
            entries = self.data["revocations"][kind]
            require(value not in entries, "已在取消认证")
            entries.append(value)
        if tab is not None:
            row = self.selection(tab)
            require(row, "请先选择记录")
            if messagebox.askyesno("撤销", "撤销 " + row[0] + "？"):
                add(["keys", "plugins"][tab], row[0])
                self.changed()
        else:
            self.form("取消认证（不影响加载）", [("撤销类型", "plugins", ("plugins", "keys", "publishers")),
                      ("精确填写插件 ID、ID@版本、密钥 ID 或发布者名称", "", None)], add)

    def remove(self, i):
        row = self.selection(i)
        require(row, "请先选择记录")
        if messagebox.askyesno("确认", "移除记录 " + " · ".join(row[:2]) + "？移除撤销记录可能恢复信任。"):
            if i == 2:
                self.data["revocations"][row[0]].remove(row[1])
            else:
                del (self.data["keys"]["public"] if i == 0 else self.data["publishers"]["plugins"])[row[0]]
            self.changed()

    def sync(self):
        expiry = datetime.strptime(self.expiry.get(), "%Y-%m-%d").replace(tzinfo=timezone.utc)
        self.data["keys"]["expires"] = int(expiry.timestamp())
        for item in self.data.values():
            item["epoch"] = int(self.epoch.get())

    def store(self):
        self.sync()
        save(self.folder, self.data)
        self.dirty = False
        self.status.set("草稿已保存 · 尚未签署")

    def init_root(self):
        require(not self.anchor.exists() and not (self.folder / "policy.signed.json").exists(), "已有根公钥或签名策略，禁止覆盖")
        if not messagebox.askyesno("离线操作", "请确认已断网，且私钥目标是仓库外的加密离线介质。继续？"):
            return
        name = filedialog.asksaveasfilename(title="私钥仅保存到离线介质", defaultextension=".pem")
        if not name:
            return
        require(not Path(name).resolve().is_relative_to(self.folder.resolve()), "不能保存至 trust 目录")
        pw = simpledialog.askstring("根私钥", "设置加密密码（至少 12 个字符）", show="*")
        if not pw:
            return
        require(pw == simpledialog.askstring("根私钥", "再次输入密码", show="*"), "密码不一致")
        anchor = new_root(Path(name), pw)
        atomic(self.anchor, anchor.encode("ascii"))
        self.pin.set("Root SHA-256   " + fingerprint(anchor))
        self.status.set("已生成加密私钥 · 仅分发 root.pub，请独立核对指纹")

    def check(self):
        verified_policy(self.folder, fingerprint(self.anchor.read_text("ascii").strip()))
        require(drafts(self.folder) == self.data and not self.dirty, "请先保存更改")
        self.status.set("本地策略签名有效 · 请与启动器独立核对上方根指纹")

    def sign(self):
        self.sync()
        anchor = self.anchor.read_text("ascii").strip()
        validate(self.data, anchor)
        dialog = tk.Toplevel(self.window)
        dialog.title("离线签署 · 检查全部授权、指纹和撤销条目")
        dialog.transient(self.window)
        dialog.grab_set()
        view = tk.Text(dialog, width=100, height=28, wrap="word")
        view.pack(padx=14, pady=12)
        summary = json.loads(json.dumps(self.data))
        summary["keys"]["public"] = {k: fingerprint(v) for k, v in summary["keys"]["public"].items()}
        view.insert("1.0", self.pin.get() + "\n" + json.dumps(summary, ensure_ascii=False, indent=2))
        view.configure(state="disabled")

        def confirm():
            name = filedialog.askopenfilename(parent=dialog, title="选择离线加密根私钥")
            if not name:
                return
            pw = simpledialog.askstring("签署策略", "根私钥密码", show="*", parent=dialog)
            if not pw:
                return
            key = pem.load_pem_private_key(Path(name).read_bytes(), pw.encode())
            sign_policy(self.folder, self.data, key)
            self.dirty = False
            self.check()
            dialog.destroy()
        ttk.Button(dialog, text="已断网并核对，选择根私钥签署", command=confirm).pack(pady=10)


if __name__ == "__main__":
    app = tk.Tk()
    Manager(app)
    app.mainloop()
