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
  if(!/\.(pdf|xlsx|csv)$/i.test(f.name)) {
    file=null;
    resetResult();
    $("fileName").textContent="";
    $("options").hidden=$("change").hidden=true;
    $("choose").hidden=$("hint").hidden=false;
    $("hint2").textContent="";
    $("status").textContent="Choose a PDF, XLSX or CSV file.";
    return;
  }
  file = f;
  $("options").hidden=/\.csv$/i.test(f.name);
  $("split").parentElement.lastChild.textContent=/\.xlsx$/i.test(f.name)?" Keep separate sheets":" One sheet per page";
  $("hint2").textContent=/\.xlsx$/i.test(f.name)?"Visible sheets only. Exports values, not formulas, styles or charts.":"";

  resetResult();
  $("fileName").textContent = f.name;
  $("choose").hidden = $("hint").hidden = true;
  $("change").hidden = false;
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
  else $("status").textContent = "Choose one file at a time.";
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
      const boundary=p && ((splitDate(p.text)?.[1]==="" && !/^\d{1,2}:/.test(w.text)) ||
        (dateLabel.test(p.text) && narrative.test(w.text)));
      if (p && !boundary && !(readMoney(p.text)!==null && readMoney(w.text)!==null) && w.x-p.end < Math.max(3,w.size*.6)) {
        p.text += (w.x-p.end > w.size*.1 ? " " : "") + w.text;
        p.end = Math.max(p.end,w.end);
      } else cells.push(w);
    }
    return cells;
  });
}
const heading = /\b(date|transaction|description|particulars|narration|ref|balance|debit|credit|amount|amt|bal|dr|cr|details|withdrawals?|deposits?|item|qty|quantity|total|price|invoice|name|product|rate|tax|value|number|units?|cost|sales|remarks|account|paid|due|code|sr|no|serial)\b/i;
function pageTable(rows, prior) {
  const header = rows.map(row=>row.flatMap(splitHeading)).find(r=>r.length>=2 && r.filter(c=>heading.test(c.text)||dateLabel.test(c.text)).length>=2 &&
                             !r.some(c=>splitDate(c.text)||/^[-+]?\d+[.,/]\d/.test(c.text)));
  const dated=rows.filter(row=>splitDate(row[0]?.text));
  const candidates=dated.length>=2?dated:rows;
  const anchor = header || prior || candidates.reduce((a,b)=>b.length>a.length?b:a,[]);
  const start = header ? rows.findIndex(row=>row[0].y===header[0].y)+1 : 0;
  const body = [];
  let repairs=0;
  for (const line of rows.slice(start)) {
    if (line.length===1 && /^page\s+\d+(?:\s+of\s+\d+)?$/i.test(line[0].text)) continue;
    if (line.length===anchor.length && line.every((c,i)=>c.text===anchor[i].text) && (header||prior)) continue;
    // Split before mapping so blank debit or credit cells remain blank.
    if(header || prior) {
      for(let i=0;i<anchor.length-1 && i<line.length;i++) {
        if(!dateLabel.test(anchor[i].text)) continue;
        const pair=splitDate(line[i].text);
        if(!pair?.[1] || !(narrative.test(anchor[i+1].text) ||
           (dateLabel.test(anchor[i+1].text) && splitDate(pair[1])))) continue;
        if(line.length>=anchor.length && !splitDate(pair[1])) continue;
        line.splice(i,1,{...line[i],text:pair[0]},
          {...line[i],text:pair[1],x:anchor[i+1].x});
        repairs++;
      }
    }
    const cells = Array(anchor.length).fill("");
    let last = -1;
    for (let j=0;j<line.length;j++) {
      const cell = line[j];
      let col = 0;
      while (col+1<anchor.length && anchor[col+1].x<=cell.x+3) col++;
      const monetary=(header || prior) ? amountColumn(cell,anchor) : -1;
      if (line.length===anchor.length) col=j;
      else if (monetary>last) col=monetary;
      else if (col<=last && last+1<anchor.length) col=last+1;
      cells[col] = (cells[col]+" "+cell.text).trim();
      last = col;
    }
    body.push(cells);
  }
  return {anchor, repairs, headings:(header||prior)?.map(c=>c.text), body};
}
function dateParts(s) {
  return /^(\d{1,2})[./-](\d{1,2})[./-](\d{4})$/.exec(s);
}
function dateOrder(page) {
  const orders=new Set();
  page.headings?.forEach((label,i)=>{
    if(!dateLabel.test(label)) return;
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
  if (raw==="" || raw==null) return null;
  if(typeof raw!=="string") return raw;
  if (dateLabel.test(label) && order) {
    const parts=dateParts(raw);
    if(!parts) return raw;
    const day=Number(parts[order==="DMY"?1:2]);
    const month=Number(parts[order==="DMY"?2:1]);
    const date=new Date(Date.UTC(+parts[3],month-1,day));
    if (date.getUTCDate()===day && date.getUTCMonth()+1===month && +parts[3]>=1900) return date;
    return raw;
  }
  if(!moneyRole(label) && !/\b(qty|quantity)\b/i.test(label)) return raw;
  return readMoney(raw) ?? raw;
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
  const first=sheet.rowCount+1;
  for (const cells of page.body) {
    const row=sheet.addRow(cells.map((s,i)=>value(s,page.headings?.[i]||"",order)));
    row.eachCell(c=>{
      if(c.value instanceof Date) c.numFmt=order==="DMY"?"dd/mm/yyyy":"mm/dd/yyyy";
      else if(typeof c.value==="number") c.numFmt=!moneyRole(page.headings?.[c.col-1]) && Number.isInteger(c.value) ? "#,##0" : "#,##0.00;[Red]-#,##0.00";
      else if(String(c.value).length>50) c.alignment={wrapText:true};
    });
  }
  return checkAmounts(sheet,first,page.headings,repeat);
}
function showPreview(sheet) {
  const table=document.createElement("table");
  for(let i=1;i<=Math.min(6,sheet.rowCount);i++) {
    const tr=table.insertRow();
    for(let j=1;j<=sheet.columnCount;j++) {
      const c=sheet.getCell(i,j);
      const td=tr.insertCell();
      if(c.fill?.fgColor?.argb==="FFFFE3A6") td.style.background="#ffe3a6";
      if(typeof c.value==="number") td.style.textAlign="right";
      td.textContent=c.value instanceof Date ? c.value.toISOString().slice(0,10) :
        typeof c.value==="number" && c.numFmt?.includes(".00") ?
          c.value.toLocaleString("en-IN",{minimumFractionDigits:2,maximumFractionDigits:2}) : c.text;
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
    $("status").textContent="Checking columns and data types…";
    const book=new ExcelJS.Workbook();
    let prev, sheet, signature, warnings=0, repairs=0;
    const kinds=new Set();
    const problems=[];
    function add(raw,n) {
      const data=analyze(raw);
      warnings+=data.warnings;
      repairs+=data.repairs;
      kinds.add(data.kind);
      const sig=JSON.stringify(data.headings);
      if(!sheet||split) sheet=book.addWorksheet(split?("Sheet "+n):"Data");
      if(!split && signature && sig!==signature) warnings++;
      for(const issue of writePage(sheet,data,!split && signature===sig)) problems.push(issue);
      signature=sig;
    }
    if(!/\.pdf$/i.test(file.name)) {
      (await readGrids(file)).forEach((grid,i)=>add(grid,i+1));
    } else {

      job=pdfjsLib.getDocument({data:new Uint8Array(await file.arrayBuffer()),isEvalSupported:false,
        disableFontFace:true, useSystemFonts:true, isOffscreenCanvasSupported:false});
      job.onPassword=(callback,reason)=>{
        const pw=prompt(reason===2?"Incorrect password. Try again":"Enter PDF password");
        if(pw===null) job.destroy(); else callback(pw);
      };
      const pdf=await job.promise;
      for(let n=1;n<=pdf.numPages;n++){
        $("status").textContent="Reading page "+n+" of "+pdf.numPages+"…";
        const page=await pdf.getPage(n);
        const rows=lines((await page.getTextContent()).items,page.getViewport({scale:1}));
        if(!rows.length) throw new Error("Page "+n+" has no readable text. Use an office OCR tool before converting. No partial file was created.");
        const data=pageTable(rows,prev);
        add(data,n);
        prev=data.headings ? data.anchor : undefined;
        page.cleanup();
      }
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
    $("save").download=file.name.replace(/\.[^.]+$/,"")+(/\.xlsx$/i.test(file.name)?"-clean.xlsx":".xlsx");
    $("convert").hidden=true;
    $("save").hidden=false;
    $("status").textContent=[...kinds].join(", ")+" · "+book.worksheets.length+" sheet"+(book.worksheets.length===1?"":"s")+
      (repairs?" · "+repairs+" joined date fields separated":"")+
      (problems.length?"\nUnreadable amount or balance mismatch. Check highlighted Excel cells in "+problems.slice(0,4).join(", ")+".":"")+
      (warnings?"\nCheck column alignment and dates before using this workbook.":"\nCheck the preview against your source.");
  } catch(e) {
    $("status").textContent=/^(Page |Input )/.test(e.message) ? e.message : "Could not read this file. Check its format or password.";
    console.error(e.name);
  } finally {
    working=false;
    document.querySelectorAll("button,input").forEach(e=>e.disabled=false);
    if(job) job.destroy();
  }
};
