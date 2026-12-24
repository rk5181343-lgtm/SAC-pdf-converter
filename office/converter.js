const $ = id => document.getElementById(id);
let file, download, working = false;
$("offline").hidden = location.protocol === "file:";
function resetResult() {
  if (download) URL.revokeObjectURL(download);
  $("save").hidden = $("preview").hidden = true;
  $("preview").replaceChildren();
  $("status").textContent = "";
  $("convert").hidden = !file;
}
function choose(f) {
  if (!f || working) return;
  file = f;
  resetResult();
  $("fileName").textContent = f.name;
  $("choose").hidden = $("hint").hidden = true;
  $("change").hidden = $("options").hidden = false;
  $("split").checked = false;
  document.querySelector("input[name=sheets]").checked = true;
}
$("file").onchange = e => choose(e.target.files[0]);
$("choose").onclick = $("change").onclick = () => {
  $("file").value = "";
  $("file").click();
};
$("options").onchange = resetResult;
window.ondragover = e => {e.preventDefault(); $("drop").classList.add("over");};
window.ondragleave = () => $("drop").classList.remove("over");
window.ondrop = e => {
  e.preventDefault();
  $("drop").classList.remove("over");
  if (e.dataTransfer.files.length === 1) choose(e.dataTransfer.files[0]);
  else $("status").textContent = "Choose one PDF at a time.";
};

