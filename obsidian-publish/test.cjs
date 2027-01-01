// Run with node --test obsidian-publish/test.cjs. Never invokes Git or a real vault.
const test = require("node:test");
const assert = require("node:assert/strict");
const fs = require("node:fs");
const vm = require("node:vm");

async function fixture(platform = "darwin") {
  const calls = [], messages = [], commands = [], events = {};
  const state = { rows: [], trash: 0, metadata: { publish: true }, timers: [] };
  class TFile {}
  const file = Object.assign(new TFile(), { name: "My α.md", path: "Blogs/My α.md",
    basename: "My α", extension: "md" });
  const row = { name: file.name, local: file.name, title: "Circuit", status: "Matches published copy" };
  class Notice {
    constructor(message) { messages.push(message); }
    hide() {}
  }
  const host = { TFile, Notice, Plugin: class {}, Modal: class {}, PluginSettingTab: class {} };
  const child = { execFile(cmd, args, opts, cb) {
    calls.push([cmd, ...args]);
    if (args.includes("--inventory"))
      return cb(null, { stdout: JSON.stringify({ rows: state.rows, base: "HEAD" }) });
    if (state.fail) return cb(Object.assign(Error(), { stderr: "Push unconfirmed" }));
    if (state.edit) state.text = "new changes";
    cb(null, { stdout: "Pushed demo. Deployment pending verification." });
  } };
  const mod = {};
  vm.runInNewContext(fs.readFileSync(__dirname + "/main.js", "utf8"), {
    module: mod, process: { platform, env: {} },
    require: id => id === "obsidian" ? host : id === "child_process" ? child : require(id),
    setTimeout: fn => state.timers.push(fn),
    clearTimeout: id => { if (id) state.timers[id - 1] = null; },
    document: { createDocumentFragment: () => ({ append() {} }), createElement: () => ({}) }
  });
  const plugin = new mod.exports();
  const on = (event, fn) => { events[event] = fn; };
  Object.assign(plugin, {
    app: {
      workspace: { on, onLayoutReady: fn => fn(), getLeavesOfType: () => [] },
      metadataCache: { getFileCache: () => ({ frontmatter: { title: "Private title" } }) },
      vault: {
        on, read: async () => state.text || "initial",
        getAbstractFileByPath: path => path === "Blogs" ? {} :
          !state.gone && path === file.path ? file : null,
        trash: async (target, system) => {
          assert.equal(target, file);
          assert.equal(system, false);
          state.trash++;
        }
      },
      fileManager: { processFrontMatter: async (_, fn) => fn(state.metadata) }
    },
    loadData: async () => ({ repo: "/repo with spaces", distro: "Ubuntu" }),
    saveData: async () => {}, addSettingTab() {}, addRibbonIcon() {},
    addCommand(c) { commands.push(c.id); }, registerEvent() {}, register() {},
    ask: async (title, details) => { state.dialog = [title, ...details]; return state.confirm; }
  });
  await plugin.onload();
  await new Promise(resolve => setImmediate(resolve));
  calls.length = 0;
  return { plugin, state, row, file, calls, messages, commands, events };
}

test("published deletion requests confirmation and uses local trash only after push", async () => {
  const { plugin, state, row, file, calls } = await fixture();
  state.rows = [row];
  await plugin.act("delete", file);
  assert.equal(state.trash, 0);
  assert.equal(calls.length, 1);
  assert.ok(state.dialog.includes("Circuit") && state.dialog.includes(file.name));
  assert.ok(state.dialog.some(line => line.includes("/My%20%CE%B1/")));
  state.confirm = true;
  await plugin.act("delete", file);
  assert.ok(calls.at(-1).includes("--unpublish"));
  assert.equal(state.trash, 1);
});

test("draft deletion is local only", async () => {
  const { plugin, state, file, calls } = await fixture();
  state.confirm = true;
  await plugin.act("delete", file);
  assert.equal(state.trash, 1);
  assert.ok(calls.every(c => c.includes("--inventory")));
});

