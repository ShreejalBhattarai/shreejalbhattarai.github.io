const { Plugin, PluginSettingTab, Setting, Notice, MarkdownView, Modal, TFile } = require("obsidian");
const { execFile } = require("child_process");
const { promisify } = require("util");
const { createHash } = require("crypto");
const { homedir } = require("os");
const run = promisify(execFile);

const actions = [
  ["publish-current", "Publish or update article", "send"],
  ["unpublish", "Unpublish article", "cloud-off"],
  ["delete", "Delete article", "trash-2"],
  ["status", "Check publishing status", "info"]
];
const url = name => "https://shreejalbhattarai.github.io/blog/" +
  encodeURIComponent(name.slice(0, -3)) + "/";
const hash = text => createHash("sha256").update(text.replace(/\r\n/g, "\n")).digest("hex");
const normalized = name => name.normalize("NFC");
const missing = row => row.status === "Missing local copy";

module.exports = class Publisher extends Plugin {
  async onload() {
    this.options = {
      repo: process.platform === "win32" ? "" : homedir() + "/Documents/shreejalbhattarai.github.io",
      folder: "Blogs", distro: "", aliases: {},
      ...await this.loadData()
    };
    this.rows = [];
    this.addSettingTab(new Preferences(this.app, this));
    this.addRibbonIcon("send", "Publish or update article", () => this.act("publish-current"));
    this.addRibbonIcon("library", "Manage published articles", () => this.manage());
    for (const [id, name] of actions)
      this.addCommand({ id, name, callback: () => this.act(id) });
    this.addCommand({ id: "manage", name: "Manage published articles", callback: () => this.manage() });
    this.addCommand({ id: "restore", name: "Restore missing article", callback: () => this.manage(true) });
    this.registerEvent(this.app.workspace.on("file-menu", (menu, file) => {
      if (!this.allowed(file)) return;
      for (const [id, label, icon] of actions)
        menu.addItem(item => item.setTitle(label).setIcon(icon).onClick(() => this.act(id, file)));
    }));
    this.app.workspace.onLayoutReady(() => {
      this.registerEvent(this.app.vault.on("rename", (file, old) => this.renamed(file, old)));
      this.registerEvent(this.app.vault.on("delete", file => this.disappeared(file)));
      this.registerEvent(this.app.vault.on("create", file => {
        if (this.allowed(file)) clearTimeout(this.timer);
      }));
      this.inventory().catch(() => {}); // Settings may still need a repository path.
    });
    this.register(() => clearTimeout(this.timer));
  }

  allowed(file) {
    return file instanceof TFile && file.extension === "md" &&
      ["Blogs", "blog"].includes(this.options.folder) &&
      file.path === this.options.folder + "/" + file.name;
  }

  local(name) {
    if (!name || /[\\/]/.test(name)) return null;
    const file = this.app.vault.getAbstractFileByPath(this.options.folder + "/" + name);
    return this.allowed(file) ? file : null;
  }

  async call(...args) {
    const { repo, distro } = this.options;
    if (!repo.startsWith("/") || !["Blogs", "blog"].includes(this.options.folder))
      throw Error("Set the absolute Unix repository path and Blogs (or blog) folder in settings.");
    args.unshift(repo + "/.venv/bin/python", repo + "/publish.py");
    if (process.platform === "win32")
      args.unshift("wsl.exe", ...(distro ? ["--distribution", distro] : []), "--cd", repo, "--exec");
    try {
      const { stdout } = await run(args.shift(), args, {
        windowsHide: true,
        env: { ...process.env, PATH: process.platform === "win32" ? process.env.PATH :
          "/opt/homebrew/bin:/usr/local/bin:" + process.env.PATH }
      });
      return stdout.trim().split("\n").pop();
    } catch (error) {
      throw Error(error.stderr?.trim().split("\n").pop() || "Check repository, WSL and .venv settings.");
    }
  }

  async inventory(file, digest) {
    const args = file ? ["--digest", digest, "--", file.name] : [];
    const result = JSON.parse(await this.call("--inventory", "--aliases",
      JSON.stringify(this.options.aliases), ...args));
    for (const row of result.rows) row.base = result.base;
    this.rows = result.rows;
    return result;
  }

  async renamed(file, old) {
    clearTimeout(this.timer);
    const row = this.rows.find(r => this.options.folder + "/" + r.local === normalized(old));
    if (!row || !this.allowed(file)) return;
    const local = normalized(file.name);
    if (this.rows.some(r => r !== row && (r.local === local || r.name === local))) {
      this.options.aliases[row.name] = local;
      row.local = local;
      await this.saveData(this.options);
      new Notice("Published name conflict. Rename the note before publishing.");
      return;
    }
    this.options.aliases[row.name] = local;
    row.local = local;
    await this.saveData(this.options);
  }

  disappeared(file) {
    // Vault events have no reliable intent flag. Offer review only after a quiet interval.
    clearTimeout(this.timer);
    const now = Date.now();
    const burst = now - this.lastRemoval < 4000;
    this.lastRemoval = now;
    if (burst || this.busy || !this.allowed(file)) return;
    const row = this.rows.find(r => r.local === normalized(file.name));
    if (!row) return;
    this.timer = setTimeout(async () => {
      try {
        if (this.busy || this.local(row.local) ||
            !this.app.vault.getAbstractFileByPath(this.options.folder)) return;
        const { rows } = await this.inventory();
        if (!rows.some(r => r.name === row.name && missing(r))) return;
        const fragment = document.createDocumentFragment();
        fragment.append("Local copy missing. The published article was left alone. ");
        const review = document.createElement("button");
        review.textContent = "Review for restoration or unpublishing";
        review.onclick = () => this.manage();
        fragment.append(review);
        new Notice(fragment, 20000);
      } catch { /* Disconnected folders are never removal requests. */ }
    }, 4000);
  }

  async task(message, fn) {
    if (this.busy) return new Notice("Blog operation in progress");
    this.busy = true;
    const progress = new Notice(message, 0);
    try {
      await fn();
    } catch (error) {
      new Notice("Blog operation failed. " + error.message, 15000);
    } finally {
      progress.hide();
      this.busy = false;
    }
  }

  manage(onlyMissing = false) {
    return this.task("Checking local publication records…", async () => {
      const { rows } = await this.inventory();
      new Manager(this, onlyMissing ? rows.filter(missing) : rows).open();
    });
  }

  async saved(file) {
    if (!this.allowed(file)) throw Error("Choose a Markdown file directly in the blog folder.");
    const views = this.app.workspace.getLeavesOfType("markdown").map(leaf => leaf.view)
      .filter(view => view instanceof MarkdownView && view.file === file);
    for (const view of views) await view.save();
    const text = await this.app.vault.read(file);
    if (views.some(view => view.file !== file || hash(view.editor.getValue()) !== hash(text)))
      throw Error("Editor and saved note differ. Save and retry.");
    return hash(text);
  }

  ask(title, lines, choices) {
    return new Promise(resolve => new Decision(this.app, title, lines, choices, resolve).open());
  }

  act(id, selected, requested) {
    return this.task(id === "publish-current" ? "Publishing checks…" : "Checking article…", async () => {
      const file = requested ? this.local(requested.local) :
        selected || this.app.workspace.getActiveViewOfType(MarkdownView)?.file;
      if (!file && !requested) throw Error("Open a blog note first.");
      const digest = file && await this.saved(file);
      const { rows, base } = await this.inventory(file, digest);
      let raw = normalized(file?.name || requested.local);
      const matches = rows.filter(r => r.local === raw || r.name === raw);
      let row = matches[0];
      if (matches.length > 1 || (row && row.local !== raw) ||
          (requested && (requested.base !== base || requested.name !== row?.name || requested.status !== row.status)) ||
          (row && missing(row) === Boolean(file)))
        throw Error("Catalog or vault mismatch. Check the note name, refresh and retry.");
      const aliases = this.options.aliases;
      let name = row?.name || Object.keys(aliases).find(key => aliases[key] === raw) || raw;
      const title = row?.title || this.app.metadataCache.getFileCache(file)?.frontmatter?.title || file.basename;
      const args = ["--base", base];
      if (digest) args.push("--digest", digest);
      const unchanged = async () => {
        if (file && (this.local(raw) !== file || await this.saved(file) !== digest))
          throw Error("The local note changed. It was retained.");
        if (!file && this.local(raw)) throw Error("A note appeared. Refresh and retry.");
      };

      if (id === "status") {
        new Notice(row ? row.status + " · " + url(name) + " · Deployment not checked." :
          "Draft. No matching publication in this checkout.", 10000);
        return;
      }
      if (id === "restore") {
        if (file || !row) throw Error("Restore only works for a missing copy.");
        new Notice(await this.call("--restore", ...args, "--target", name, "--", raw), 10000);
        return;
      }
      if (id === "publish-current") {
        if (!file) throw Error("Restore the local copy first.");
        const candidates = rows.filter(missing);
        if (!row && candidates.length) {
          const chosen = await this.ask("New article or renamed note?",
            [raw, "Choose an existing missing article to keep its URL, or explicitly create a new URL."],
            [...candidates.map(r => ["Update " + url(r.name), r.name]), ["Create " + url(name), name]]);
          if (!chosen) return;
          name = chosen;
        }
        await unchanged();
        const result = await this.call(...args, "--target", name, "--", raw);
        new Notice(result, 10000);
        aliases[name] = raw;
        await this.saveData(this.options);
        this.rows = rows.filter(r => r.name !== name).concat({ name, local: raw });
        return;
      }

      if (!["delete", "unpublish"].includes(id)) throw Error("Unknown blog command.");
      const deleting = id === "delete";
      if (!deleting && !row) throw Error("Draft only. No published article to withdraw.");
      const label = deleting ? "Delete article" : "Unpublish article";
      const details = [String(title), raw, row ? url(name) : "Draft only. No Git or website changes.",
        ...(row ? ["Remove the public article and public attachments used only by it. Git history remains."] : []),
        !file ? "No local note to change." : deleting ?
          "Move the local Markdown note to Obsidian trash, including unpublished edits." :
          "Keep the local note and set publish to false.",
        "All local attachments will be kept."];
      if (!await this.ask(label, details, [[label, true]])) return;
      await unchanged();
      let result = "";
      if (row) {
        result = await this.call("--unpublish", ...args, "--target", name, "--", raw);
        this.rows = rows.filter(r => r.name !== name);
        new Notice(result, 10000);
      }
      if (file) {
        try {
          await unchanged();
          if (deleting) await this.app.vault.trash(file, false);
          else await this.app.fileManager.processFrontMatter(file, data => { data.publish = false; });
        } catch (error) {
          throw Error((result ? "Remote removal pushed. Local step incomplete. " : "") + error.message);
        }
      }
      if (deleting) {
        delete aliases[name];
        await this.saveData(this.options);
      }
      new Notice(!file ? "No local files changed." : deleting ?
        "Note moved to Obsidian trash. Attachments kept." : "Local draft retained with publish disabled.");
    });
  }
};

