const state = {
  token: localStorage.getItem("et_token") || "",
  user: JSON.parse(localStorage.getItem("et_user") || "null"),
  categories: [],
  accounts: [],
};

const $ = (sel) => document.querySelector(sel);
const views = ["dashboard", "accounts", "import", "review", "budgets", "reports"];

async function api(path, options = {}) {
  const headers = { ...(options.headers || {}) };
  if (state.token) headers.Authorization = `Bearer ${state.token}`;
  if (options.body && !(options.body instanceof FormData)) {
    headers["Content-Type"] = "application/json";
    options.body = JSON.stringify(options.body);
  }
  const res = await fetch(path, { ...options, headers });
  if (!res.ok) {
    let detail = res.statusText;
    try {
      const data = await res.json();
      detail = data.detail || JSON.stringify(data);
    } catch (_) {}
    throw new Error(detail);
  }
  if (res.status === 204) return null;
  return res.json();
}

function setSession(token, user) {
  state.token = token;
  state.user = user;
  localStorage.setItem("et_token", token);
  localStorage.setItem("et_user", JSON.stringify(user));
}

function clearSession() {
  state.token = "";
  state.user = null;
  localStorage.removeItem("et_token");
  localStorage.removeItem("et_user");
}

function showAuth(show) {
  $("#authView").classList.toggle("hidden", !show);
  $("#nav").classList.toggle("hidden", show);
  views.forEach((v) => $(`#${v}View`).classList.add("hidden"));
}

function showView(name) {
  showAuth(false);
  views.forEach((v) => {
    $(`#${v}View`).classList.toggle("hidden", v !== name);
    const btn = document.querySelector(`#nav button[data-view="${v}"]`);
    if (btn) btn.classList.toggle("active", v === name);
  });
  const loaders = {
    dashboard: loadDashboard,
    accounts: loadAccounts,
    import: loadImport,
    review: loadReview,
    budgets: loadBudgets,
    reports: loadReports,
  };
  loaders[name]?.();
}

function money(v) {
  return Number(v || 0).toLocaleString(undefined, { style: "currency", currency: "USD" });
}

async function refreshMeta() {
  state.categories = await api("/api/categories");
  state.accounts = await api("/api/accounts");
}

$("#loginForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#authError").textContent = "";
  try {
    const fd = new FormData(e.target);
    const data = await api("/api/auth/login", {
      method: "POST",
      body: { email: fd.get("email"), password: fd.get("password") },
    });
    setSession(data.access_token, data.user);
    showView("dashboard");
  } catch (err) {
    $("#authError").textContent = err.message;
  }
});

$("#registerForm").addEventListener("submit", async (e) => {
  e.preventDefault();
  $("#authError").textContent = "";
  try {
    const fd = new FormData(e.target);
    const body = {
      email: fd.get("email"),
      password: fd.get("password"),
      full_name: fd.get("full_name"),
      role: fd.get("role"),
    };
    const ownerEmail = fd.get("household_owner_email");
    if (ownerEmail) body.household_owner_email = ownerEmail;
    const data = await api("/api/auth/register", { method: "POST", body });
    setSession(data.access_token, data.user);
    showView("dashboard");
  } catch (err) {
    $("#authError").textContent = err.message;
  }
});

$("#logoutBtn").addEventListener("click", () => {
  clearSession();
  showAuth(true);
});

document.querySelectorAll("#nav button[data-view]").forEach((btn) => {
  btn.addEventListener("click", () => showView(btn.dataset.view));
});