test("rejection retains file and flag, concurrent edit after push is preserved", async () => {
  const { plugin, state, file, row, messages } = await fixture();
  state.rows = [row];
  state.confirm = state.fail = true;
  await plugin.act("delete", file);
  await plugin.act("unpublish", file);
  assert.equal(state.metadata.publish, true);
  assert.match(messages.at(-1), /Push unconfirmed/);
  state.fail = false;
  state.edit = true;
  await plugin.act("delete", file);
  assert.equal(state.trash, 0);
  assert.match(messages.at(-1), /Local step incomplete/);
});

test("unpublish changes eligibility only after success", async () => {
  const { plugin, state, row, file } = await fixture();
  state.rows = [row];
  state.confirm = true;
  await plugin.act("unpublish", file);
  assert.equal(state.metadata.publish, false);
  assert.equal(state.trash, 0);
});

test("Windows runs WSL directly and simultaneous clicks are suppressed", async () => {
  const { plugin, calls, file, commands } = await fixture("win32");
  await Promise.all([plugin.act("publish-current", file), plugin.act("publish-current", file)]);
  assert.equal(calls.length, 2);
  assert.deepEqual(calls[1].slice(0, 6), ["wsl.exe", "--distribution", "Ubuntu", "--cd", "/repo with spaces", "--exec"]);
  assert.equal(calls[1].at(-1), file.name);
  assert.ok(commands.includes("manage") && commands.includes("restore"));
});

test("rename binds existing URL, moves outside Blogs are excluded", async () => {
  const { plugin, row, file, events, calls } = await fixture("linux");
  plugin.rows = [row];
  const old = file.path;
  file.name = "Renamed.md";
  file.path = "Blogs/" + file.name;
  await events.rename(file, old);
  assert.equal(plugin.options.aliases[row.name], "Renamed.md");
  file.path = "Research/" + file.name;
  await plugin.act("publish-current", file);
  assert.equal(calls.length, 0);
});

test("single disappearance offers review only, bursts and reappearance are suppressed", async () => {
  const { plugin, state, file, row, events, calls, messages } = await fixture();
  plugin.rows = [row];
  state.rows = [{ ...row, status: "Missing local copy" }];
  state.gone = true;
  events.delete(file);
  await state.timers[0]();
  assert.equal(messages.length, 1);
  assert.ok(calls.every(c => c.includes("--inventory")));
  events.delete(file);
  assert.equal(state.timers.length, 1);
  plugin.lastRemoval = 0;
  events.delete(file);
  events.create(file);
  assert.equal(state.timers.at(-1), null);
});

test("offline rename requires an explicit choice and can reuse the old slug", async () => {
  const { plugin, state, file, row, calls } = await fixture();
  state.rows = [{ ...row, name: "old.md", local: "old.md", status: "Missing local copy" }];
  await plugin.act("publish-current", file);
  assert.equal(calls.length, 1);
  state.confirm = "old.md";
  await plugin.act("publish-current", file);
  assert.ok(calls.at(-1).includes("old.md"));
  assert.equal(plugin.options.aliases["old.md"], file.name);
});

test("manager restores missing public copy and rejects a stale deletion request", async () => {
  const { plugin, state, file, row, messages, calls } = await fixture();
  state.gone = true;
  state.rows = [{ ...row, status: "Missing local copy" }];
  const requested = (await plugin.inventory()).rows[0];
  await plugin.act("restore", null, requested);
  assert.ok(calls.at(-1).includes("--restore"));
  assert.equal(calls.at(-1).at(-1), file.name);
  await plugin.act("delete", null, { ...requested, base: "stale" });
  assert.match(messages.at(-1), /mismatch/);
  assert.equal(state.trash, 0);
});

test("status distinguishes draft and modified article without exporting", async () => {
  const { plugin, state, file, row, messages, calls } = await fixture();
  await plugin.act("status", file);
  assert.match(messages.at(-1), /Draft/);
  state.rows = [{ ...row, status: "Modified since publication" }];
  await plugin.act("status", file);
  assert.match(messages.at(-1), /Modified/);
  assert.ok(calls.every(c => c.includes("--inventory")));
});
