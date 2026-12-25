const open = () => messenger.tabs.create({ url: "check.html" });
messenger.action.onClicked.addListener(open);
messenger.runtime.onInstalled.addListener(open);