async function loadDashboard() {
  const el = $("#dashboardView");
  el.innerHTML = "<p class='muted'>Loading…</p>";
  try {
    await refreshMeta();
    const d = await api("/api/dashboard");
    const notes = (d.notifications || [])
      .slice(0, 5)
      .map((n) => `<div class="note"><strong>${n.title}</strong><div class="muted">${n.message}</div></div>`)
      .join("") || "<p class='muted'>No notifications</p>";
    const imports = (d.last_imports || [])
      .map((i) => `<tr><td>${i.filename}</td><td>${i.status}</td><td>${i.imported_count}/${i.skipped_count}</td></tr>`)
      .join("");
    const recurring = (d.recurring || [])
      .map((r) => `<tr><td>${r.merchant}</td><td>${money(r.typical_amount)}</td><td>${r.interval_days}d</td><td>${money(r.annualised_cost)}/yr</td></tr>`)
      .join("") || "<tr><td colspan='4' class='muted'>None detected yet</td></tr>";
    el.innerHTML = `
      <h1>Dashboard</h1>
      <p class="lede">${d.month} · signed in as ${state.user.full_name} (${state.user.role})</p>
      <div class="grid">
        <div class="stat"><div class="label">Spent</div><div class="value">${money(d.total_spent)}</div></div>
        <div class="stat"><div class="label">Income</div><div class="value">${money(d.total_income)}</div></div>
        <div class="stat"><div class="label">Budget total</div><div class="value">${money(d.total_budget)}</div></div>
        <div class="stat"><div class="label">Awaiting review</div><div class="value">${d.review_count}</div></div>
      </div>
      <h2>In-app notifications</h2>
      <div class="list">${notes}</div>
      <h2>Recurring</h2>
      <table><thead><tr><th>Merchant</th><th>Amount</th><th>Interval</th><th>Annual</th></tr></thead><tbody>${recurring}</tbody></table>
      <h2>Last imports</h2>
      <table><thead><tr><th>File</th><th>Status</th><th>Imported/Skipped</th></tr></thead><tbody>${imports || "<tr><td colspan='3' class='muted'>No imports yet</td></tr>"}</tbody></table>
    `;
  } catch (err) {
    el.innerHTML = `<p class="error">${err.message}</p>`;
  }
}

async function loadAccounts() {
  const el = $("#accountsView");
  const readOnly = state.user.role !== "ACCOUNT_HOLDER";
  try {
    await refreshMeta();
    const rows = state.accounts
      .map((a) => `<tr><td>${a.name}</td><td>${a.bank_name}</td><td>${a.account_type}</td><td>${a.statement_format}</td><td>${a.currency}</td></tr>`)
      .join("");
    const cats = state.categories.map((c) => `<li>${c.name}${c.is_default ? " · default" : ""}</li>`).join("");
    el.innerHTML = `
      <h1>Accounts & categories</h1>
      ${readOnly ? "<p class='muted'>Household Viewer — read only</p>" : ""}
      <table><thead><tr><th>Name</th><th>Bank</th><th>Type</th><th>Format</th><th>Currency</th></tr></thead><tbody>${rows || "<tr><td colspan='5' class='muted'>No accounts</td></tr>"}</tbody></table>
      ${readOnly ? "" : `
      <h2>Add account</h2>
      <form id="accountForm" class="stack">
        <label>Name <input name="name" required /></label>
        <label>Bank <input name="bank_name" required /></label>
        <label>Type
          <select name="account_type">
            <option>CHECKING</option><option>SAVINGS</option><option>CREDIT</option><option>CASH</option><option>OTHER</option>
          </select>
        </label>
        <label>Statement format
          <select name="statement_format"><option>CSV</option><option>EXCEL</option><option>PDF</option></select>
        </label>
        <label>PDF password (optional) <input name="pdf_password" /></label>
        <button type="submit">Save account</button>
      </form>
      <h2>Add category</h2>
      <form id="categoryForm" class="stack" style="max-width:320px">
        <label>Name <input name="name" required /></label>
        <button type="submit">Add category</button>
      </form>`}
      <h2>Categories</h2>
      <ul>${cats}</ul>
      <p id="accountsMsg" class="muted"></p>
    `;
    if (!readOnly) {
      $("#accountForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        const body = Object.fromEntries(fd.entries());
        if (!body.pdf_password) delete body.pdf_password;
        try {
          await api("/api/accounts", { method: "POST", body });
          $("#accountsMsg").textContent = "Account saved";
          loadAccounts();
        } catch (err) {
          $("#accountsMsg").textContent = err.message;
        }
      });
      $("#categoryForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api("/api/categories", { method: "POST", body: { name: fd.get("name") } });
          loadAccounts();
        } catch (err) {
          $("#accountsMsg").textContent = err.message;
        }
      });
    }
  } catch (err) {
    el.innerHTML = `<p class="error">${err.message}</p>`;
  }
}

async function loadImport() {
  const el = $("#importView");
  if (state.user.role !== "ACCOUNT_HOLDER") {
    el.innerHTML = "<h1>Import</h1><p class='muted'>Household Viewer cannot import statements.</p>";
    return;
  }
  await refreshMeta();
  const options = state.accounts.map((a) => `<option value="${a.id}">${a.name} (${a.statement_format})</option>`).join("");
  el.innerHTML = `
    <h1>Import statement</h1>
    <p class="lede">Upload CSV, Excel, or PDF. Duplicates are skipped.</p>
    <form id="importForm" class="stack" style="max-width:420px">
      <label>Account <select name="account_id" required>${options}</select></label>
      <label>File <input name="file" type="file" required /></label>
      <button type="submit">Upload & import</button>
    </form>
    <pre id="importResult" class="note" style="white-space:pre-wrap"></pre>
  `;
  if (!state.accounts.length) {
    $("#importResult").textContent = "Create an account first.";
    return;
  }
  $("#importForm").addEventListener("submit", async (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    const accountId = fd.get("account_id");
    const body = new FormData();
    body.append("file", fd.get("file"));
    try {
      const result = await api(`/api/accounts/${accountId}/import`, { method: "POST", body });
      $("#importResult").textContent = JSON.stringify(result, null, 2);
    } catch (err) {
      $("#importResult").textContent = err.message;
    }
  });
}

