"use strict";

(async () => {
  if (window !== top || location.origin !== "https://www.sciencedirect.com") return;
  const excluded = () =>
    /^\/(?:user|account|auth|login|signin|register|password|sso)(?:\/|$)/i.test(location.pathname) ||
    !!document.querySelector('input[type="password"]');
  if (excluded()) return;
  const send = async (data) => {
    try {
      return await chrome.runtime.sendMessage({ v: 1, ...data });
    } catch {
      return null;
    } // The extension may have been unloaded while this page was open.
  };
  let changed = false;
  const config = send({ op: "config" });
  const network = async () => {
    if (changed) return;
    changed = true;
    const setup = await config;
    if (setup?.ok) await send({ op: "network", revision: setup.revision });
  };
  window.addEventListener("offline", network);
  window.addEventListener("online", network);
  let connection = navigator.connection?.type;
  navigator.connection?.addEventListener("change", () => {
    const previous = connection;
    connection = navigator.connection.type;
    if (connection && previous && connection !== previous) network();
  });
  const setup = await config;
  if (!setup?.ok || changed) return;
  const { aliases, revision, document: stamp } = setup;
  let timer,
    last = "",
    running = false,
    dirty = false;
  const inspect = async () => {
    if (changed || excluded() || document.hidden || !navigator.onLine) return;
    if (running) {
      dirty = true;
      return;
    }
    const info = qianDetect(aliases);
    const signal = JSON.stringify(info);
    if (last === signal) return;
    running = true;
    const response = await send({ op: "observe", revision, document: stamp, ...info });
    running = false;
    if (!response?.ok) {
      changed = true;
      observer.disconnect();
      return;
    }
    last = signal;
    if (dirty) {
      dirty = false;
      schedule();
    }
  };
  const schedule = () => {
    if (changed) return;
    clearTimeout(timer);
    timer = setTimeout(inspect, 350);
  };
  // Observe initial rendering, then restrict ongoing work to changes in publisher controls.
  const observer = new MutationObserver(schedule);
  observer.observe(document.body, { childList: true, subtree: true });
  setTimeout(() => {
    observer.disconnect();
    if (changed) return;
    const header = document.querySelector("#gh,#global-header,.global-header,header,[role=banner]");
    if (header)
      observer.observe(header, {
        childList: true,
        subtree: true,
        characterData: true,
        attributes: true,
        attributeFilter: ["hidden", "aria-hidden", "class", "aria-label", "alt"],
      });
    schedule();
  }, 8000);
  document.addEventListener("visibilitychange", schedule);
  window.addEventListener("pageshow", schedule);
  window.addEventListener("load", schedule, { once: true });
  schedule();
})();
