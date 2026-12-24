"use strict";

async function reviewStatement(doc) {
  const dialog = el("dialog", {class: "audit", "aria-label": "Statement review"});
  const close = el("button", {class: "secondary", text: "Close", onclick: () => dialog.close()});
  const title = el("h2", {text: doc.filename});
  const toolbar = el("div", {class: "audit-bar"}, [title, close]);
  const message = el("p", {text: "Reading workbook…"});
  dialog.append(toolbar, message);
  dialog.onclose = () => dialog.remove();
  document.body.append(dialog);
  dialog.showModal();
  try {
    const response = await fetch(doc.download_url.replace("/download", "/export/review"));
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || "Review unavailable");
    const search = el("input", {type: "search", placeholder: "Find amount, date or text", "aria-label": "Search transactions"});
    const only = el("input", {type: "checkbox"});
    const list = el("div", {class: "audit-list"});
    const detail = el("section", {class: "audit-detail"});
    const issue = row => !["Agrees", "opening", "closing"].includes(row[7]);
    only.checked = data.rows.some(issue);
    toolbar.insertBefore(search, close);
    toolbar.insertBefore(el("label", {}, [only, " Exceptions only"]), close);
    dialog.append(el("div", {class: "audit-panes"}, [list, detail]));
    const ledger = el("input", {type: "file", accept: ".csv", required: true});
    const days = el("input", {type: "number", min: "0", max: "7", value: "0"});
    const run = el("button", {class: "secondary", text: "Download reconciliation"});
    const note = el("p", {"aria-live": "polite"});
    const form = el("form", {class: "audit-bar"}, [ledger, el("label", {}, ["Days ± ", days]), run]);
    dialog.append(el("details", {}, [
      el("summary", {text: "Reconcile against a ledger CSV"}),
      el("p", {text: "UTF-8 columns Date, Amount, Reference (optional). Use DD/MM/YYYY and signed amounts, positive for deposits. Suggestions require manual approval. The ledger is processed on the server without adding it to the library."}),
      form, note]));
    form.onsubmit = async event => {
      event.preventDefault();
      run.disabled = true;
      note.textContent = "Comparing transactions…";
      try {
        const body = new FormData();
        body.append("ledger", ledger.files[0]);
        body.append("days", days.value);
        const result = await fetch(doc.download_url.replace("/download", "/reconcile"), {method: "POST", body});
        if (!result.ok) throw new Error((await result.text()).slice(0, 200));
        const url = URL.createObjectURL(await result.blob());
        el("a", {href: url, download: "Reconciliation.xlsx"}).click();
        setTimeout(() => URL.revokeObjectURL(url), 30000);
        note.textContent = "Check all suggestions in the downloaded workbook.";
      } catch (error) {
        note.textContent = error.message;
      } finally {
        run.disabled = false;
      }
    };
    const decisions = {};
    const saveCopy = el("button", {class: "secondary", text: "Export reviewed copy", disabled: true});
    const notice = el("p", {text: "Changes stay in this dialog until exported. Reconciliation uses the original workbook.", "aria-live": "polite"});
    toolbar.insertBefore(saveCopy, close);
    dialog.insertBefore(notice, message);
    saveCopy.onclick = async () => {
      try {
        const res = await fetch(doc.download_url.replace("/download", "/decisions"), {
          method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(decisions)});
        if (!res.ok) throw new Error((await res.json()).error || "Export failed");
        const href = URL.createObjectURL(await res.blob());
        el("a", {href, download: "Reviewed movements.xlsx"}).click();
        setTimeout(() => URL.revokeObjectURL(href), 30000);
        notice.textContent = "Review copy downloaded. Original workbook unchanged.";
      } catch (error) { notice.textContent = error.message; }
    };
    function select(row, button) {
      list.querySelector("[aria-current]")?.removeAttribute("aria-current");
      button.setAttribute("aria-current", "true");
      detail.replaceChildren(el("h3", {text: "Source row " + row[0] + " · Page " + (row[1] || "unknown")}),
        el("p", {text: row[7], class: issue(row) ? "audit-alert" : ""}));
      data.columns.forEach((label, i) => {
        if (i < 2 || i === 7) return;
        detail.append(el("p", {}, [el("strong", {text: label + "  "}), String(row[i] ?? "—")]));
      });
      const edit = decisions[row[0]] || {};
      const field = (label, key) => el("input", {placeholder: label, "aria-label": label,
        value: edit[key] || "", maxlength: key === "note" ? 500 : 17});
      const movement = field("Signed movement", "movement");
      movement.disabled = ["opening", "closing"].includes(row[7]);
      const balance = field("Balance", "balance");
      const reason = field("Review note (required)", "note");
      reason.required = true;
      const editor = el("form", {class: "audit-bar"}, [
        el("span", {text: "Leave amounts blank to keep the original values."}), movement, balance,
        reason, el("button", {class: "secondary", text: "Save decision"})]);
      editor.onsubmit = event => {
        event.preventDefault();
        decisions[row[0]] = {movement: movement.value.trim(), balance: balance.value.trim(), note: reason.value.trim()};
        saveCopy.disabled = false;
        notice.textContent = Object.keys(decisions).length + " decisions saved in this dialog. Export before closing.";
        button.setAttribute("data-reviewed", "true");
      };
      if (decisions[row[0]]) button.setAttribute("data-reviewed", "true");
      detail.append(editor);
      if (doc.meta.source_id && row[1]) {
        const page = el("img", {alt: "PDF page " + row[1],
          src: "/api/documents/" + doc.meta.source_id + "/thumb/" + row[1]});
        page.onerror = () => page.replaceWith("Page preview unavailable. Check the original PDF.");
        detail.append(page);
      }
      detail.scrollTop = 0;
    }
    function render() {
      const rows = data.rows.filter(row => (!only.checked || issue(row)) &&
        row.join(" ").toLowerCase().includes(search.value.toLowerCase()));
      message.textContent = rows.length + " of " + data.rows.length + " rows · " +
        data.rows.filter(issue).length + " exceptions. Check the original PDF before posting.";
      list.replaceChildren();
      detail.replaceChildren();
      let start = 0;
      function more() {
        for (const row of rows.slice(start, start + 100)) {
          const button = el("button", {class: issue(row) ? "audit-alert" : "",
            text: [row[2] || "Undated", row[3] ?? "—", row[7]].join("  ·  "),
            onclick: () => select(row, button)});
          list.append(button);
          if (!start && list.childElementCount === 1) select(row, button);
        }
        start += 100;
        if (start < rows.length) list.append(el("button", {text: "Show more", onclick(e) {
          e.currentTarget.remove();
          more();
        }}));
      }
      more();
    }
    search.oninput = only.onchange = render;
    render();
  } catch (err) {
    message.textContent = err.message;
  }
}