async function loadReview() {
  const el = $("#reviewView");
  try {
    await refreshMeta();
    const items = await api("/api/transactions/review");
    const catOpts = state.categories.map((c) => `<option value="${c.id}">${c.name}</option>`).join("");
    const readOnly = state.user.role !== "ACCOUNT_HOLDER";
    const rows = items
      .map(
        (t) => `<tr>
        <td>${t.tx_date}<div class="muted">${t.description}</div><div class="muted">${t.categoriser} · ${Math.round((t.confidence || 0) * 100)}%</div></td>
        <td>${money(t.amount)} ${t.direction}</td>
        <td>
          ${readOnly ? (t.category_id || "—") : `
          <div class="row-actions">
            <select data-cat="${t.id}">${catOpts}</select>
            <button data-accept="${t.id}">Accept</button>
            <button data-skip="${t.id}" class="ghost">Skip</button>
            <button data-rule="${t.id}" class="ghost">+ rule</button>
          </div>`}
        </td>
      </tr>`
      )
      .join("");
    el.innerHTML = `
      <h1>Review queue</h1>
      <p class="lede">${items.length} item(s) need attention</p>
      <table><thead><tr><th>Transaction</th><th>Amount</th><th>Action</th></tr></thead><tbody>${rows || "<tr><td colspan='3' class='muted'>Queue empty</td></tr>"}</tbody></table>
      <p id="reviewMsg" class="muted"></p>
    `;
    if (readOnly) return;
    el.querySelectorAll("[data-accept]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-accept");
        const cat = el.querySelector(`select[data-cat="${id}"]`).value;
        try {
          await api(`/api/transactions/${id}/category`, {
            method: "PUT",
            body: { category_id: Number(cat), remember_merchant: true },
          });
          loadReview();
        } catch (err) {
          $("#reviewMsg").textContent = err.message;
        }
      });
    });
    el.querySelectorAll("[data-skip]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        try {
          await api(`/api/transactions/${btn.getAttribute("data-skip")}/category`, {
            method: "PUT",
            body: { skip: true },
          });
          loadReview();
        } catch (err) {
          $("#reviewMsg").textContent = err.message;
        }
      });
    });
    el.querySelectorAll("[data-rule]").forEach((btn) => {
      btn.addEventListener("click", async () => {
        const id = btn.getAttribute("data-rule");
        const cat = Number(el.querySelector(`select[data-cat="${id}"]`).value);
        const tx = items.find((t) => String(t.id) === id);
        const pattern = prompt("Rule pattern to match in description", (tx?.merchant || tx?.description || "").slice(0, 24));
        if (!pattern) return;
        try {
          await api(`/api/transactions/${id}/category`, {
            method: "PUT",
            body: { category_id: cat, remember_merchant: true, create_rule_pattern: pattern },
          });
          loadReview();
        } catch (err) {
          $("#reviewMsg").textContent = err.message;
        }
      });
    });
  } catch (err) {
    el.innerHTML = `<p class="error">${err.message}</p>`;
  }
}

