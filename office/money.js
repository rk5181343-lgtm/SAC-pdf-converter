// Direction flags and reference numbers are not monetary amounts.
function moneyRole(label) {
  if (!label || /\b(?:date|ref|reference|number|code|id)\b/i.test(label)) return "";
  if (/\b(?:bal|balance)\b/i.test(label)) return "balance";
  const debit=/\b(?:debits?|dr|withdrawals?|withdrawn|paid out|money out)\b/i.test(label);
  const credit=/\b(?:credits?|cr|deposits?|deposited|paid in|money in)\b/i.test(label);
  if(debit && credit) return "";
  if(debit) return "debit";
  if(credit) return "credit";
  return /\b(?:amt|amount|total|price|tax|cost|rate|sales|paid|due)\b/i.test(label) ? "amount" : "";
}

function readMoney(raw) {
  if(typeof raw==="number") return raw;
  if(typeof raw!=="string") return null;
  let s=raw.trim().replace(/−/g,"-");
  const wrapped=s.startsWith("(") && s.endsWith(")");
  if(wrapped) s=s.slice(1,-1).trim();
  const match=/^([+-]?)\s*(?:₹|Rs\.?|INR|USD|[$€£])?\s*([+-]?)\s*((?:\d+|\d{1,3}(?:,\d{3})+|\d{1,2}(?:,\d{2})+,\d{3})(?:\.\d{1,2})?)\s*(-|Dr\.?|Cr\.?)?$/i.exec(s);
  if(!match || match[3].replace(/\D/g,"").length>15) return null;
  const signs=[match[1],match[2],match[4],wrapped?"-":""].filter(Boolean);
  if(signs.length>1) return null;
  return Number(match[3].replaceAll(",",""))*(/^(?:-|dr)/i.test(signs[0]||"")?-1:1);
}

// A large right-aligned value may start well before its column heading.
// Compare corresponding edges and centres instead of requiring a left indent.
function amountColumn(cell, anchor) {
  if(readMoney(cell.text)===null && !/^[-—–]$/.test(cell.text)) return -1;
  let best=-1, distance=Infinity;
  anchor.forEach((a,i)=>{
    const delta=Math.min(Math.abs(cell.x-a.x), Math.abs(cell.end-a.end),
      Math.abs(cell.x+cell.end-a.x-a.end)/2);
    if(delta<distance) {
      distance=delta;
      best=i;
    }
  });
  return best>=0 && moneyRole(anchor[best].text) ? best : -1;
}

function checkAmounts(sheet, first, labels, repeat) {
  if(!labels) return [];
  const roles=labels.map(moneyRole);
  const indexes=roles.map((role,i)=>role?i+1:0).filter(Boolean);
  const balance=roles.indexOf("balance")+1;
  const debit=roles.indexOf("debit")+1;
  const credit=roles.indexOf("credit")+1;
  const amount=roles.indexOf("amount")+1;
  const issues=[];
  const cents=n=>Math.round(n*100);
  const isEmpty=v=>v==null || /^[-—–]$/.test(v);
  const unique=role=>roles.filter(r=>r===role).length===1;
  const split=unique("debit") && unique("credit");
  const signed=!debit && !credit && unique("amount") &&
    !labels.some(h=>/dr\s*\/\s*cr|cr\s*\/\s*dr|debit\s*\/\s*credit|direction/i.test(h));
  const prior=repeat && balance && first>1 ? sheet.getRow(first-1).getCell(balance).value : null;
  let previous=typeof prior==="number" ? cents(prior) : null;
  for(let i=first;i<=sheet.rowCount;i++) {
    const row=sheet.getRow(i);
    const get=col=>col ? row.getCell(col).value : null;
    let issue=indexes.some(col=>!isEmpty(get(col)) && typeof get(col)!=="number");
    const current=get(balance);
    if(typeof current==="number" && previous!==null && unique("balance") && (split||signed) && !issue) {
      const out=get(debit), incoming=get(credit), movement=get(amount);
      if(split && (!isEmpty(out)||!isEmpty(incoming))) {
        const dr=isEmpty(out)?0:Math.abs(cents(out));
        const cr=isEmpty(incoming)?0:Math.abs(cents(incoming));
        issue=Boolean(dr && cr) || previous+cr-dr!==cents(current);
      } else if(signed && typeof movement==="number") {
        issue=previous+cents(movement)!==cents(current);
      }
    }
    previous=typeof current==="number"?cents(current):null;
    if(issue) {
      issues.push(sheet.name+" row "+i);
      for(const col of indexes) {
        row.getCell(col).fill={type:"pattern",pattern:"solid",fgColor:{argb:"FFFFE3A6"}};
      }
    }
  }
  return issues;
}
