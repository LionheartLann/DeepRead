"use strict";
function clippings(text) {
  const results = [];
  const seen = new Set();
  for (const block of text.replaceAll("\r","").split(/^={8,}\s*$/m)) {
    const [title,meta,...lines] = block.trim().split("\n");
    const quote = lines.join("\n").trim();
    if (!quote || !/^\s*-.*(?:\bhighlight\b|标注|划线|画线|标记|標註|劃線|醒目提示)/i.test(meta || "")) continue;
    const key = title + "\n" + quote;
    if (!seen.has(key) && quote.length <= 40000) {
      results.push({title:title.slice(0,480),quote});
      seen.add(key);
    }
  }
  return results;
}

function relatedPassages(thread, library) {
  const words = text => {
    const source = text.slice(0,4000).toLowerCase();
    const words = source.match(/[a-z]{5,}/g) || [];
    for (const run of source.match(/[\u3400-\u9fff]{2,}/g) || []) {
      for (let i=1; i<run.length; i++) words.push(run.slice(i-1,i+1));
    }
    return new Set(words.filter(w => !["their","there","these","which","would","about","could","other","我们","他们","什么","因为","一个","这个","可以"].includes(w)));
  };
  const current = words(thread.selection.quote);
  const matches = [];
  for (const item of library) {
    if (item.selection.book_id === thread.selection.book_id) continue;
    const common = [...words(item.selection.quote)].filter(word => current.has(word));
    if (common.length) matches.push({item,common});
  }
  return matches.sort((a,b) => b.common.length-a.common.length).slice(0,4);
}

function exportFile(filename, data, mime) {
  const url = URL.createObjectURL(new Blob([data], {type:mime}));
  const link = document.createElement("a");
  link.href = url; link.download = filename; link.click();
  setTimeout(() => URL.revokeObjectURL(url),10000);
}