async function loadBudgets() {
  const el = $("#budgetsView");
  try {
    await refreshMeta();
    const month = new Date().toISOString().slice(0, 7);
    const rows = await api(`/api/budgets?month=${month}`);
    const readOnly = state.user.role !== "ACCOUNT_HOLDER";
    const table = rows
      .map((b) => {
        const cls = b.status === "OK" ? "" : b.status === "EXCEEDED" ? "bad" : "warn";
        return `<tr>
          <td>${b.category}</td>
          <td>${money(b.budget)}</td>
          <td>${money(b.spent)}</td>
          <td>${(b.utilisation * 100).toFixed(0)}%</td>
          <td>${money(b.projected)}</td>
          <td><span class="badge ${cls}">${b.status}</span></td>
        </tr>`;
      })
      .join("");
    const catOpts = state.categories.map((c) => `<option value="${c.id}">${c.name}</option>`).join("");
    el.innerHTML = `
      <h1>Budgets</h1>
      <p class="lede">Month ${month}</p>
      <table><thead><tr><th>Category</th><th>Budget</th><th>Spent</th><th>Utilisation</th><th>Projected</th><th>Status</th></tr></thead>
      <tbody>${table || "<tr><td colspan='6' class='muted'>No budgets set</td></tr>"}</tbody></table>
      ${readOnly ? "" : `
      <h2>Set / update budget</h2>
      <form id="budgetForm" class="stack" style="max-width:360px">
        <label>Category <select name="category_id">${catOpts}</select></label>
        <label>Amount <input name="amount" type="number" step="0.01" min="0.01" required /></label>
        <button type="submit">Save budget</button>
      </form>`}
      <p id="budgetMsg" class="muted"></p>
    `;
    if (!readOnly) {
      $("#budgetForm").addEventListener("submit", async (e) => {
        e.preventDefault();
        const fd = new FormData(e.target);
        try {
          await api(`/api/budgets/${fd.get("category_id")}?month=${month}`, {
            method: "PUT",
            body: { amount: Number(fd.get("amount")) },
          });
          loadBudgets();
        } catch (err) {
          $("#budgetMsg").textContent = err.message;
        }
      });
    }
  } catch (err) {
    el.innerHTML = `<p class="error">${err.message}</p>`;
  }
}

async function loadReports() {
  const el = $("#reportsView");
  el.innerHTML = `
    <h1>Reports</h1>
    <form id="reportForm" class="row-actions" style="margin-bottom:1rem">
      <label>Period <input name="period" value="${new Date().toISOString().slice(0, 7)}" /></label>
      <label>Type
        <select name="period_type">
          <option value="month">Month</option>
          <option value="quarter">Quarter</option>
          <option value="year">Year</option>
        </select>
      </label>
      <button type="submit" class="primary">Run</button>
    </form>
    <div id="reportBody" class="muted">Choose a period</div>
  `;
  const run = async (period, period_type) => {
    const body = $("#reportBody");
    body.textContent = "Loading…";
    try {
      const r = await api(`/api/reports?period=${encodeURIComponent(period)}&period_type=${period_type}`);
      const cats = (r.by_category || [])
        .map((c) => `<tr><td>${c.category}</td><td>${money(c.amount)}</td></tr>`)
        .join("");
      const share = (r.categoriser_share || [])
        .map((s) => `<tr><td>${s.categoriser}</td><td>${s.count}</td></tr>`)
        .join("");
      const trends = (r.trends || [])
        .map((t) => `<tr><td>${t.month}</td><td>${money(t.income)}</td><td>${money(t.spending)}</td></tr>`)
        .join("");
      const recurring = (r.recurring || [])
        .map((x) => `<tr><td>${x.merchant}</td><td>${money(x.typical_amount)}</td><td>${money(x.annualised_cost)}</td></tr>`)
        .join("");
      body.innerHTML = `
        <div class="grid">
          <div class="stat"><div class="label">Income</div><div class="value">${money(r.income)}</div></div>
          <div class="stat"><div class="label">Spending</div><div class="value">${money(r.spending)}</div></div>
          <div class="stat"><div class="label">Savings</div><div class="value">${money(r.savings)}</div></div>
        </div>
        <h2>By category</h2>
        <table><thead><tr><th>Category</th><th>Amount</th></tr></thead><tbody>${cats || "<tr><td colspan='2' class='muted'>None</td></tr>"}</tbody></table>
        <h2>Trends</h2>
        <table><thead><tr><th>Month</th><th>Income</th><th>Spending</th></tr></thead><tbody>${trends}</tbody></table>
        <h2>Categoriser share</h2>
        <table><thead><tr><th>Step</th><th>Count</th></tr></thead><tbody>${share}</tbody></table>
        <h2>Subscriptions / recurring</h2>
        <table><thead><tr><th>Merchant</th><th>Typical</th><th>Annual</th></tr></thead><tbody>${recurring || "<tr><td colspan='3' class='muted'>None</td></tr>"}</tbody></table>
      `;
    } catch (err) {
      body.innerHTML = `<p class="error">${err.message}</p>`;
    }
  };
  $("#reportForm").addEventListener("submit", (e) => {
    e.preventDefault();
    const fd = new FormData(e.target);
    run(fd.get("period"), fd.get("period_type"));
  });
  run(new Date().toISOString().slice(0, 7), "month");
}

async function boot() {
  if (!state.token) {
    showAuth(true);
    return;
  }
  try {
    state.user = await api("/api/auth/me");
    localStorage.setItem("et_user", JSON.stringify(state.user));
    showView("dashboard");
  } catch (_) {
    clearSession();
    showAuth(true);
  }
}

boot();
