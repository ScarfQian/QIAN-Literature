"use strict";
const host = "org.qian.literature.public";

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (
    sender.id !== chrome.runtime.id ||
    sender.frameId !== 0 ||
    !sender.tab ||
    sender.tab.incognito ||
    !sender.url ||
    new URL(sender.url).origin !== "https://www.sciencedirect.com" ||
    !["config", "observe", "network"].includes(message?.op)
  )
    return false;
  const tabId = sender.tab.id;
  chrome.runtime.sendNativeMessage(host, message, (response) => {
    const result = chrome.runtime.lastError ? { ok: false, reason: "disconnected" } : response;
    const notices = {
      disabled: "Chrome 已停用",
      network: "网络变化，请刷新本页",
      older: "这是旧页面，请刷新后检测",
      storage: "本机记录暂不可用",
      disconnected: "本机接收程序未连接，请检查安装",
    };
    let text = "",
      info = "正在检测";
    if (!result?.ok) {
      text = "!";
      info = notices[result?.reason] || "消息未被接收，请核对版本";
    } else if (message.op === "network") {
      text = "↻";
      info = notices.network;
    } else if (message.op === "observe") {
      const account = { in: "已登录", login: "显示登录入口", unknown: "个人登录未知" };
      const institution = {
        target: "已识别目标机构",
        target_prompt: "仅显示目标机构入口",
        other: "其他机构",
        recognized: "已识别机构",
        prompt: "显示机构登录入口",
        unknown: "机构未知",
      };
      text = message.page === "verification" ? "?" : "✓";
      info =
        text === "?" ? "等待网站验证" : account[message.account] + " · " + institution[message.institution];
    }
    // The badge only describes this tab's delivery, never a general entitlement.
    chrome.action.setBadgeText({ tabId, text }).catch(() => {});
    chrome.action.setTitle({ tabId, title: "QIAN · " + info }).catch(() => {});
    reply(result);
  });
  return true;
});
