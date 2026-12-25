"use strict";
// Keeps the line to the helper open, and answers its questions with the account the person chose.

const HELPER = "fdb_thunderbird_bridge";
const SEND = { permissions: ["messages.send"] };
let port, helper = null, problem = "", wait = 2000, skipped = 0;

async function choices() {
  // Practice mode is for trying the bridge out. It is off until the person turns it on.
  return { account: "", practice: false, extra: [], ...(await messenger.storage.local.get(["account", "practice", "extra"])) };
}

/** Everything the page shows and the helper needs. Read afresh each time: accounts and permissions can change. */
async function state() {
  const chosen = await choices();
  const accounts = (await messenger.accounts.list(false)).filter(one => one.identities.length);
  const account = accounts.find(one => one.id === chosen.account);
  const permission = await messenger.permissions.contains(SEND);
  const own = account ? account.identities.map(one => one.email.toLowerCase()) : [];
  return {
    ...chosen, helper, problem, permission, skipped, account, own,
    accounts: accounts.map(one => ({ id: one.id, name: one.name, type: one.type, emails: one.identities.map(who => who.email) })),
    allowed: chosen.practice ? [...own, ...chosen.extra] : null,
    ready: Boolean(account && permission),
  };
}

async function tell() {
  const now = await state();
  port?.postMessage({ type: "settings", ready: now.ready, from: now.own, allowed: now.allowed });
  messenger.runtime.sendMessage({ type: "changed" }).catch(() => {}); // nobody has the page open
}

async function answer(from, { id, type, ...question }) {
  let reply;
  try {
    const now = await state();
    if (!now.ready || !Object.hasOwn(Mail, type)) {
      throw new Error("The bridge is not set up yet. Open its page in Thunderbird");
    }
    // The helper checks this too. It is checked again here, where the letter would go out.
    if (type === "send" && now.allowed && ![question.to, ...question.bcc].every(one => now.allowed.includes(one.toLowerCase()))) {
      throw new Error("Practice mode is on, so this letter was kept");
    }
    reply = await Mail[type](now, question);
    if (type === "search") {
      skipped = reply.skipped;
    }
  } catch (failure) {
    console.error(failure);
    reply = { error: failure.message || "Thunderbird could not do this" };
  }
  try {
    from.postMessage({ ...reply, id });
  } catch (gone) {
    console.warn("The helper left before the answer was ready");
  }
}

function connect() {
  const mine = port = messenger.runtime.connectNative(HELPER);
  mine.onMessage.addListener(message => {
    if (message.type === "ready") {
      [helper, problem, wait] = [message, "", 2000];
      tell();
    } else if (message.type === "problem") {
      problem = message.text;
    } else {
      answer(mine, message);
    }
  });
  mine.onDisconnect.addListener(() => {
    port = null;
    helper = null;
    problem ||= "The helper is not running. " + (mine.error?.message || "");
    tell();
    setTimeout(connect, wait);
    wait = Math.min(wait * 2, 60000);
  });
}

messenger.runtime.onMessage.addListener(message => {
  if (message.type === "state") {
    return state();
  }
  if (message.type === "save") {
    return messenger.storage.local.set(message.choices).then(tell);
  }
  return undefined;
});
messenger.permissions.onAdded.addListener(tell);
messenger.permissions.onRemoved.addListener(tell);
const open = () => messenger.tabs.create({ url: "setup.html" });
messenger.browserAction.onClicked.addListener(open);
messenger.runtime.onInstalled.addListener(({ reason }) => reason === "install" && open());
connect();
