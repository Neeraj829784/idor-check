// The form keeps disposable credentials out of URLs and browser storage.
"use strict";
const accounts = document.querySelector("#accounts");
const endpoints = document.querySelector("#endpoints");
const run = document.querySelector("#run");
const permission = document.querySelector("#permission");
const error = document.querySelector("#error");
const addAccount = document.querySelector("#add-account");
const addEndpoint = document.querySelector("#add-endpoint");
const explanations = {
  pass: "The other account was denied access.",
  potential_idor: "Both accounts received the same private invoice.",
  inconclusive: "The responses could not establish who has access."
};

// Copy a trusted template so user input is never interpreted as markup.
function addCard(container, template) {
  const card = document.querySelector(template).content.firstElementChild.cloneNode(true);
  container.append(card);
  card.querySelector("button").onclick = () => {
    card.remove();
    refreshOwners();
  };
  return card;
}

// The lab has exactly two identities. Removing one lets you add it back.
function createAccount(name) {
  const card = addCard(accounts, "#account");
  const input = card.querySelector(".name");
  input.value = name;
  input.oninput = refreshOwners;
  refreshOwners();
}

// Keep the same selected account even while its display name changes.
function refreshOwners() {
  addAccount.disabled = accounts.childElementCount >= 2;
  addEndpoint.disabled = endpoints.childElementCount >= 24;
  for (const select of endpoints.querySelectorAll("select")) {
    const previous = select.selectedIndex;
    select.replaceChildren();
    for (const input of accounts.querySelectorAll(".name")) {
      select.add(new Option(input.value, input.value));
    }
    if (previous >= 0 && previous < select.length) select.selectedIndex = previous;
  }
}

// Supply sensible defaults for the three seeded lab invoices.
function createEndpoint(id, owner, shared) {
  const card = addCard(endpoints, "#endpoint");
  card.querySelector(".number").value = id;
  card.querySelector("input[type=checkbox]").checked = shared;
  refreshOwners();
  if (owner) card.querySelector("select").value = owner;
}

// Collect only the fields needed by this one run.
function payload() {
  const data = {
    base_url: document.querySelector("#url").value.trim(),
    permission: permission.checked, accounts: [], endpoints: []
  };
  for (const card of accounts.children) {
    const password = card.querySelector("input[type=password]");
    data.accounts.push({name: card.querySelector(".name").value, token: password.value});
    password.value = "";
  }
  for (const card of endpoints.children) {
    data.endpoints.push({
      path: card.querySelector(".path").value,
      invoice_id: card.querySelector(".number").valueAsNumber,
      owner: card.querySelector("select").value,
      public: card.querySelector("input[type=checkbox]").checked
    });
  }
  return data;
}

// Use textContent for all values, including JSON that may resemble HTML.
function element(tag, text, style = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = style;
  return node;
}

// Give skipped requests a visible explanation beside the baseline.
function responsePanel(label, name, response) {
  const panel = document.createElement("div");
  panel.append(element("b", label + " · " + name + " · " + response.status));
  panel.append(element("pre", response.body));
  return panel;
}

// Native details support mouse and keyboard expansion without custom events.
function resultCard(row) {
  const card = document.createElement("details");
  const heading = document.createElement("summary");
  const label = row.result.replace("_", " ").toUpperCase();
  heading.append(element("span", label, "badge " + row.result), element("code", row.path));
  let reason = explanations[row.result];
  if (row.result === "pass" && row.other_response.status === 200) {
    reason = "Both accounts can read this public invoice as expected.";
  }
  heading.append(element("p", reason));
  const panels = element("div", "", "responses");
  panels.append(responsePanel("Owner", row.owner, row.owner_response));
  panels.append(responsePanel("Other", row.other, row.other_response));
  card.append(heading, panels);
  return card;
}

// Count only current results so an earlier run cannot affect the summary.
function display(rows) {
  const results = document.querySelector("#results");
  results.replaceChildren();
  const counts = {pass: 0, potential_idor: 0, inconclusive: 0};
  for (const row of rows) {
    counts[row.result]++;
    results.append(resultCard(row));
  }
  document.querySelector("#summary").textContent = rows.length + " total  ·  " +
    counts.pass + " pass  ·  " + counts.potential_idor + " potential IDOR  ·  " +
    counts.inconclusive + " inconclusive";
}

// Prevent double submissions even if the permission checkbox changes mid-run.
function updateButton() {
  run.disabled = !permission.checked || run.getAttribute("aria-busy") === "true";
}

// Only the same-origin backend handles lab requests. Never send tokens to the URL field.
async function submit(event) {
  event.preventDefault();
  if (run.disabled) return;
  run.setAttribute("aria-busy", "true");
  updateButton();
  error.textContent = "";
  document.querySelector("#summary").textContent = "";
  document.querySelector("#results").replaceChildren();
  try {
    const response = await fetch("/api/run", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload()), redirect: "error"
    });
    const data = await response.json();
    if (response.ok) display(data.results);
    else error.textContent = data.detail;
  } catch {
    error.textContent = "Cannot reach the UI server. Restart idor-check ui and try again.";
  } finally {
    run.setAttribute("aria-busy", "false");
    updateButton();
  }
}

addAccount.onclick = () => createAccount("");
addEndpoint.onclick = () => createEndpoint(1, "", false);
permission.onchange = updateButton;
document.querySelector("#form").onsubmit = submit;
createAccount("alice");
createAccount("bob");
createEndpoint(1, "alice", false);
createEndpoint(2, "bob", false);
createEndpoint(3, "alice", true);
updateButton();
