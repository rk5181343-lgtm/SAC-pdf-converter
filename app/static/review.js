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
    function select(row, button) {
      list.querySelector("[aria-current]")?.removeAttribute("aria-current");
      button.setAttribute("aria-current", "true");
      detail.replaceChildren(el("h3", {text: "Source row " + row[0] + " · Page " + (row[1] || "unknown")}),
        el("p", {text: row[7], class: issue(row) ? "audit-alert" : ""}));
      data.columns.forEach((label, i) => {
        if (i < 2 || i === 7) return;
        detail.append(el("p", {}, [el("strong", {text: label + "  "}), String(row[i] ?? "—")]));
      });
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

fetch("/api/session").then(r => r.json()).then(info => {
  $("access-note").textContent = info.authenticated ?
    "Signed in as " + info.role + ". All accounts share this library." :
    "Sign-in is disabled. Keep this workspace private.";
  if (info.authenticated) document.querySelector(".tabs").append(
    el("form", {method: "post", action: "/logout"}, [el("button", {class: "tab", text: "Sign out"})]));
}).catch(() => { $("access-note").textContent = "Unable to verify access settings."; });
