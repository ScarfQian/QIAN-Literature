"use strict";
// Runs in the extension's isolated world. Only inspect visible publisher UI and article structure.
function qianDetect(aliases) {
  const squash = (s) => (s || "").normalize("NFKC").toLowerCase().replace(/\s+/g, " ").trim();
  const visible = (el) =>
    el.getClientRects().length > 0 &&
    !el.closest('[hidden],[aria-hidden="true"],[inert]') &&
    el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true });
  const find = (root, selectors) => [...root.querySelectorAll(selectors)].filter(visible);
  const label = (el) => squash(el.innerText || el.getAttribute("alt") || el.getAttribute("aria-label"));
  const result = {
    page: "normal",
    account: "unknown",
    institution: "unknown",
    article: "unknown",
    doi: "",
    oa: false,
  };
  if (
    /^just a moment|verify you are human|challenge validation|security check|正在验证/i.test(
      document.title,
    ) ||
    find(document, 'iframe[title*="security challenge" i],#challenge-running').length
  ) {
    return { ...result, page: "verification" };
  }
  const header = find(document, '#gh, #global-header, .global-header, header, [role="banner"]').find(
    (el) => !el.closest("main,article,section,aside,footer,[role=main],.AuthorGroups"),
  );
  // The publisher can show both a personal profile and an institutional "Sign In".
  const orgLink = (el) =>
    el.matches(
      'a[href*="/user/institution/"],a[href*="/institution/login"],a[aria-label*="sign in through" i]',
    );
  const names = aliases.map(squash);
  let institutionLogin = false;
  if (header) {
    const controls = find(header, 'a,button,[role="button"],[role="menuitem"],[role="link"]');
    const signIn = /^(?:sign in|log in|sign in or register|登录|登入)(?: to sciencedirect)?$/;
    const personal = /^(?:sign out|log out|my account|my profile|个人资料|我的账户|退出登录)$/;
    // Compact layouts render the profile as an icon. Use its accessible label
    // on the visible control, including SVG titles. No text leaves this function.
    const labels = (el) => {
      const icon = el.querySelector('svg, img, [role="img"]');
      const texts = [
        label(el),
        el.getAttribute("aria-label"),
        el.title,
        icon?.getAttribute("aria-label"),
        icon?.getAttribute("alt"),
        icon?.querySelector("title")?.textContent,
      ];
      const ids = el.getAttribute("aria-labelledby")?.trim().split(/\s+/) || [];
      for (const id of ids) {
        const name = document.getElementById(id);
        if (name && header.contains(name) && !name.matches("input,textarea,form"))
          texts.push(name.textContent);
      }
      return texts.map(squash).filter(Boolean);
    };
    const login = (el) => labels(el).some((s) => signIn.test(s));
    // On institutional sign-in the adjacent link becomes the university's button.
    const orgControl = (el) =>
      orgLink(el) ||
      labels(el).some((s) => names.includes(s) || /(?:^|\s)institutional access$|机构访问$/.test(s));
    institutionLogin = controls.some(orgLink);
    const incoming = controls.some((el) => !orgLink(el) && login(el));
    const personalButton = (el, i) => {
      if (!el.matches("button,[role=button]") || login(el) || orgControl(el)) return false;
      const siteProfile =
        el.matches(
          '#gh-user-profile-toggle,#gh-user-profile,#gh-myaccount,.gh-user-profile,[data-aa-name="profile"],[id*="profile" i],[class*="profile" i],[aria-controls*="profile" i],[aria-controls*="account" i]',
        ) || !!el.closest('[id*="user-profile" i],[class*="user-profile" i]');
      const following = controls.slice(i + 1).find((c) => !el.contains(c));
      const utility = !!el.closest('[aria-label="utilities" i],#gh-utilities,.gh-utilities');
      const inProfileSlot =
        ((following && orgControl(following)) ||
          (utility && el.hasAttribute("aria-expanded") && !institutionLogin)) &&
        (utility || controls.slice(0, i).some((c) => labels(c).some((s) => /^(help|search)$/.test(s))));
      if (!siteProfile && !inProfileSlot) return false;
      // Only classify the type of control, never pass the label to the worker.
      const words = labels(el);
      if (
        words.some((s) =>
          /sign in|log in|guest|institution|register|create account|sign up|登录|注册|contact us|my library|about us/.test(
            s,
          ),
        )
      )
        return false;
      return words.some(
        (s) =>
          !/\b(help|support|manage|switch|access|create|search|journal|cart|settings|alerts|books)\b/.test(
            s,
          ) &&
          (siteProfile || /^\p{L}[\p{L}.’'-]*(?:\s+[\p{L}.’'-]+){1,4}$/u.test(s)),
      );
    };
    const signed = controls.some(
      (el, i) => labels(el).some((s) => personal.test(s)) || personalButton(el, i),
    );
    if (incoming !== signed) result.account = signed ? "in" : "login";
  }

  // A university in the author list or in a search result is never an institutional banner.
  const statuses = new Set();
  if (institutionLogin) statuses.add("prompt");
  const prompt =
    /^(?:(?:sign in|log in|access|check access) (?:with|via|through|through your|through an|via your|with your) (?:an? |your )?(?:institution|organization)|institutional (?:sign in|login)|机构登录|通过机构访问)[.。]?$/;
  const prefix =
    /^(?:(?:full |institutional )?access (?:provided|granted) by|brought to you by|provided by|access through|institutional access provided by|您的访问权限由|访问权限由)\s*[:：]?\s*/;
  const badges = find(
    document,
    '#gh-institution,#gh-organization,.gh-institution,.institutional-access,.access-provided-by,[data-aa-name="institution"]',
  ).filter((el) => !el.closest("article,section,.AuthorGroups,.author-group,.References,aside,footer,form"));
  const nodes = header ? find(header, "img[alt],button,a,span,[aria-label],strong,p,div") : [];
  for (const badge of badges) nodes.push(badge, ...find(badge, "img[alt],a,span,button,[aria-label]"));
  for (const el of new Set(nodes)) {
    if (el.closest("form,[role=search],[role=listbox],input,textarea,.author-group,.AuthorGroups")) continue;
    const hints = [label(el), squash(el.getAttribute("aria-label"))];
    if (el.matches("button,[role=button]"))
      hints.push(squash(el.title), squash(el.querySelector("svg title")?.textContent));
    for (const text of hints) {
      if (!text || text.length > 170) continue;
      if (prompt.test(text)) {
        statuses.add("prompt");
        continue;
      }
      const name = text
        .replace(prefix, "")
        .replace(/\s*(?:institutional access|logo|提供|图书馆)$/, "")
        .trim();
      if (/^access through /.test(text)) {
        statuses.add(names.includes(name) ? "target_prompt" : "prompt");
      } else if (
        names.includes(name) &&
        !el.closest('a[href^="/user/institution/"],a[href^="https://auth.elsevier.com/"]')
      )
        statuses.add("target");
      else if (
        name &&
        (prefix.test(text) || badges.includes(el)) &&
        /university|college|institute of |大学|学院/.test(name) &&
        !/sign in|log in|select |choose |find |search /.test(name)
      ) {
        statuses.add(names.length ? "other" : "recognized");
      }
    }
  }
  if (statuses.has("target_prompt")) statuses.delete("prompt");
  if (statuses.size === 1) result.institution = [...statuses][0];
  if (!header && !badges.length) result.page = "unrecognized";
  if (!/^\/science\/article\/(?:abs\/)?pii\//i.test(location.pathname)) return result;

  // On the preview layout the DOI and access links can sit outside the article element.
  const excluded =
    'aside,footer,.References,.references,[id^="reference" i],.abstract,.Body,#body,.related-articles,.recommendations,.AuthorGroups,.author-group';
  const article = document.querySelector("main,[role=main],#main-content") || document;
  const candidates = find(
    document,
    'a.doi,.doi a,a.doi-link,.doi,.doi-link,a[aria-label*="digital object identifier" i],a[href^="https://doi.org/10.1016/"]',
  ).filter((el) => !el.closest(excluded));
  const valid = /^10\.1016\/[a-z0-9][-a-z0-9._()/:]{0,148}$/;
  const paper = candidates
    .map((el) => {
      const display = label(el)
        .replace(/^(?:doi:\s*|https?:\/\/(?:dx\.)?doi\.org\/)/, "")
        .replace(/\s+opens in (?:a )?new window\.?$/, "");
      if (valid.test(display)) return display;
      if (el.matches('a[href^="https://doi.org/10.1016/"]')) return el.pathname.slice(1).toLowerCase();
      return "";
    })
    .find((code) => valid.test(code));
  if (!paper) return result;
  result.doi = paper;
  const tags = find(
    document,
    ".accessbar a,.accessbar button,#accessbar a,#accessbar button,.article-access-options a,.article-access-options button,.access-type,.access-label,.open-access,.access-indicator,.access-options,article a,article button,article h2,.article-preview,main h2, a[href^='https://auth.elsevier.com/'], [class*='license' i] span,[class*='OpenAccess' i],.article-header span,.publication-volume span",
  )
    .filter((el) => !el.closest(excluded))
    .map(label);
  const orgPrompt = tags.some((t) => t.startsWith("access through ") && names.includes(t.slice(15).trim()));
  if (orgPrompt)
    result.institution = ["target", "other", "recognized"].includes(result.institution)
      ? "unknown"
      : "target_prompt";
  // The OA badge may be an unclassed text span next to the license link.
  // Restrict text checks to labels in the article masthead, never the paper or references.
  const oaLabel = /^(?:open access|开放获取)$/;
  const ownDoi = candidates.find(
    (el) =>
      label(el).includes(paper) ||
      (el.matches('a[href^="https://doi.org/10.1016/"]') && el.pathname.slice(1).toLowerCase() === paper),
  );
  const follows = (before, after) =>
    !!(before.compareDocumentPosition(after) & Node.DOCUMENT_POSITION_FOLLOWING);
  result.oa = tags.some((text) => oaLabel.test(text));
  let explicit = tags.includes("full text access");
  if (ownDoi) {
    const end = [
      ...document.querySelectorAll(".Abstracts,.abstract,#abstracts,article h2,main h2,#body"),
    ].find((el) => follows(ownDoi, el));
    for (const el of document.querySelectorAll("span,small,div,strong,p,b")) {
      if (end && (el === end || follows(end, el))) break;
      if (
        el.closest(
          excluded + ",header,[role=banner],h1,figure,.snippet,[role=doc-body],.article-body,.body-text",
        ) ||
        !visible(el)
      )
        continue;
      for (const node of el.childNodes) {
        if (node.nodeType !== Node.TEXT_NODE || node.length > 35) continue;
        const marker = squash(node.nodeValue);
        if (marker === "full text access") explicit = true;
        if (follows(ownDoi, el) && oaLabel.test(marker)) result.oa = true;
      }
    }
  }
  const limit =
    orgPrompt ||
    tags.some((text) =>
      /^(?:purchase (?:pdf|article)|buy (?:pdf|article)|section snippets|article preview|access through your (?:institution|organization)|sign in to access (?:the )?full text|购买文章|章节片段)$/.test(
        text,
      ),
    );
  const link = tags.some((text) =>
    /^(?:(?:view|download) pdf|view full (?:article|text)|查看 ?pdf|下载 ?pdf)$/.test(text),
  );
  const body = find(article, '#body,.Body,.article-body,[role="doc-body"],.body-text').some(
    (el) =>
      !el.closest(".abstract,.Abstracts,.snippet,.article-preview") &&
      find(el, "section").filter((section) => find(section, "p").length).length >= 2 &&
      find(el, "p").length >= 3,
  );
  if (body && !limit) result.article = explicit && !result.oa ? "full" : "body";
  else if (limit && !body) result.article = "restricted";
  else if (link && !body) result.article = "link";
  return result;
}