class Decision extends Modal {
  constructor(app, title, lines, choices, resolve) {
    super(app);
    this.setTitle(title);
    this.resolve = resolve;
    for (const text of lines) this.contentEl.createEl("p", { text });
    new Setting(this.contentEl).addButton(b => b.setButtonText("Cancel").onClick(() => this.close()));
    for (const [label, value] of choices)
      new Setting(this.contentEl).addButton(b => b.setButtonText(label).setWarning().onClick(() => {
        this.resolve(value);
        this.close();
      }));
  }
  onClose() { this.resolve(null); }
}

class Manager extends Modal {
  constructor(plugin, rows) {
    super(plugin.app);
    this.plugin = plugin;
    this.rows = rows;
  }

  onOpen() {
    this.setTitle("Manage published articles");
    this.contentEl.createEl("p", { text: "Local Git catalog. Check GitHub Actions for deployment status." });
    const search = this.contentEl.createEl("input", { type: "search", placeholder: "Search titles and filenames" });
    const list = this.contentEl.createDiv();
    const render = () => {
      list.empty();
      const filtered = this.rows.filter(r => [r.title, r.name, r.local].join(" ")
        .toLowerCase().includes(search.value.toLowerCase()));
      if (!filtered.length) list.createEl("p", { text: "No matching articles." });
      for (const row of filtered) {
        const file = this.plugin.local(row.local);
        const buttons = new Setting(list).setName(row.title).setDesc(row.local + " · " + row.status);
        const add = (icon, label, callback) => buttons.addExtraButton(b =>
          b.setIcon(icon).setTooltip(label).onClick(() => { this.close(); callback(); }));
        add("external-link", "Open website", () => window.open(url(row.name), "_blank", "noopener"));
        if (file) add("file-text", "Open local note", () => this.app.workspace.getLeaf().openFile(file));
        if (missing(row)) add("download", "Restore missing copy", () => this.plugin.act("restore", null, row));
        for (const [id, label, icon] of actions)
          if (id !== "status" && (file || id !== "publish-current"))
            add(icon, label, () => this.plugin.act(id, null, row));
      }
    };
    search.oninput = render;
    render();
    search.focus();
  }
}

class Preferences extends PluginSettingTab {
  constructor(app, plugin) {
    super(app, plugin);
    this.publisher = plugin;
  }

  display() {
    this.containerEl.empty();
    for (const [key, name] of Object.entries({
      repo: "Absolute repository path (Unix or WSL)",
      folder: "Vault folder (Blogs or blog)",
      distro: "WSL distribution (blank for default)"
    })) {
      new Setting(this.containerEl).setName(name).addText(input =>
        input.setValue(this.publisher.options[key]).onChange(async value => {
          this.publisher.options[key] = value;
          await this.publisher.saveData(this.publisher.options);
        }));
    }
  }
}
