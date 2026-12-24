// Recognize date prefixes only in date columns or repeated transaction-like rows.
const dateLabel = /\b(?:(?:txn|tran|trans|transaction|posting|posted|value|entry)\s*)?date\b/i;
const narrative = /^(?:transaction(?:\s+(?:details|description|particulars|remarks))?|description|particulars|narration|details|remarks|memo|narrative)$/i;
const amountLabel = /\b(?:debit|credit|balance|amount|withdrawals?|deposits?|dr|cr)\b/i;
const datePrefix = /^(\d{4}[-/.]\d{1,2}[-/.]\d{1,2}|\d{1,2}[-/.]\d{1,2}[-/.](?:\d{4}|\d{2})|\d{1,2}[ ./-]?(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Oct|Nov|Dec)[a-z]*[ ./-]?(?:\d{4}|\d{2}))(?=\D|$)(?:[ T]+\d{1,2}:\d{2}(?::\d{2})?(?:\s*[AP]M)?)?/i;
function splitDate(text) {
  if (typeof text!=="string") return null;
  const s=text.trim(), match=datePrefix.exec(s);
  if (!match) return null;
  return [match[0],s.slice(match[0].length).trim()];
}
function splitHeading(cell) {
  const m=/^((?:(?:txn|tran|trans|transaction|posting|posted|value|entry)\s*)?date)\s*(.+)$/i.exec(cell.text);
  if(!m || !narrative.test(m[2])) return [cell];
  const x=cell.x+(cell.end-cell.x)*m[1].length/cell.text.length;
  return [{...cell,text:m[1],end:x},{...cell,text:m[2],x}];
}
function analyze(table) {
  const {body,headings}=table;
  let repairs=table.repairs||0, warnings=0;
  if(headings) {
    for(let i=0;i<headings.length;i++) {
      if(!dateLabel.test(headings[i])) continue;
      const containsText=body.some(row=>splitDate(row[i])?.[1]);
      if(!dateOrder(table) && body.some(row=>dateParts(splitDate(row[i])?.[0]))) warnings++;
      if(!containsText) continue;
      const isNarration=narrative.test(headings[i+1]);
      const nextDate=dateLabel.test(headings[i+1]);
      if (!isNarration && !nextDate && headings.some(h=>amountLabel.test(h))) {
        headings.splice(i+1,0,"Description");
        for(const row of body) row.splice(i+1,0,"");
      }
      for(const row of body) {
        const pair=splitDate(row[i]);
        if(!pair?.[1]) continue;
        if(nextDate && (!splitDate(pair[1]) || row[i+1])) { warnings++; continue; }
        if(!nextDate && !narrative.test(headings[i+1])) {warnings++;continue;}
        row[i]=pair[0];
        row[i+1]=[pair[1],row[i+1]].filter(Boolean).join(" ");
        repairs++;
      }
    }
    const d=headings.findIndex(h=>dateLabel.test(h));
    const desc=headings.findIndex(h=>narrative.test(h));
    const financial=headings.some(h=>amountLabel.test(h));
    if(d>=0 && desc>=0 && financial) {
      for(let i=body.length-1;i>0;i--) {
        const row=body[i], prev=body[i-1];
        if(row[desc] && row.every((s,k)=>k===desc || s==="") &&
           (splitDate(prev[d]) || prev[d] instanceof Date) && prev[desc] &&
           !/^(?:total|closing|opening|page|statement|this is)/i.test(row[desc])) {
          prev[desc]+=" "+row[desc];
          body.splice(i,1);
        }
      }
    }
    for(const row of body) {
      if(d>=0 && row[d] && !(row[d] instanceof Date) && !splitDate(row[d]) &&
         !/balance|total|forward/i.test(row[d])) warnings++;
    }
    table.kind=financial && d>=0 ? "Transaction table" :
      headings.some(h=>/invoice|price|qty|quantity/i.test(h)) ? "Item table" : "Table";
  } else {
    const joined=body.filter(row=>splitDate(row[0])?.[1] && row.slice(1).some(v=>/\d/.test(v)));
    if(joined.length && joined.length>=body.length/2 &&
       joined.some(row=>/[a-z]/i.test(splitDate(row[0])[1]))) {
      for(const row of body) {
        const pair=splitDate(row[0]);
        if(pair?.[1]) repairs++;
        row.splice(0,1,...(pair||["",row[0]]));
      }
      table.kind="Dated rows";
    } else table.kind="Unlabelled rows";
    warnings++;
  }
  return {...table,repairs,warnings};
}

function parseCSV(text) {
  const rows=[];
  let quoted=false, field="", row=[];
  for(let i=0;i<text.length;i++) {
    const c=text[i];
    if(c==='"') {
      if(quoted && text[i+1]==='"') {field+='"';i++;}
      else quoted=!quoted;
    } else if(!quoted && c===',') {row.push(field);field="";}
    else if(!quoted && (c==='\r'||c==='\n')) {
      row.push(field);rows.push(row);row=[];field="";
      if(c==='\r' && text[i+1]==='\n') i++;
    } else field+=c;
  }
  if(quoted) throw new Error("Input has an unfinished CSV quote.");
  if(field || row.length) rows.push([...row,field]);
  return rows;
}
function gridTable(rows) {
  rows=rows.filter(r=>r.some(v=>v!==""));
  if(!rows.length) throw new Error("Input has no readable rows.");
  const width=rows.reduce((n,r)=>Math.max(n,r.length),0);
  for(const row of rows) while(row.length<width) row.push("");
  const first=rows[0].map(v=>String(v).trim());
  const parts=first.map(text=>splitHeading({text,x:0,end:1}));
  if(first.filter(v=>heading.test(v)).length<2 && !parts.some(p=>p.length>1))
    return {body:rows};
  const headings=parts.flat().map(c=>c.text);
  const body=rows.slice(1);
  for(let i=parts.length-1;i>=0;i--){
    const p=parts[i];
    if(p.length>1) for(const row of body) row.splice(i+1,0,"");
  }
  return {body,headings};
}
async function readGrids(file) {
  if(/\.csv$/i.test(file.name)) return [gridTable(parseCSV(await file.text()))];
  const source=new ExcelJS.Workbook();
  await source.xlsx.load(await file.arrayBuffer());
  const result=[];
  for(const ws of source.worksheets) {
    if(ws.state!=="visible") continue;
    const rows=[];
    ws.eachRow(row=>{
      const cells=[];
      row.eachCell({includeEmpty:true},cell=>{
        let v=cell.value;
        if(cell.isMerged && cell.master!==cell) v="";
        if(v && typeof v==="object" && !(v instanceof Date)) {
          if(cell.type===ExcelJS.ValueType.Formula) {
            if(cell.result==null) throw new Error("Input contains formulas without saved results. Save a values-only copy first.");
            v=cell.result;
          } else v=cell.text;
        }
        if(v && typeof v==="object" && !(v instanceof Date)) v=cell.text;
        cells.push(v??"");
      });
      rows.push(cells);
    });
    if(rows.length) result.push(gridTable(rows));
  }
  if(!result.length) throw new Error("Input has no visible data sheets.");
  return result;
}