function lines(items, viewport) {
  const words = [];
  for (const item of items) {
    if (!item.str?.trim()) continue;
    const [, , , , x, y] = pdfjsLib.Util.transform(viewport.transform, item.transform);
    const size = Math.max(4, item.height || 9);
    for (const match of item.str.matchAll(/\S+(?:[^\S\n]\S+)*/g)) {
      const unit = item.width / item.str.length;
      words.push({x:x+match.index*unit, y, end:x+(match.index+match[0].length)*unit,
                  text:match[0], size});
    }
  }
  const rows = [];
  for (const word of words.sort((a,b)=>a.y-b.y)) {
    const prev = rows.at(-1);
    if (!prev || word.y-prev[0].y > Math.min(4,word.size*.42)) rows.push([word]);
    else prev.push(word);
  }
  return rows.map(row => {
    const cells = [];
    for (const w of row.sort((a,b)=>a.x-b.x)) {
      const p = cells.at(-1);
      if (p && w.x-p.end < Math.max(3,w.size*.6)) {
        p.text += (w.x-p.end > w.size*.1 ? " " : "") + w.text;
        p.end = Math.max(p.end,w.end);
      } else cells.push(w);
    }
    return cells;
  });
}
const heading = /\b(date|description|particulars|narration|ref|balance|debit|credit|amount|details|withdrawals?|deposits?|item|qty|quantity|total|price|invoice|name|product|rate|tax|value|number|units?|cost|sales|remarks|account|paid|due|code|sr|no|serial)\b/i;
function pageTable(rows, prior) {
  const header = rows.find(r=>r.length>=2 && r.filter(c=>heading.test(c.text)).length>=2 &&
                             !r.some(c=>/^[-+]?\d+[.,/]\d/.test(c.text)));
  const anchor = header || prior || rows.reduce((a,b)=>b.length>a.length?b:a,[]);
  const start = header ? rows.indexOf(header)+1 : 0;
  const body = [];
  for (const line of rows.slice(start)) {
    if (line.length===1 && /^page\s+\d+(?:\s+of\s+\d+)?$/i.test(line[0].text)) continue;
    if (header && line===header) continue;
    const cells = Array(anchor.length).fill("");
    let last = -1;
    for (let j=0;j<line.length;j++) {
      const cell = line[j];
      let col = 0;
      while (col+1<anchor.length && anchor[col+1].x<=cell.x+3) col++;
      // Full rows preserve position, sparse rows use the header's column starts.
      if (line.length===anchor.length) col=j;
      else if (col<=last && last+1<anchor.length) col=last+1;
      cells[col] = (cells[col]+" "+cell.text).trim();
      last = col;
    }
    body.push(cells);
  }
  return {anchor, headings:(header||prior)?.map(c=>c.text), body};
}
function dateParts(s) {
  return /^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/.exec(s);
}
function dateOrder(page) {
  const orders=new Set();
  page.headings?.forEach((label,i)=>{
    if(!/\bdate\b/i.test(label)) return;
    for(const row of page.body) {
      const parts=dateParts(row[i]);
      if(!parts) continue;
      if(+parts[1]>12) orders.add("DMY");
      if(+parts[2]>12) orders.add("MDY");
    }
  });
  return orders.size===1 ? [...orders][0] : null;
}
function value(raw, label, order) {
  if (!raw) return null;
  if (/\bdate\b/i.test(label) && order) {
    const parts=dateParts(raw);
    if(!parts) return raw;
    const day=Number(parts[order==="DMY"?1:2]);
    const month=Number(parts[order==="DMY"?2:1]);
    const date=new Date(Date.UTC(+parts[3],month-1,day));
    if (date.getUTCDate()===day && date.getUTCMonth()+1===month && +parts[3]>=1900) return date;
    return raw;
  }
  if (!/\b(amount|balance|debit|credit|withdrawals?|deposits?|total|price|qty|quantity|tax|cost|rate|sales|units?|paid|due)\b/i.test(label)) return raw;
  const match = raw.match(/^([-+]?)[₹$€£]?\s*((?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?)\s*(Dr|Cr)?$/i);
  if (!match || match[2].replace(/\D/g,"").length>15 || (match[1] && match[3])) return raw;
  return Number(match[2].replaceAll(",",""))*(match[1]==="-"||/^dr$/i.test(match[3])?-1:1);
}
function writePage(sheet, page, repeat) {
  if (page.headings && !repeat) {
    const header = sheet.addRow(page.headings);
    header.height=23;
    header.eachCell(c=>{
      c.fill={type:"pattern",pattern:"solid",fgColor:{argb:"FF115B4F"}};
      c.font={bold:true,color:{argb:"FFFFFFFF"}};
      c.alignment={vertical:"middle"};
    });
    if (header.number===1) {
      sheet.views=[{state:"frozen",ySplit:1}];
      sheet.autoFilter={from:{row:1,column:1},to:{row:1,column:page.headings.length}};
    }
  }
  const order=dateOrder(page);
  for (const cells of page.body) {
    const row=sheet.addRow(cells.map((s,i)=>value(s,page.headings?.[i]||"",order)));
    row.eachCell(c=>{
      if(c.value instanceof Date) c.numFmt=order==="DMY"?"dd/mm/yyyy":"mm/dd/yyyy";
      else if(typeof c.value==="number") c.numFmt=Number.isInteger(c.value) && !cells[c.col-1].includes(".") ? "#,##0" : "#,##0.00;[Red]-#,##0.00";
      else if(String(c.value).length>50) c.alignment={wrapText:true};
    });
  }
}
function showPreview(sheet) {
  const table=document.createElement("table");
  for(let i=1;i<=Math.min(6,sheet.rowCount);i++) {
    const tr=table.insertRow();
    for(let j=1;j<=sheet.columnCount;j++) {
      const c=sheet.getCell(i,j);
      tr.insertCell().textContent=c.value instanceof Date ? c.value.toISOString().slice(0,10) : c.text;
    }
  }
  $("preview").replaceChildren(table);
  $("preview").hidden=false;
}
$("convert").onclick=async()=>{
  if(working||!file) return;
  working=true;
  resetResult();
  const split=$("split").checked;
  document.querySelectorAll("button,input").forEach(e=>e.disabled=true);
  let job;
  try {
    $("status").textContent="Reading PDF…";
    job=pdfjsLib.getDocument({data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,
      disableFontFace:true, useSystemFonts:true, isOffscreenCanvasSupported:false});
    job.onPassword=(callback,reason)=>{
      const pw=prompt(reason===2?"Incorrect password. Try again":"Enter PDF password");
      if(pw===null) job.destroy(); else callback(pw);
    };
    const pdf=await job.promise;
    const book=new ExcelJS.Workbook();
    let prev, sheet, signature;
    for(let n=1;n<=pdf.numPages;n++){
      $("status").textContent="Reading page "+n+" of "+pdf.numPages+"…";
      const page=await pdf.getPage(n);
      const rows=lines((await page.getTextContent()).items,page.getViewport({scale:1}));
      if(!rows.length) throw new Error("Page "+n+" has no readable text. Use an office OCR tool before converting. No partial file was created.");
      const data=pageTable(rows,prev);
      const sig=JSON.stringify(data.headings);
      if(!sheet||split) sheet=book.addWorksheet(split?"Page "+n:"Data");
      writePage(sheet,data,!split && signature===sig);
      signature=sig;
      prev=data.headings ? data.anchor : undefined;
      page.cleanup();
    }
    for (const ws of book.worksheets) ws.columns.forEach(col=>{
      let width=12;
      col.eachCell(c=>width=Math.max(width,c.value instanceof Date?16:c.text.length+4));
      col.width=Math.min(width,54);
    });
    const buffer=await book.xlsx.writeBuffer();
    showPreview(book.worksheets[0]);
    download=URL.createObjectURL(new Blob([buffer],{type:"application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}));
    $("save").href=download;
    $("save").download=file.name.replace(/\.pdf$/i,"")+".xlsx";
    $("convert").hidden=true;
    $("save").hidden=false;
    $("status").textContent=book.worksheets.length+" sheet"+(book.worksheets.length===1?"":"s")+" · Check the preview against your PDF.";
  } catch(e) {
    $("status").textContent=e.message.startsWith("Page ") ? e.message : "Could not read this PDF. Check the password or try a different file.";
    console.error(e.name);
  } finally {
    working=false;
    document.querySelectorAll("button,input").forEach(e=>e.disabled=false);
    if(job) job.destroy();
  }
};
