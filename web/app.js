// The form keeps disposable credentials out of URLs and browser storage.
"use strict";
const accounts = document.querySelector("#accounts");
const endpoints = document.querySelector("#endpoints");
const run = document.querySelector("#run");
const permission = document.querySelector("#permission");
const error = document.querySelector("#error");
const addAccount = document.querySelector("#add-account");
const addEndpoint = document.querySelector("#add-endpoint");
const ordersDemo = document.querySelector("#orders-demo");
const lab = document.querySelector("#url");
let inOrdersDemo = false;
const orderOwners = ["maya", "noah", "zoe"];
const explanations = {
  pass: "The other account was denied access.",
  potential_idor: "Both accounts received the same private record.",
  inconclusive: "The responses could not establish who has access."
};

// Copy a trusted template so user input is never interpreted as markup.
function addCard(container, template) {
  const card = document.querySelector(template).content.firstElementChild.cloneNode(true);
  container.append(card);
  card.querySelector("button").onclick = () => {
    card.remove();
    updateCaseButton();
    updateEndpointOwners();
  };
  return card;
}

// Return the current list of account names from the form, ignoring blanks.
function accountNames() {
  return [...accounts.querySelectorAll(".name")].map(input => input.value.trim()).filter(Boolean);
}

// Add an account row. In the orders demo every account is a simulated reader.
function createAccount(name, isSimulated) {
  const card = addCard(accounts, "#account");
  const input = card.querySelector(".name");
  input.value = name;
  input.oninput = updateEndpointOwners;
  card.querySelector("input[type=password]").placeholder = isSimulated ? "Not needed" : "Bearer token";
  if (isSimulated) {
    card.classList.add("simulated");
    input.pattern = "[A-Za-z0-9]+";
    if (orderOwners.includes(name)) {
      input.readOnly = true;
      card.querySelector(".remove").hidden = true;
    }
    card.querySelector("input[type=password]").closest("label").remove();
  }
  updateEndpointOwners();
}

// Disable the add-endpoint button when the maximum number of cases is reached.
function updateCaseButton() {
  addEndpoint.disabled = endpoints.childElementCount >= 24;
  addEndpoint.textContent = endpoints.childElementCount ? "+ Add case" : "+ Add first case";
}

// Refresh every endpoint owner dropdown so it always matches the account list.
function updateEndpointOwners() {
  const names = accountNames();
  for (const card of endpoints.children) {
    const select = card.querySelector("select");
    const current = select.value;
    select.replaceChildren();
    let matched = false;
    for (const name of names) {
      select.add(new Option(name, name));
      if (name === current) matched = true;
    }
    select.value = matched ? current : (names[0] || "");
  }
}

// Add an endpoint row with an editable path template and owner taken from accounts.
function createEndpoint(pathTemplate, resourceId, owner, isPublic) {
  const card = addCard(endpoints, "#endpoint");
  const number = card.querySelector(".number");
  const select = card.querySelector("select");
  card.querySelector(".path").value = pathTemplate;
  number.value = resourceId;
  card.querySelector("input[type=checkbox]").checked = isPublic;
  for (const name of accountNames()) select.add(new Option(name, name));
  select.value = accountNames().includes(owner) ? owner : accountNames()[0];
  updateCaseButton();
}

// Reset the form for a generic network target with editable templates.
function resetNetworkForm() {
  accounts.replaceChildren();
  endpoints.replaceChildren();
  permission.checked = false;
  updateButton();
  error.textContent = "";
  document.querySelector("#summary").textContent = "";
  document.querySelector("#results").replaceChildren(empty.cloneNode(true));
  addAccount.hidden = false;
  document.querySelector(".hint").textContent =
    "Use disposable lab tokens. The form clears them when you submit.";
  createAccount("alice", false);
  createAccount("bob", false);
  createEndpoint("/invoices/{id}", "1", "alice", false);
  createEndpoint("/invoices/{id}", "2", "bob", false);
  createEndpoint("/invoices/{id}", "3", "alice", true);
}

