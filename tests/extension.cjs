/* Optional development tests with Playwright. All publisher responses are synthetic and intercepted locally. */
const fs = require("node:fs"),
  path = require("node:path"),
  vm = require("node:vm");
const assert = require("node:assert/strict");
const { chromium } = require("playwright-core");
const base = path.resolve(__dirname, "../extension/chrome");
const source = (file) => fs.readFileSync(path.join(base, file), "utf8");
const manifest = JSON.parse(source("manifest.json"));
const origin = "https://www.sciencedirect.com";
assert.deepEqual(manifest.permissions, ["nativeMessaging"]);
assert.deepEqual(manifest.content_scripts[0].matches, [origin + "/*"]);
assert.equal(manifest.incognito, "not_allowed");
assert.equal(manifest.content_scripts[0].all_frames, false);
assert.ok(!manifest.host_permissions && !manifest.externally_connectable && !manifest.optional_permissions);
let listener,
  calls = 0;
const runtime = {
  id: "example",
  onMessage: { addListener: (f) => (listener = f) },
  sendNativeMessage: (host, msg, done) => {
    assert.equal(host, "org.qian.literature.public");
    calls++;
    done({ ok: true });
  },
};
vm.runInNewContext(source("worker.js"), {
  URL,
  chrome: { runtime, action: { setTitle: async () => {}, setBadgeText: async () => {} } },
});
const active = { id: runtime.id, frameId: 0, tab: { id: 1 }, url: origin + "/" };
for (const diff of [
  { frameId: 2 },
  { id: "other" },
  { tab: { id: 1, incognito: true } },
  { url: origin + ".invalid/" },
  { url: "http://www.sciencedirect.com/" },
]) {
  assert.equal(
    listener({ op: "config" }, { ...active, ...diff }, () => {}),
    false,
  );
}
assert.equal(
  listener({ op: "other" }, active, () => {}),
  false,
);
assert.equal(calls, 0);
assert.equal(
  listener({ op: "config" }, active, (r) => assert.ok(r.ok)),
  true,
);
assert.equal(calls, 1);