const workspaceReady = fetch("/api/session").then(r => r.json()).then(info => {
  if (info.error) throw new Error(info.error);
  if (info.authenticated) {
    const select = el("select", {name: "client", "aria-label": "Client library"});
    for (const name of info.clients) {
      const option = el("option", {value: name, text: name || "Original shared library"});
      option.selected = name === info.client;
      select.append(option);
    }
    select.disabled = info.clients.length < 2;
    const chooser = el("form", {class: "audit-bar", method: "post", action: "/workspace"},
      [el("label", {}, ["Client library  ", select])]);
    if (!select.disabled) chooser.append(el("button", {class: "secondary", text: "Switch"}));
    document.querySelector("main").prepend(chooser);
  }
  $("access-note").textContent = info.authenticated ?
    "Signed in as " + info.role + ". Access is shared within the selected library." :
    "Sign-in is disabled. Keep this workspace private.";
  if (info.authenticated) document.querySelector(".tabs").append(
    el("form", {method: "post", action: "/logout"}, [el("button", {class: "tab", text: "Sign out"})]));
  return info.client;
}).catch(() => { $("access-note").textContent = "Unable to verify access settings."; });

function setTheme(dark) {
  document.documentElement.classList.toggle("dark", dark);
  $("theme").textContent = dark ? "Light mode" : "Dark mode";
  $("theme").setAttribute("aria-pressed", String(dark));
}
try { setTheme(localStorage.getItem("sac-theme") === "dark"); } catch { setTheme(false); }
$("theme").onclick = () => {
  const dark = !document.documentElement.classList.contains("dark");
  setTheme(dark);
  try { localStorage.setItem("sac-theme", dark ? "dark" : "light"); } catch {}
};
