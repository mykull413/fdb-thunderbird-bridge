"use strict";
// What the helper may ask of Thunderbird: send a letter, look for one in Sent, find messages about the letters, read one.
// Only messages that could be about a letter are ever named to the helper. The rest stay here.

// Privacy-request services that answer for many companies. The original program reads their mail only if it names a request.
const PLATFORMS = ["trustsuperset.com", "zendesk.com", "atlassian.net", "servicetitan.com", "onetrust.com", "fmnotify.com", "datagrail.io", "datasubject.com"];
// Where anyone can have an address: one broker's address there says nothing about the rest of the domain.
const SHARED = ["gmail.com", "googlemail.com", "yahoo.com", "outlook.com", "hotmail.com", "live.com", "icloud.com", "me.com", "aol.com",
  "proton.me", "protonmail.com", "gmx.com", "gmx.net", "mail.com", "zoho.com", "yandex.com"];
const LOOK_FOR = 90 * 1000; // longest time to spend on headers in one folder; the next check carries on from there

const threads = new Map(); // message number -> the IDs it answers. A message is looked at once while Thunderbird runs

function address(text) {
  const found = /<([^<>]*)>\s*$/.exec(text || "");
  return (found ? found[1] : text || "").trim().toLowerCase();
}

function under(domain, base) {
  return domain === base || domain.endsWith("." + base);
}

/** The company's part of a mail domain: privacy.example.com and example.com are the same company. */
function company(domain) {
  const parts = domain.split(".");
  const short = parts.length > 2 && parts.at(-1).length === 2 && parts.at(-2).length <= 3; // example.co.uk
  return parts.slice(short ? -3 : -2).join(".");
}

async function* messagesIn(query) {
  let page = await messenger.messages.query({ ...query, messagesPerPage: 100 });
  while (true) {
    yield* page.messages;
    if (!page.id) {
      return;
    }
    page = await messenger.messages.continueList(page.id);
  }
}

function ids(headers) {
  return ["in-reply-to", "references"].flatMap(name => headers[name] || []).join(" ").match(/[^\s<>]+@[^\s<>]+/g) || [];
}

const Mail = {
  async send(who, { from, to, bcc, subject, body }) {
    const identity = who.account.identities.find(one => one.email.toLowerCase() === from.toLowerCase());
    if (!identity) {
      throw new Error("The chosen account cannot send from this address");
    }
    const sent = await messenger.messages.sendMessage({
      identityId: identity.id, to: [to], bcc, subject, plainTextBody: body, isPlainText: true, deliveryFormat: "plaintext",
    }, { mode: "sendNow" });
    return { messageId: sent.headerMessageId || "" };
  },

  /** A letter handed over before, whose answer was lost. Was it sent after all? */
  async find(who, { to, subject, body, since }) {
    const folders = await messenger.folders.query({ specialUse: ["sent"] });
    const plain = text => text.replace(/\s+/g, "");
    for (const folder of folders) {
      for await (const message of messagesIn({ folderId: folder.id, fromDate: new Date(since), subject })) {
        if (message.subject === subject && message.recipients.some(one => address(one) === to.toLowerCase())) {
          const parts = await messenger.messages.listInlineTextParts(message.id);
          if (parts.some(part => plain(part.content).includes(plain(body)))) {
            return { messageId: message.headerMessageId };
          }
        }
      }
    }
    return { messageId: null };
  },

  async search(who, { folder, since, addresses, ids: letters }) {
    const folders = await messenger.folders.query({ accountId: who.account.id, specialUse: [folder] });
    const known = new Set(letters.map(one => one.toLowerCase()));
    const domains = new Set(addresses.map(one => one.split("@")[1]).filter(one => one && !SHARED.includes(one)).map(company));
    const found = [], unsure = [];
    for (const { id } of folders) {
      for await (const message of messagesIn({ folderId: id, fromDate: new Date(since) })) {
        const sender = address(message.author);
        const [name, domain = ""] = sender.split("@");
        const one = { id: message.id, date: message.date.getTime(), bounce: name === "mailer-daemon" || name === "postmaster" };
        if (one.bounce || /req-[0-9a-f]{8}/i.test(message.subject || "") || addresses.includes(sender) || domains.has(company(domain)) || PLATFORMS.some(base => under(domain, base))) {
          found.push(one);
        } else {
          unsure.push(one);
        }
      }
    }
    // A reply can come from anywhere, with a subject of its own. Then only its headers tell which letter it answers.
    unsure.sort((a, b) => b.date - a.date);
    const until = Date.now() + LOOK_FOR;
    const work = unsure.values();
    let skipped = 0;
    await Promise.all(Array.from({ length: 4 }, async () => {
      for (const one of work) {
        if (!threads.has(one.id)) {
          if (Date.now() > until) {
            skipped++;
            continue;
          }
          try {
            threads.set(one.id, ids(await messenger.messages.getHeaders(one.id)).map(id => id.toLowerCase()));
          } catch (problem) { // moved or deleted meanwhile
            continue;
          }
        }
        if (threads.get(one.id).some(id => known.has(id))) {
          found.push(one);
        }
      }
    }));
    return { found: found.sort((a, b) => a.date - b.date), skipped };
  },

  async read(who, { message }) {
    const file = await messenger.messages.getRaw(message, { data_format: "File" });
    const url = await new Promise((done, failed) => {
      const reader = new FileReader();
      reader.onload = () => done(reader.result);
      reader.onerror = () => failed(reader.error);
      reader.readAsDataURL(file);
    });
    return { raw: url.slice(url.indexOf(",") + 1) };
  },
};
