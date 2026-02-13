/* app.js – KPI fetching, health check, refresh */

(function () {
  "use strict";

  const healthDot = document.getElementById("health-indicator");
  const projectInput = document.getElementById("project-id");
  const btnRefresh = document.getElementById("btn-refresh");

  // ---- Health check (also sets default project ID) ----
  async function checkHealth() {
    try {
      const res = await fetch("/api/health");
      const data = await res.json();
      healthDot.className = "health-dot " + (data.authenticated ? "health-dot--ok" : "health-dot--fail");
      healthDot.title = data.authenticated ? "Connected" : "Not authenticated";

      // Set project ID from backend default if the input is empty
      if (!projectInput.value && data.default_project_id) {
        projectInput.value = data.default_project_id;
      }
      return data;
    } catch (e) {
      healthDot.className = "health-dot health-dot--fail";
      healthDot.title = "Server unreachable";
      return null;
    }
  }

  // ---- KPI fetch ----
  async function fetchKPIs() {
    const pid = projectInput.value;
    if (!pid) return;
    try {
      const res = await fetch("/api/kpis/" + pid);
      if (!res.ok) throw new Error("HTTP " + res.status);
      const data = await res.json();
      renderKPIs(data);
    } catch (err) {
      console.error("KPI fetch failed:", err);
    }
  }

  function renderKPIs(data) {
    const kpis = data.kpis || {};

    // Pending review
    const pending = kpis.documents_pending_review || {};
    document.getElementById("kpi-pending-value").textContent = pending.value ?? "\u2014";
    document.getElementById("kpi-pending-desc").textContent = pending.description || "";

    // Overdue
    const overdue = kpis.overdue_document_reviews || {};
    document.getElementById("kpi-overdue-value").textContent = overdue.value ?? "\u2014";
    document.getElementById("kpi-overdue-desc").textContent = overdue.description || "";
    var overdueCard = document.getElementById("kpi-overdue");
    if ((overdue.value || 0) > 0) {
      overdueCard.classList.add("kpi-card--alert");
    } else {
      overdueCard.classList.remove("kpi-card--alert");
    }

    // Uploaded 24h
    const uploaded = kpis.documents_uploaded_24h || {};
    document.getElementById("kpi-uploaded-value").textContent = uploaded.value ?? "\u2014";
    document.getElementById("kpi-uploaded-desc").textContent = uploaded.description || "";

    // Timestamp
    if (data.timestamp) {
      var ts = new Date(data.timestamp);
      document.getElementById("kpi-timestamp").textContent = "Last updated: " + ts.toLocaleString();
    }
  }

  // ---- Events ----
  btnRefresh.addEventListener("click", function () {
    fetchKPIs();
    checkHealth();
  });

  // ---- Init: health first (gets project ID), then KPIs ----
  checkHealth().then(function () {
    fetchKPIs();
  });
})();
