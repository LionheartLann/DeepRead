chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({id:"deepread", title:"Open selection in DeepRead", contexts:["selection"]});
});
chrome.contextMenus.onClicked.addListener(info => {
  if (info.menuItemId !== "deepread" || !info.selectionText) return;
  const fields = new URLSearchParams({quote:info.selectionText});
  chrome.tabs.create({url:"http://127.0.0.1:8765/#clip/" + fields});
});
