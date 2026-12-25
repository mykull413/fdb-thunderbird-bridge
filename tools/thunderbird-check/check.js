"use strict";
// The report must be safe to post in public: never write an address, a subject, a header value or an error's own text to it.

const $ = id => document.getElementById(id);
const WAIT = 120;      // seconds to wait for the test message to arrive
const PROGRAM = 60;    // seconds the original program waits for a mail server
let accounts = [];

function say(good, text) {
  $("report").textContent += (good === null ? "      " : good ? "YES   " : "NO    ") + text + "\n";
}

function chosen() {
  const [account, identity] = $("account").value.split("|");
  return accounts.find(a => a.account.id === account && a.identity.id === identity);
}

/** Run one step with both buttons off, so nothing can be sent twice by pressing again. */
async function step(name, work) {
  $("read").disabled = $("send").disabled = $("account").disabled = true;
  say(null, "--- " + name + " ---");
  try {
    await work(chosen());
  } catch (problem) {
    console.error(problem);
    say(false, name + " stopped with an error (" + (problem.name || "Error") + "). Details are in the add-on's console.");
  }
  say(null, "--- finished ---");
  $("read").disabled = $("send").disabled = $("account").disabled = false;
}

/** What the bridge needs to know about one message, as yes and no only. */
async function look(message) {
  const headers = await messenger.messages.getHeaders(message.id);
  const file = await messenger.messages.getRaw(message.id, { data_format: "File" });
  const raw = await file.text();
  const head = raw.split(/\r?\n\r?\n/, 1)[0];
  const inRaw = name => new RegExp("^" + name + ":", "im").test(head);
  const after = await messenger.messages.get(message.id);
  return {
    complete: inRaw("From") && inRaw("Message-ID") && raw.length > head.length,
    results: "authentication-results" in headers,
    resultsInRaw: inRaw("Authentication-Results"),
    untouched: after.read === message.read,
    ids: (headers["message-id"] || []).map(id => id.trim().replace(/^<|>$/g, "")),
  };
}

async function checkReading({ account }) {
  const inbox = await messenger.folders.query({ accountId: account.id, specialUse: ["inbox"] });
  const junk = await messenger.folders.query({ accountId: account.id, specialUse: ["junk"] });
  say(inbox.length > 0, "The inbox can be found");
  say(junk.length > 0, "The spam folder can be found");
  if (!inbox.length) {
    return;
  }
  const recent = [];
  for (const days of [7, 60, 365]) { // widen only if needed, so a large inbox is not listed in full
    const page = await messenger.messages.query({ folderId: inbox[0].id, fromDate: new Date(Date.now() - days * 86400000), messagesPerPage: 100 });
    if (page.id) {
      await messenger.messages.abortList(page.id);
    }
    recent.splice(0, recent.length, ...page.messages.slice(0, 5));
    if (recent.length === 5) {
      break;
    }
  }
  if (!recent.length) {
    say(null, "No messages from the last year to look at");
    return;
  }
  const seen = [];
  for (const message of recent) {
    seen.push(await look(message));
  }
  const count = key => seen.filter(one => one[key]).length;
  const all = key => count(key) === seen.length;
  say(all("complete"), `Whole messages can be read (${count("complete")} of ${seen.length})`);
  say(count("results") > 0, `The provider's sender checks are visible (${count("results")} of ${seen.length})`);
  say(count("resultsInRaw") === count("results"), "They are also in the raw message");
  say(all("untouched"), "Reading did not mark anything as read");
}

async function checkSending({ account, identity }) {
  const token = [...crypto.getRandomValues(new Uint8Array(6))].map(b => b.toString(16).padStart(2, "0")).join("");
  const windows = (await messenger.windows.getAll()).length;
  const started = Date.now();
  const sent = await messenger.messages.sendMessage({
    identityId: identity.id,
    to: [identity.email],
    subject: "Thunderbird Bridge test " + token,
    plainTextBody: "This is a test message from the Thunderbird Bridge check. You can delete it.\n",
    isPlainText: true,
  }, { mode: "sendNow" });
  const took = (Date.now() - started) / 1000;
  say(sent.mode === "sendNow", "Thunderbird sent the message in the background");
  say((await messenger.windows.getAll()).length === windows, "No window opened");
  say(took < PROGRAM, `Sending took ${took.toFixed(1)} seconds (the program waits ${PROGRAM})`);
  say(Boolean(sent.headerMessageId), "Thunderbird told us the Message-ID it used");

  say(null, "Waiting for the message to arrive...");
  const copies = new Set(sent.messages.map(message => message.id));
  let arrived;
  while (!arrived && Date.now() - started < WAIT * 1000) {
    await new Promise(done => setTimeout(done, 2000));
    const found = await messenger.messages.query({ accountId: account.id, subject: token, fromDate: new Date(started - 86400000) });
    arrived = found.messages.find(message => !copies.has(message.id) && !message.folder.specialUse.some(use => ["sent", "outbox", "drafts", "trash", "archives"].includes(use)));
  }
  say(Boolean(arrived), arrived ? `It arrived after about ${Math.round((Date.now() - started) / 1000)} seconds` : `It did not arrive within ${WAIT} seconds`);
  if (!arrived) {
    return;
  }
  say(null, "It arrived in " + (arrived.folder.specialUse.includes("inbox") ? "the inbox" : arrived.folder.specialUse.includes("junk") ? "the spam folder" : "another folder"));
  const seen = await look(arrived);
  say(seen.ids.includes(sent.headerMessageId), "The provider kept the Message-ID (needed to match replies)");
  say(seen.complete, "The whole message can be read");
  say(seen.results, "The provider's sender checks are visible on it (may be missing on mail to yourself)");
}

async function start() {
  const info = await messenger.runtime.getBrowserInfo();
  say(null, `Bridge check ${messenger.runtime.getManifest().version}, Thunderbird ${info.version}`);
  for (const account of await messenger.accounts.list()) {
    for (const identity of account.identities) {
      accounts.push({ account, identity });
      $("account").add(new Option(`${identity.email} (${account.type})`, account.id + "|" + identity.id));
    }
  }
  if (!accounts.length) {
    say(false, "No email account found in Thunderbird");
    return;
  }
  const yahoo = accounts.findIndex(({ identity }) => /@(yahoo|ymail|rocketmail)\./i.test(identity.email));
  $("account").selectedIndex = Math.max(0, yahoo);
  const show = () => { $("from").textContent = chosen().identity.email; };
  $("account").addEventListener("change", show);
  show();
  $("read").addEventListener("click", () => step("Reading, " + chosen().account.type, checkReading));
  $("send").addEventListener("click", () => {
    // Thunderbird allows this permission only when the person grants it, and shows its question only straight after a click.
    const answer = messenger.permissions.request({ permissions: ["messages.send"] });
    step("Sending, " + chosen().account.type, async who => {
      const granted = await answer;
      say(granted, "Permission to send in the background was given");
      if (granted) {
        await checkSending(who);
      }
    });
  });
  $("read").disabled = $("send").disabled = false;
}

$("copy").addEventListener("click", () => navigator.clipboard.writeText($("report").textContent));
start().catch(problem => { console.error(problem); say(false, "The check could not start. Details are in the add-on's console."); });