(async () => {
  const browser = await chromium.launch({
    executablePath: process.env.BROWSER_BIN || "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    args: ["--disable-background-networking", "--no-first-run"],
    headless: true,
  });
  try {
    const p = await browser.newPage({ serviceWorkers: "block" });
    const errors = [];
    p.on("pageerror", (e) => errors.push(e.message));
    const login = "<a>Sign in</a>",
      signed = '<button id="gh-user-profile-toggle">Sample Reader</button>';
    const inst =
      '<div id="gh-institution"><span>Access provided by</span><span>Example University</span></div>';
    const other = '<div id="gh-institution">Different University</div>';
    const prompt = "<button>Sign in through your institution</button>";
    const oa = '<span class="access-type">Open access</span>';
    const doi = '<a class="doi">https://doi.org/10.1016/J.EXAMPLE.01</a>';
    const body =
      '<div id="body"><section><p>One</p><p>Two</p></section><section><p>Three</p></section></div>';
    const preview = "<h2>Section snippets</h2><button>Purchase PDF</button>";
    const article =
      '<section class="AuthorGroups"><a>Example University</a></section><section class="abstract"><p>Example University</p></section>';
    await p.route("**/*", (route) =>
      route.fulfill({
        status: 200,
        contentType: "text/html",
        body: "<!doctype html><title>Test</title><body></body>",
      }),
    );
    await p.goto(origin + "/science/article/pii/EXAMPLE");
    await p.addScriptTag({ content: source("detect.js") });
    let n = 0;
    const probe = async (header, content, expected, options = {}) => {
      const data = await p.evaluate(
        ({ header, content, options, article }) => {
          document.title = options.title || "Test";
          document.body.innerHTML =
            "<header>" + header + "</header><main><article>" + article + content + "</article></main>";
          return qianDetect(options.aliases || ["Example University"]);
        },
        { header, content, options, article },
      );
      assert.deepEqual(data, {
        page: "normal",
        account: "unknown",
        institution: "unknown",
        article: "unknown",
        doi: "",
        oa: false,
        ...expected,
      });
      n++;
    };
    await probe(signed + inst, "", { account: "in", institution: "target" });
    const orgLogin = '<a href="/user/institution/login">Sign In</a>';
    const utility =
      '<nav aria-label="utilities"><button>Help</button><button>Test Reader</button>' + orgLogin + "</nav>";
    const named = '<a href="https://auth.elsevier.com/">Access through Example University</a>';
    await probe(signed + orgLogin, "", { account: "in", institution: "prompt" });
    await probe(utility, "", { account: "in", institution: "prompt" });
    await probe(orgLogin, "", { institution: "prompt" });
    await probe(utility, doi + named + preview, {
      account: "in",
      institution: "target_prompt",
      doi: "10.1016/j.example.01",
      article: "restricted",
    });
    await probe(
      utility,
      '<a href="https://doi.org/10.1016/j.example.01">Persistent link using digital object identifier</a>' +
        oa +
        body,
      { account: "in", institution: "prompt", doi: "10.1016/j.example.01", article: "body", oa: true },
    );
    await probe(login + inst, "", { account: "login", institution: "target" });
    await probe(login + other, "", { account: "login", institution: "other" });
    await probe(other, "", { institution: "recognized" }, { aliases: [] });
    await probe(signed + prompt, "", { account: "in", institution: "prompt" });
    await probe(prompt, "", { institution: "prompt" });
    await probe("<nav>Search</nav>", article, {});
    await probe("<form><span>Example University</span></form>" + login, "", { account: "login" });
    await probe("<button>Sign out</button>" + login + inst + other, "", {});
    await probe(
      login + "<div hidden>" + signed + inst + '</div><span style="opacity:0">Example University</span>',
      "",
      { account: "login" },
    );
    await probe(
      '<button aria-label="My profile">XX</button><img width="5" height="5" alt="Example University logo">',
      "",
      { account: "in", institution: "target" },
    );
    await probe(signed + inst, doi + body, { page: "verification" }, { title: "Just a moment..." });
    const paper = { doi: "10.1016/j.example.01" };
    const iconOnly =
      '<button>Help</button><button aria-label="Test Reader"><svg></svg></button><a aria-label="Sign In" href="/user/institution/login"><svg></svg></a>';
    await probe(iconOnly, doi + "<div><a>license</a><span>Open access</span></div>" + body, {
      ...paper,
      account: "in",
      institution: "prompt",
      article: "body",
      oa: true,
    });
    const toolbar =
      '<nav aria-label="utilities"><button><svg><title>Help</title></svg></button><button><svg><title>Search</title></svg></button><button><svg><title>Test Reader</title></svg></button><a href="/user/institution/login"><svg><title>Sign In</title></svg></a></nav>';
    await probe(toolbar, "", { account: "in", institution: "prompt" });
    const authenticated = toolbar.replace(
      /<a href.*?<\/a>/,
      '<button title="Example University"><svg><title>Example University Institutional Access</title></svg></button>',
    );
    const grant = "<span>Full text access</span>";
    const identified = { ...paper, account: "in", institution: "target" };
    await probe(authenticated, grant + doi + body, { ...identified, article: "full" });
    await probe(authenticated, grant + doi + oa + body, { ...identified, article: "body", oa: true });
    await probe(authenticated, grant + doi, { ...identified });
    await probe(authenticated, doi + preview, { ...identified, article: "restricted" });
    await probe(authenticated.replace("Test Reader", "Sign in"), grant + doi + body, {
      ...identified,
      account: "login",
      article: "full",
    });
    await probe(toolbar.replace("Test Reader", "Sign In"), "", { account: "login", institution: "prompt" });
    await probe(toolbar.replace("Test Reader", "Contact us"), "", { institution: "prompt" });
    await probe(
      toolbar.replace("<svg><title>Test Reader</title></svg>", "<svg aria-label='Test Reader'/>"),
      "",
      { account: "in", institution: "prompt" },
    );
    await probe(iconOnly.replace("Test Reader", "Sign in"), doi + preview, {
      ...paper,
      account: "login",
      institution: "prompt",
      article: "restricted",
    });
    await probe(login, doi + "<h2>Abstract</h2><p>Open access</p>" + body, {
      ...paper,
      account: "login",
      article: "body",
    });
    await probe(login, doi + "<div hidden>Open access</div>" + body, {
      ...paper,
      account: "login",
      article: "body",
    });
    await probe(login, doi + "<button>View PDF</button>", { ...paper, account: "login", article: "link" });
    await probe(login, doi + preview, { ...paper, account: "login", article: "restricted" });
    await probe(login, doi + oa + body, { ...paper, account: "login", article: "body", oa: true });
    await probe(inst, doi + body, { ...paper, institution: "target", article: "body" });
    await probe(inst, doi + body + preview, { ...paper, institution: "target" });
    await probe(signed, doi + "<div hidden>" + body + "</div>", { ...paper, account: "in" });
    await probe(login, '<section class="References">' + doi + "</section>" + body, { account: "login" });
    await probe(login, doi.replace("01", "01?param=1") + body, { account: "login" });
    await probe(login, doi + '<div class="snippet">' + body + "</div>", { ...paper, account: "login" });
    await p.evaluate(
      ({ signed, inst, doi, body }) => {
        document.body.innerHTML =
          "<header>" + signed + inst + "</header><article>" + doi + body + "</article>";
        window.messages = [];
        window.chrome.runtime = {
          sendMessage: async (msg) => {
            messages.push(msg);
            return msg.op === "config"
              ? { ok: true, revision: 4, document: 50, aliases: ["Example University"] }
              : { ok: true };
          },
        };
      },
      { signed, inst, doi, body },
    );
    await p.addScriptTag({ content: source("content.js") });
    await p.waitForFunction(() => messages.length === 2, null, { timeout: 4000 });
    const messages = () => p.evaluate(() => window.messages);
    assert.deepEqual((await messages())[1], {
      op: "observe",
      v: 1,
      revision: 4,
      document: 50,
      page: "normal",
      account: "in",
      institution: "target",
      article: "body",
      ...paper,
      oa: false,
    });
    await p.evaluate(() => {
      document.body.append(document.createElement("hr"));
      document.dispatchEvent(new Event("visibilitychange"));
    });
    await p.waitForTimeout(520);
    assert.equal((await messages()).length, 2);
    await p.evaluate(() => {
      document.querySelector("header").innerHTML = "<button>Sign in</button>";
    });
    await p.waitForFunction(() => messages.length === 3, null, { timeout: 3000 });
    assert.equal((await messages())[2].account, "login");
    await p.evaluate(() => {
      window.dispatchEvent(new Event("offline"));
      window.dispatchEvent(new Event("online"));
      document.querySelector("header").innerHTML = "<button>Sign out</button>";
    });
    await p.waitForTimeout(520);
    assert.equal((await messages()).length, 4);
    assert.deepEqual((await messages())[3], { v: 1, op: "network", revision: 4 });
    assert.deepEqual(errors, []);
    console.log(
      n +
        " synthetic UI cases, restricted manifest, sender, event deduplication and network transitions passed",
    );
  } finally {
    await browser.close();
  }
})().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
