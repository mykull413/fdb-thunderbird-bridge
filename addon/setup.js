"use strict";

const $ = id => document.getElementById(id);
const save = choices => messenger.runtime.sendMessage({ type: "save", choices });

function row(question, value) {
  const line = $("answers").insertRow();
  const head = document.createElement("th");
  head.scope = "row";
  head.textContent = question;
  const code = document.createElement("code");
  code.textContent = value;
  const copy = document.createElement("button");
  copy.textContent = "Copy";
  copy.setAttribute("aria-label", "Copy: " + question);
  copy.addEventListener("click", () => navigator.clipboard.writeText(value));
  line.append(head);
  line.insertCell().append(code);
  line.insertCell().append(copy);
}

async function show() {
  const now = await messenger.runtime.sendMessage({ type: "state" });
  $("status").textContent = !now.helper ? "Not connected. " + (now.problem || "Starting the helper...")
    : !now.account ? "Choose an account below."
    : !now.permission ? "Allow sending below."
    : now.practice ? "Ready, in practice mode. Only your own addresses get mail."
    : "Ready. Letters go to real brokers.";
  if (now.skipped) {
    $("status").textContent += ` The last inbox check ran out of time with ${now.skipped} messages left. Check again to go on.`;
  }
  $("account").replaceChildren(new Option("Choose an account", ""), ...now.accounts.map(one => new Option(`${one.emails.join(", ")} (${one.type})`, one.id)));
  $("account").value = now.account?.id || "";
  $("permission").disabled = now.permission;
  $("permitted").textContent = now.permission ? "Allowed." : "Not allowed yet.";
  $("practice").checked = now.practice;
  if (document.activeElement !== $("extra")) {
    $("extra").value = now.extra.join(", ");
  }
  $("answers").replaceChildren();
  if (now.helper) {
    row("SMTP server", "127.0.0.1:" + now.helper.smtp);
    row("SMTP security", "ssl");
    row("SMTP username", now.helper.user);
    row("IMAP server", "127.0.0.1:" + now.helper.imap);
    row("IMAP security", "ssl");
    row("IMAP username", now.helper.user);
    row("Trusted TLS certificate file", now.helper.certificate);
    row("Password, for both", now.helper.password);
  }
}

$("account").addEventListener("change", () => save({ account: $("account").value }));
$("practice").addEventListener("change", () => save({ practice: $("practice").checked }));
$("extra").addEventListener("change", () => save({ extra: $("extra").value.toLowerCase().split(/[\s,;]+/).filter(one => one.includes("@")) }));
$("permission").addEventListener("click", () => messenger.permissions.request({ permissions: ["messages.send"] }).then(show));
messenger.runtime.onMessage.addListener(message => {
  if (message.type === "changed") {
    show();
  }
});
show();