// Reset the form for the fixed in-memory orders demo.
function resetOrdersForm() {
  accounts.replaceChildren();
  endpoints.replaceChildren();
  permission.checked = false;
  updateButton();
  error.textContent = "";
  document.querySelector("#summary").textContent = "";
  document.querySelector("#results").replaceChildren(empty.cloneNode(true));
  addAccount.hidden = false;
  document.querySelector(".hint").textContent = "Three simulated owners. Add readers using unique letters and digits.";
  for (const name of orderOwners) createAccount(name, true);
  createEndpoint("/orders/{id}", "1", "maya", false);
  createEndpoint("/orders/{id}", "2", "noah", false);
  createEndpoint("/orders/{id}", "3", "zoe", false);
  // The simulation has fixed owners, paths and visibility.
  for (const field of endpoints.querySelectorAll("input, select, button")) {
    field.disabled = true;
  }
}

// Order simulations never need a network destination or a bearer token.
function ordersPayload() {
  const readers = [];
  const numbers = [];
  for (const name of accounts.querySelectorAll(".name")) readers.push(name.value);
  for (const id of endpoints.querySelectorAll(".number")) numbers.push(Number(id.value));
  return {demo: "orders", readers, numbers, permission: permission.checked};
}

// Collect only the fields needed by this one run.
function payload() {
  if (inOrdersDemo) return ordersPayload();
  const data = {
    base_url: lab.value.trim(),
    permission: permission.checked, accounts: [], endpoints: []
  };
  for (const card of accounts.children) {
    const password = card.querySelector("input[type=password]");
    data.accounts.push({name: card.querySelector(".name").value, token: password ? password.value : ""});
    if (password) password.value = "";
  }
  for (const card of endpoints.children) {
    data.endpoints.push({
      path_template: card.querySelector(".path").value,
      resource_id: card.querySelector(".number").value,
      owner: card.querySelector("select").value,
      is_public: card.querySelector("input[type=checkbox]").checked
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
  heading.append(element("span", label, "badge " + row.result), element("code", row.label || row.path));
  let reason = explanations[row.result];
  if (row.result === "pass" && row.other_response.status === 200) {
    reason = "Both accounts can read this public resource as expected.";
  }
  heading.append(element("p", reason));
  const panels = element("div", "", "responses");
  panels.append(responsePanel("Owner", row.owner, row.owner_response));
  panels.append(responsePanel("Other", row.other, row.other_response));
  card.append(heading, panels);
  return card;
}

// Each reader gets a separate expandable line under the same order.
function orderCard(row) {
  const card = element("section", "", "order-card");
  card.append(element("code", row.path));
  for (const pair of row.comparisons) {
    card.append(resultCard({
      ...pair, label: pair.owner + " vs " + pair.other,
      owner_response: {status: pair.owner_status, body: pair.baseline},
      other_response: {status: pair.status, body: pair.body}
    }));
  }
  return card;
}

// Count comparisons, including every reader in a multi-user case.
function display(rows) {
  const results = document.querySelector("#results");
  results.replaceChildren();
  const counts = {pass: 0, potential_idor: 0, inconclusive: 0};
  let total = 0;
  for (const row of rows) {
    const pairs = row.comparisons || [row];
    for (const pair of pairs) counts[pair.result]++;
    total += pairs.length;
    results.append(row.comparisons ? orderCard(row) : resultCard(row));
  }
  document.querySelector("#summary").textContent = total + " comparisons  ·  " +
    counts.pass + " pass  ·  " + counts.potential_idor + " potential IDOR  ·  " +
    counts.inconclusive + " inconclusive";
}

// Prevent double submissions even if the permission checkbox changes mid-run.
function updateButton() {
  const busy = run.getAttribute("aria-busy") === "true";
  lab.disabled = busy;
  ordersDemo.disabled = busy;
  run.disabled = !permission.checked || busy;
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

const empty = document.querySelector(".empty");
addAccount.onclick = () => createAccount("", inOrdersDemo);
addEndpoint.onclick = () => createEndpoint("/invoices/{id}", "", "", false);
// Reset permission and discard credentials whenever the form changes modes.
ordersDemo.onclick = () => {
  inOrdersDemo = !inOrdersDemo;
  lab.value = inOrdersDemo ? "" : lab.defaultValue;
  lab.required = !inOrdersDemo;
  lab.readOnly = inOrdersDemo;
  lab.placeholder = inOrdersDemo ? "In-memory orders demo" : "";
  ordersDemo.textContent = inOrdersDemo ? "Exit demo" : "Orders demo";
  addEndpoint.hidden = inOrdersDemo;
  if (inOrdersDemo) resetOrdersForm();
  else resetNetworkForm();
};
permission.onchange = updateButton;
document.querySelector("#form").onsubmit = submit;
resetNetworkForm();
