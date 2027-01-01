const { Plugin, PluginSettingTab, Setting, Notice, MarkdownView } = require("obsidian");
const { execFile } = require("child_process");
const { promisify } = require("util");
const { createHash } = require("crypto");
const { homedir } = require("os");
const run = promisify(execFile);

module.exports = class Publisher extends Plugin {
  async onload() {
    this.options = {
      repo: process.platform === "win32" ? "" : homedir() + "/Documents/shreejalbhattarai.github.io",
      folder: "Blogs",
      distro: "",
      ...await this.loadData()
    };
    this.addSettingTab(new Preferences(this.app, this));
    this.addRibbonIcon("send", "Publish Blog", () => this.publish());
    this.addCommand({ id: "publish-current", name: "Publish current article", callback: () => this.publish() });
  }

  async publish() {
    if (this.busy) return new Notice("Publishing in progress");
    const view = this.app.workspace.getActiveViewOfType(MarkdownView);
    const file = view?.file;
    const { repo, folder, distro } = this.options;
    if (!file || file.parent.path !== folder || file.extension !== "md")
      return new Notice("Open a Markdown article directly inside " + folder);
    if (!repo.startsWith("/")) return new Notice("Set an absolute Unix repository path in Publish Blog settings");
    this.busy = true;
    const progress = new Notice("Checking article, Git and website…", 0);
    try {
      await view.save();
      if (view.file !== file) throw new Error("Active note changed");
      const digest = createHash("sha256").update(view.editor.getValue().replace(/\r\n/g, "\n")).digest("hex");
      const args = [repo + "/.venv/bin/python", repo + "/publish.py", "--digest", digest, "--", file.name];
      if (process.platform === "win32")
        args.unshift("wsl.exe", ...(distro ? ["--distribution", distro] : []), "--cd", repo, "--exec");
      const { stdout } = await run(args.shift(), args, {
        windowsHide: true,
        env: { ...process.env, PATH: process.platform === "win32" ? process.env.PATH :
          "/opt/homebrew/bin:/usr/local/bin:" + process.env.PATH }
      });
      new Notice(stdout.trim().split("\n").pop(), 10000);
    } catch (error) {
      new Notice(error.stderr?.trim().split("\n").pop() || "Check repository, WSL and .venv settings. " +
        (error.code || "Could not save or start publisher"), 15000);
    } finally {
      progress.hide();
      this.busy = false;
    }
  }
};

class Preferences extends PluginSettingTab {
  constructor(app, plugin) {
    super(app, plugin);
    this.publisher = plugin;
  }

  display() {
    this.containerEl.empty();
    for (const [key, name] of Object.entries({
      repo: "Absolute repository path (Unix or WSL)",
      folder: "Vault folder",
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
