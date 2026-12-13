const grid = document.querySelector("#materials-grid");
const searchInput = document.querySelector("#search-input");
const categoryFilter = document.querySelector("#category-filter");
const conditionFilter = document.querySelector("#condition-filter");
const totalCount = document.querySelector("#total-count");
const resultsLabel = document.querySelector("#results-label");
const emptyState = document.querySelector("#empty-state");
const clearFilters = document.querySelector("#clear-filters");
const detailDialog = document.querySelector("#detail-dialog");
const formDialog = document.querySelector("#form-dialog");
const toast = document.querySelector("#toast");
const projectError = document.querySelector("#project-error");
const scheduleText = document.querySelector("#schedule-text");
const scheduleFile = document.querySelector("#schedule-file");
let currentProject = null;
let currentOutcomes = [];
let currentObservations = [];
let currentTraining = {};
let searchTimeout;
let toastTimeout;

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (character) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[character]);
}

function formatQuantity(quantity) {
  return new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 }).format(quantity);
}

function conditionClass(condition) {
  return condition.toLowerCase().replaceAll(" ", "-");
}

function formatFactor(value) {
  return `${new Intl.NumberFormat("en-GB", { maximumFractionDigits: 2 }).format(value)}%`;
}

function parseCsv(text) {
  const rows = [];
  let row = [];
  let value = "";
  let inQuotes = false;
  const source = text.replace(/^\uFEFF/, "");
  for (let index = 0; index < source.length; index += 1) {
    const character = source[index];
    if (inQuotes) {
      if (character === '"' && source[index + 1] === '"') {
        value += '"';
        index += 1;
      } else if (character === '"') {
        inQuotes = false;
      } else {
        value += character;
      }
    } else if (character === '"' && value.length === 0) {
      inQuotes = true;
    } else if (character === ",") {
      row.push(value.trim());
      value = "";
    } else if (character === "\n" || character === "\r") {
      row.push(value.trim());
      value = "";
      if (row.some((cell) => cell)) rows.push(row);
      row = [];
      if (character === "\r" && source[index + 1] === "\n") index += 1;
    } else {
      value += character;
    }
  }
  if (inQuotes) throw new Error("The CSV has a quote that is not closed.");
  row.push(value.trim());
  if (row.some((cell) => cell)) rows.push(row);
  if (rows.length < 2) throw new Error("Add a header row and at least one material row.");

  const normalizeHeader = (header) => header.toLowerCase().trim().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "");
  const headers = rows[0].map(normalizeHeader);
  const findHeader = (aliases) => headers.findIndex((header) => aliases.includes(header));
  const materialIndex = findHeader(["material", "material_name", "product", "item"]);
  const quantityIndex = findHeader(["quantity", "qty", "amount"]);
  const unitIndex = findHeader(["unit", "units", "uom"]);
  const phaseIndex = findHeader(["phase", "work_package", "work_phase"]);
  const factorIndex = findHeader(["waste_factor_percent", "waste_percent", "waste_factor"]);
  if ([materialIndex, quantityIndex, unitIndex].some((index) => index < 0)) {
    throw new Error("Required CSV headers: material, quantity, unit. Optional: phase, waste_factor_percent.");
  }

  const materials = rows.slice(1).map((cells, rowIndex) => {
    const quantityText = (cells[quantityIndex] || "").replace(/,/g, "");
    const quantity = Number(quantityText);
    if (!cells[materialIndex] || !Number.isFinite(quantity) || quantity <= 0 || !cells[unitIndex]) {
      throw new Error(`CSV row ${rowIndex + 2}: add a material, positive quantity, and unit.`);
    }
    const material = {
      material: cells[materialIndex],
      quantity,
      unit: cells[unitIndex],
      phase: phaseIndex < 0 ? "" : (cells[phaseIndex] || ""),
    };
    if (factorIndex >= 0 && (cells[factorIndex] || "").trim()) {
      const factor = Number(cells[factorIndex]);
      if (!Number.isFinite(factor) || factor < 0 || factor > 100) {
        throw new Error(`CSV row ${rowIndex + 2}: waste_factor_percent must be between 0 and 100.`);
      }
      material.wasteFactorPercent = factor;
    }
    return material;
  });
  if (materials.length > 2000) throw new Error("This demo supports up to 2,000 material rows at a time.");
  return materials;
}

function renderProject(project) {
  currentProject = project;
  project.businessMatches = project.businessMatches || { potentialBuyers: [], potentialSuppliers: [] };
  project.partners = project.partners || [];
  project.projectCompany = project.projectCompany || { name: "Construction project team", sector: "Residential construction", location: project.location, profile: "Project owner" };
  for (const line of project.materials) {
    line.applications = line.applications || [];
    line.buyerMatches = line.buyerMatches || [];
    line.supplierMatches = line.supplierMatches || [];
    line.pathways = line.pathways || [];
  }
  document.querySelector("#analysis-title").textContent = project.name;
  document.querySelector("#analysis-subtitle").textContent = `${project.location} · ${project.homes.toLocaleString("en-GB")} homes · Rules ${project.rulesVersion}`;
  document.querySelector("#project-company").value = project.projectCompany.name;
  document.querySelector("#demo-badge").hidden = !project.isDemo;
  document.querySelector("#rules-version").textContent = project.rulesVersion;
  document.querySelector("#dashboard-project-title").textContent = project.name;
  document.querySelector("#dashboard-project-meta").textContent = `${project.projectCompany.name} · ${project.location} · ${project.homes.toLocaleString("en-GB")} homes`;
  const summary = project.summary;
  document.querySelector("#project-summary").innerHTML = `
    <article class="summary-card"><span>HOMES IN PROJECT</span><strong>${project.homes.toLocaleString("en-GB")}</strong><small>Homes in the project brief</small></article>
    <article class="summary-card"><span>MATERIAL SCHEDULE</span><strong>${summary.materialLines}</strong><small>Input rows analyzed</small></article>
    <article class="summary-card"><span>RULES MATCHED</span><strong>${summary.mappedLines}</strong><small>Lines with a byproduct estimate</small></article>
    <article class="summary-card ${summary.reviewLines ? "summary-warning" : ""}"><span>NEEDS REVIEW</span><strong>${summary.reviewLines}</strong><small>${summary.reviewLines ? "No rule matched; not estimated" : "All input rows mapped"}</small></article>`;
  document.querySelector("#analysis-disclaimer").textContent = project.disclaimer;
  renderDashboard(project);
  populateOutcomeLines(project);
  const outboundByPartner = new Map();
  const inboundByPartner = new Map();
  for (const match of project.businessMatches.potentialBuyers) {
    if (!outboundByPartner.has(match.partnerId)) outboundByPartner.set(match.partnerId, []);
    outboundByPartner.get(match.partnerId).push(match);
  }
  for (const match of project.businessMatches.potentialSuppliers) {
    if (!inboundByPartner.has(match.partnerId)) inboundByPartner.set(match.partnerId, []);
    inboundByPartner.get(match.partnerId).push(match);
  }
  const partners = project.partners.map((partner) => {
    const buys = outboundByPartner.get(partner.id) || [];
    const supplies = inboundByPartner.get(partner.id) || [];
    return `<article class="partner-card">
      <div class="partner-card-head"><span class="partner-sector">${escapeHtml(partner.sector)}</span><span class="partner-location">${escapeHtml(partner.location)} · DEMO PROFILE</span></div>
      <h5>${escapeHtml(partner.name)}</h5>
      <p class="partner-profile">${escapeHtml(partner.profile)}</p>
      <div class="partner-role"><span class="role-badge buyer-role">POTENTIAL BUYER</span><strong>${buys.length} matched byproduct stream${buys.length === 1 ? "" : "s"}</strong></div>
      ${buys.length ? `<ul class="partner-match-list">${buys.map((match) => `<li><strong>${escapeHtml(match.material)}</strong><span>From ${escapeHtml(match.byproduct)} · ${formatQuantity(match.quantity)} ${escapeHtml(match.unit)} estimated in the schedule unit</span><small>${escapeHtml(match.requirements)}</small></li>`).join("")}</ul>` : `<p class="no-match-note">No schedule byproduct currently matches this buyer's stated requirements.</p>`}
      <div class="partner-role supplier-role"><span class="role-badge supplier-role-badge">POTENTIAL SUPPLIER</span><strong>${supplies.length} matched project input${supplies.length === 1 ? "" : "s"}</strong></div>
      ${supplies.length ? `<ul class="partner-match-list">${supplies.map((match) => `<li><strong>${escapeHtml(match.material)}</strong><span>Could supply ${escapeHtml(match.projectMaterial)} · ${formatQuantity(match.quantity)} ${escapeHtml(match.unit)} scheduled</span><small>${escapeHtml(match.purpose)}</small></li>`).join("")}</ul>` : `<p class="no-match-note">No listed partner offer currently matches a scheduled project input.</p>`}
    </article>`;
  }).join("");
  const ownBuys = project.projectCompany.buys || [];
  document.querySelector("#business-matches").innerHTML = `
    <div class="business-network-heading"><div><span class="step-kicker">03 / DEMO BUSINESS MATCHES</span><h4>Potential counterparties for this project</h4><p>Matches are based on material type and stated interest — not a confirmed order, sale, or acceptance.</p></div><span class="fictional-badge">FICTIONAL DEMO BUSINESSES</span></div>
    <div class="partner-grid">
      <article class="partner-card project-company-card">
        <div class="partner-card-head"><span class="partner-sector">${escapeHtml(project.projectCompany.sector)}</span><span class="partner-location">${escapeHtml(project.projectCompany.location)} · PROJECT SELLER</span></div>
        <h5>${escapeHtml(project.projectCompany.name)}</h5><p class="partner-profile">${escapeHtml(project.projectCompany.profile)}</p>
        <div class="partner-role"><span class="role-badge seller-role">PROJECT SELLER</span><strong>${project.businessMatches.potentialBuyers.length} potential buyer lead${project.businessMatches.potentialBuyers.length === 1 ? "" : "s"}</strong></div>
        <ul class="partner-match-list">${project.businessMatches.potentialBuyers.length ? project.businessMatches.potentialBuyers.map((match) => `<li><strong>${escapeHtml(match.partnerName)}</strong><span>Interested in ${escapeHtml(match.byproduct)} · ${formatQuantity(match.quantity)} ${escapeHtml(match.unit)} estimated in the schedule unit</span><small>${escapeHtml(match.status)}. ${escapeHtml(match.requirements)}</small></li>`).join("") : `<li><strong>No buyer leads yet</strong><span>Matched buyers appear when a schedule stream fits their stated material requirements.</span></li>`}</ul>
        <div class="partner-role supplier-role"><span class="role-badge buyer-role">PROJECT BUYER</span><strong>${ownBuys.length} procurement need${ownBuys.length === 1 ? "" : "s"} on file</strong></div>
        <ul class="partner-match-list">${ownBuys.map((offer) => `<li><strong>${escapeHtml(offer.material)}</strong><span>${escapeHtml(offer.purpose)}</span></li>`).join("")}</ul>
      </article>
      ${partners}
    </div>
    <p class="partner-disclaimer">${escapeHtml(project.marketDisclaimer)}</p>`;

  document.querySelector("#analysis-rows").innerHTML = project.materials.map((line) => {
    if (!line.ruleId) {
      return `<tr class="unmatched-row">
        <td><span class="material-name">${escapeHtml(line.material)}</span><span class="line-phase">${escapeHtml(line.phase || "Phase not specified")}</span><span class="unmatched-tag">Needs rule review</span></td>
        <td><span class="schedule-quantity">${formatQuantity(line.quantity)} <span class="table-unit">${escapeHtml(line.unit)}</span></span><span class="not-estimated">Byproduct not estimated</span><span class="line-phase">No factor applied.</span></td>
        <td><span class="not-estimated">No application or buyer match suggested.</span><span class="line-phase">Add a specific material rule before estimating or proposing a destination.</span></td>
      </tr>`;
    }
    const applications = [
      ...line.pathways.map((pathway) => ({
        industry: pathway.type,
        title: pathway.title,
        description: pathway.description,
        requirements: "Confirm the design, material condition, specification, and project approval before reuse.",
      })),
      ...line.applications,
    ];
    const applicationCards = applications.map((application) => {
      const buyer = application.buyerTag
        ? line.buyerMatches.find((match) => match.applicationTitle === application.title)
        : null;
      const downstream = application.downstreamMatches || [];
      const processingOutputs = buyer?.processingOutputs || [];
      return `<li class="application-item">
        <div class="application-label"><span>${escapeHtml(application.industry)}</span>${buyer ? `<span class="potential-match-label">BUYER INTEREST: ${escapeHtml(buyer.partnerName)}</span>` : ""}</div>
        <strong>${escapeHtml(application.title)}</strong>
        <p>${escapeHtml(application.description)}</p>
        ${application.requirements ? `<small>${escapeHtml(application.requirements)}</small>` : ""}
        ${processingOutputs.length ? `<small class="match-chain-note">PROCESSING OUTPUT: ${processingOutputs.map((output) => escapeHtml(output.material)).join(", ")}. Potential downstream businesses are shown on the corresponding application route.</small>` : ""}
        ${downstream.length ? `<small class="match-chain-note">DOWNSTREAM AFTER PROCESSING: ${downstream.map((match) => `${escapeHtml(match.material)} → ${escapeHtml(match.partnerName)} (${escapeHtml(match.purpose)})`).join("; ")}</small>` : ""}
      </li>`;
    }).join("");
    const estimated = `${formatQuantity(line.byproductQuantity)} ${escapeHtml(line.unit)}`;
    const modelNote = line.modelEstimate
      ? `<span class="model-estimate-note">Model range: ${formatQuantity(line.modelEstimate.low)}–${formatQuantity(line.modelEstimate.high)} ${escapeHtml(line.unit)} · ${line.modelEstimate.projectCount} other projects, ${line.modelEstimate.sampleCount} observations</span>`
      : "";
    const estimateLabel = line.modelEstimate ? "DATA-ASSISTED ESTIMATE" : "PLANNING-FACTOR ESTIMATE";
    const supplierNote = line.supplierMatches.map((match) =>
      `<div class="supplier-match-note"><span class="potential-match-label">SUPPLIER INTEREST: ${escapeHtml(match.partnerName)}</span><strong>${escapeHtml(match.material)}</strong><small>${escapeHtml(match.status)}. ${escapeHtml(match.purpose)}</small></div>`
    ).join("");
    return `<tr>
      <td><span class="material-name">${escapeHtml(line.material)}</span><span class="line-phase">${escapeHtml(line.phase || "Phase not specified")}</span><span class="matched-tag">${escapeHtml(line.category)} · ${escapeHtml(line.confidence)}</span></td>
      <td><span class="schedule-quantity">${formatQuantity(line.quantity)} <span class="table-unit">${escapeHtml(line.unit)}</span></span><span class="quantity-divider"></span><span class="column-label">${estimateLabel}</span><span class="byproduct-quantity">${estimated}</span>${modelNote}<span class="byproduct-name">${escapeHtml(line.byproduct)}</span><span class="line-phase factor-source">${line.modelEstimate ? `Historical model · ${formatFactor(line.wasteFactorPercent)} of schedule quantity` : `${formatFactor(line.wasteFactorPercent)} ${line.factorSource === "Your override" ? "project override" : "default factor"}${line.factorSource === "Default planning factor" ? ` · default ${formatFactor(line.defaultWastePercent)}` : ""}`}</span>${supplierNote}</td>
      <td><ul class="application-list">${applicationCards || `<li class="no-application">No application route in the current rule set.</li>`}</ul></td>
    </tr>`;
  }).join("");
}

function money(value) {
  return new Intl.NumberFormat("en-GB", { style: "currency", currency: "GBP", maximumFractionDigits: 0 }).format(value);
}

function renderDashboard(project) {
  const opportunities = project.materials.flatMap((line) => {
    const factors = line.impactBenchmarks;
    if (!line.ruleId || !factors || !line.byproductQuantity) return [];
    const quantity = line.byproductQuantity * factors.selfReusePotentialPercent / 100;
    const value = quantity * (factors.virginValuePerUnit + factors.disposalCostPerUnit);
    const carbon = quantity * factors.virginCarbonKgPerUnit;
    return [{
      line, quantity, value, carbon,
      application: line.pathways.find((route) => route.type === "Reuse on this project")?.title || "Check for an internal reuse route",
    }];
  }).sort((left, right) => right.value - left.value);
  const totalPotentialValue = opportunities.reduce((sum, item) => sum + item.value, 0);
  const totalPotentialCarbon = opportunities.reduce((sum, item) => sum + item.carbon, 0);
  const buyerLeads = project.businessMatches.potentialBuyers;
  const uniqueBuyers = new Set(buyerLeads.map((match) => `${match.partnerId}:${match.lineId}`)).size;
  document.querySelector("#dashboard-kpis").innerHTML = `
    <article class="summary-card"><span>INDICATIVE INTERNAL VALUE</span><strong>${money(totalPotentialValue)}</strong><small>Possible purchase + disposal costs avoided</small></article>
    <article class="summary-card"><span>POTENTIAL REUSE CARBON</span><strong>${(totalPotentialCarbon / 1000).toFixed(1)} t</strong><small>Indicative virgin-material estimate</small></article>
    <article class="summary-card"><span>MATCHED BUYER / LINE LEADS</span><strong>${uniqueBuyers}</strong><small>Potential introductions, not orders</small></article>
    <article class="summary-card"><span>REPORTED RECOVERY ACTIONS</span><strong>${currentOutcomes.filter((item) => !item.demoScenario).length}</strong><small>Company-reported; see outcomes tracker</small></article>`;
  document.querySelector("#reuse-opportunities").innerHTML = opportunities.slice(0, 5).map((item) => `
    <article class="opportunity-row">
      <div><strong>${escapeHtml(item.line.material)}</strong><span>${formatQuantity(item.quantity)} ${escapeHtml(item.line.unit)} · ${escapeHtml(item.application)}</span></div>
      <strong>${money(item.value)}</strong>
    </article>`).join("") || `<p class="empty-note">No benchmark is available for this project's mapped materials.</p>`;
  const distinctBuyerLeads = [];
  const seenBuyerLines = new Set();
  for (const match of buyerLeads) {
    const key = `${match.partnerId}:${match.lineId}`;
    if (!seenBuyerLines.has(key)) {
      seenBuyerLines.add(key);
      distinctBuyerLeads.push(match);
    }
  }
  document.querySelector("#dashboard-buyer-leads").innerHTML = distinctBuyerLeads.slice(0, 5).map((match) => `
    <article class="opportunity-row buyer-opportunity">
      <div><strong>${escapeHtml(match.partnerName)}</strong><span>${escapeHtml(match.material)} · ${escapeHtml(match.byproduct)} · ${formatQuantity(match.quantity)} ${escapeHtml(match.unit)} estimated</span></div>
      <span class="lead-tag">${escapeHtml(match.partnerSector)}</span>
    </article>`).join("") || `<p class="empty-note">No current buyer interest matches the estimated byproducts.</p>`;
  document.querySelector("#impact-caveat").textContent = `${project.impactDisclaimer || ""} Internal reuse values are planning estimates, not measured savings or supplier quotes.`;
}

function populateOutcomeLines(project) {
  const select = document.querySelector("#outcome-line");
  const mapped = project.materials.filter((line) => line.ruleId && line.byproductQuantity > 0);
  select.innerHTML = mapped.map((line) => `<option value="${escapeHtml(line.id)}">${escapeHtml(line.material)} — ${formatQuantity(line.byproductQuantity)} ${escapeHtml(line.unit)} estimated</option>`).join("");
  select.disabled = mapped.length === 0;
  document.querySelector("#outcome-form").querySelector('button[type="submit"]').disabled = mapped.length === 0;
  const observationSelect = document.querySelector("#observation-line");
  observationSelect.innerHTML = mapped.map((line) => {
    const key = `${line.ruleId}|${line.unit}`;
    const readinessLabel = line.modelEstimate
      ? " · modeled for this project"
      : currentTraining[key]?.ready ? " · ready for another project" : "";
    const count = line.modelEstimate?.sampleCount ?? currentTraining[key]?.sampleCount ?? 0;
    return `<option value="${escapeHtml(line.id)}">${escapeHtml(line.material)} — ${formatQuantity(line.quantity)} ${escapeHtml(line.unit)} · ${count} history project${count === 1 ? "" : "s"}${readinessLabel}</option>`;
  }).join("");
  observationSelect.disabled = mapped.length === 0 || project.isDemo;
  const observationButton = document.querySelector("#observation-form").querySelector('button[type="submit"]');
  observationButton.disabled = mapped.length === 0 || project.isDemo;
  document.querySelector("#observation-form").querySelectorAll("input,select").forEach((input) => {
    input.disabled = mapped.length === 0 || project.isDemo;
  });
  document.querySelector("#model-readiness").innerHTML = project.isDemo
    ? `<strong>Sample project excluded.</strong> Save a real project analysis before adding training data; fictional demo materials cannot teach the model.`
    : `<strong>Experimental model.</strong> Uses non-negative linear regression of measured waste against scheduled quantity and number of homes. It activates only with at least 5 separate comparable projects, 5 observations, and 3 different home counts for the same material rule and unit. Otherwise the transparent planning factor remains in use.`;
  updateObservationQuantityLimit();
  renderObservations();
  updateOutcomePartnerOptions();
}

function updateObservationQuantityLimit() {
  const line = currentProject?.materials.find((item) => item.id === document.querySelector("#observation-line").value);
  const quantity = document.querySelector("#observation-quantity");
  if (!line) return;
  quantity.max = line.quantity;
  quantity.placeholder = `Up to ${formatQuantity(line.quantity)} ${line.unit}`;
}

function renderObservations() {
  document.querySelector("#observation-list").innerHTML = currentObservations.length
    ? currentObservations.slice().sort((a, b) => b.observationDate.localeCompare(a.observationDate)).map((item) => `
      <article class="outcome-entry">
        <div><strong>${escapeHtml(item.material)}</strong><span>${formatQuantity(item.actualWasteQuantity)} ${escapeHtml(item.unit)} actual waste · ${escapeHtml(item.observationDate)} · ${item.homes} homes</span>
        <small>${item.sourceType === "external-report" ? "External report" : "Project record"}: ${escapeHtml(item.sourceReference)}${item.sourceUrl ? ` · <a href="${escapeHtml(item.sourceUrl)}" target="_blank" rel="noopener noreferrer">Source ↗</a>` : ""}</small></div>
      </article>`).join("")
    : `<p class="empty-note">${currentProject?.isDemo ? "Measured waste from real project analyses will appear here. The sample project is excluded from training." : "No measured waste records saved for this project."}</p>`;
}

function updateOutcomePartnerOptions() {
  if (!currentProject) return;
  const type = document.querySelector("#outcome-type").value;
  const line = currentProject.materials.find((item) => item.id === document.querySelector("#outcome-line").value);
  const wrapper = document.querySelector("#outcome-partner-wrap");
  const select = document.querySelector("#outcome-partner");
  if (type === "on-site-reuse") {
    wrapper.hidden = true;
    select.required = false;
    select.value = "";
    return;
  }
  const matches = line?.buyerMatches || [];
  const byPartner = new Map(matches.map((match) => [match.partnerId, match]));
  select.innerHTML = `<option value="">Choose a matched business…</option>${[...byPartner.values()].map((match) => `<option value="${escapeHtml(match.partnerId)}">${escapeHtml(match.partnerName)} — ${escapeHtml(match.material)}</option>`).join("")}`;
  wrapper.hidden = false;
  select.required = true;
}

function renderOutcomes() {
  const actual = currentOutcomes.filter((item) => !item.demoScenario);
  const scenario = currentOutcomes.filter((item) => item.demoScenario);
  const actualValue = actual.reduce((sum, item) => sum + item.avoidedPurchaseGBP + item.avoidedDisposalGBP, 0);
  const actualCarbon = actual.reduce((sum, item) => sum + (item.carbonKgCO2e || 0), 0);
  document.querySelector("#tracker-kpis").innerHTML = `
    <article class="summary-card"><span>REPORTED ACTIONS</span><strong>${actual.length}</strong><small>Company-reported entries</small></article>
    <article class="summary-card"><span>REPORTED VALUE AVOIDED</span><strong>${money(actualValue)}</strong><small>Only amounts entered from business records</small></article>
    <article class="summary-card"><span>INDICATIVE REUSE CARBON</span><strong>${(actualCarbon / 1000).toFixed(2)} t</strong><small>Reuse / redistribution only</small></article>
    <article class="summary-card scenario-kpi"><span>DEMO SCENARIOS</span><strong>${scenario.length}</strong><small>Illustrative examples; not actual activity</small></article>`;
  document.querySelector("#outcome-list").innerHTML = currentOutcomes.length
    ? currentOutcomes.slice().sort((a, b) => b.date.localeCompare(a.date)).map((item) => `
      <article class="outcome-entry ${item.demoScenario ? "scenario-entry" : ""}">
        <div><strong>${escapeHtml(item.material)}</strong><span>${escapeHtml(item.outcomeType.replaceAll("-", " "))} · ${formatQuantity(item.quantity)} ${escapeHtml(item.unit)} · ${escapeHtml(item.date)}</span>
        ${item.partnerName ? `<small>With ${escapeHtml(item.partnerName)}</small>` : ""}</div>
        <div class="outcome-entry-value"><strong>${money(item.avoidedPurchaseGBP + item.avoidedDisposalGBP)}</strong><span>${item.demoScenario ? "SCENARIO" : "REPORTED"}</span></div>
      </article>`).join("")
    : `<p class="empty-note">No actions logged for this project yet. Once the company records a completed action, it will appear here.</p>`;
  renderOutcomesChart(actual, scenario);
}

function activateTab(name, shouldScroll = false) {
  const selected = document.querySelector(`[data-tab="${name}"]`);
  const panel = document.querySelector(`#panel-${name}`);
  if (!selected || !panel) return;
  document.querySelectorAll(".workspace-tab").forEach((tab) => {
    const active = tab === selected;
    tab.classList.toggle("active", active);
    tab.setAttribute("aria-selected", String(active));
    tab.tabIndex = active ? 0 : -1;
  });
  document.querySelectorAll(".workspace-panel").forEach((item) => {
    item.hidden = item !== panel;
  });
  if (shouldScroll) panel.scrollIntoView({ behavior: "smooth", block: "start" });
}

function renderOutcomesChart(actual, scenario) {
  const dateValues = [...actual, ...scenario].map((item) => item.date);
  const now = new Date();
  const lastDate = dateValues.reduce((latest, value) => value > latest ? value : latest, now.toISOString().slice(0, 7) + "-01");
  const end = new Date(`${lastDate.slice(0, 7)}-01T00:00:00`);
  const months = [];
  for (let offset = 5; offset >= 0; offset -= 1) {
    const date = new Date(end.getFullYear(), end.getMonth() - offset, 1);
    months.push(`${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}`);
  }
  const series = [
    { key: "value", title: "GBP value avoided", suffix: "£", value: (item) => item.avoidedPurchaseGBP + item.avoidedDisposalGBP },
    { key: "carbon", title: "Indicative reuse carbon", suffix: " kgCO₂e", value: (item) => item.carbonKgCO2e || 0 },
  ];
  const makePanel = (metric) => {
    const max = Math.max(1, ...[actual, scenario].flatMap((set) => months.map((month) =>
      set.filter((item) => item.date.slice(0, 7) === month).reduce((sum, item) => sum + metric.value(item), 0))));
    const points = (records) => months.map((month, index) => {
      const value = records.filter((item) => item.date.slice(0, 7) === month).reduce((sum, item) => sum + metric.value(item), 0);
      return { x: 43 + index * 116, y: 145 - (value / max) * 112, value };
    });
    const scenarioPoints = points(scenario);
    const actualPoints = points(actual);
    const path = (items) => items.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
    const labels = months.map((month, index) => `<text x="${43 + index * 116}" y="171" text-anchor="middle">${new Date(`${month}-01T00:00:00`).toLocaleDateString("en-GB", { month: "short" })}</text>`).join("");
    const circles = (items, color) => items.map((point) => `<circle cx="${point.x}" cy="${point.y}" r="3" fill="${color}"><title>${metric.suffix === "£" ? money(point.value) : `${point.value.toFixed(1)}${metric.suffix}`}</title></circle>`).join("");
    return `<section class="chart-metric"><h5>${metric.title}</h5><svg viewBox="0 0 740 190" role="img" aria-label="${metric.title} per month; scenario dotted and reported values solid">
      <line x1="30" y1="145" x2="710" y2="145" class="chart-axis"/><line x1="30" y1="33" x2="30" y2="145" class="chart-axis"/>
      <path d="${path(scenarioPoints)}" class="chart-line chart-scenario"/><path d="${path(actualPoints)}" class="chart-line chart-actual"/>
      ${circles(scenarioPoints, "#a2b17f")}${circles(actualPoints, "#315d45")}${labels}</svg>
      <div class="chart-total-row"><span>Demo scenario: <strong>${metric.suffix === "£" ? money(scenario.reduce((sum,item) => sum + metric.value(item),0)) : `${(scenario.reduce((sum,item) => sum + metric.value(item),0)/1000).toFixed(2)} t`}</strong></span><span>Company reported: <strong>${metric.suffix === "£" ? money(actual.reduce((sum,item) => sum + metric.value(item),0)) : `${(actual.reduce((sum,item) => sum + metric.value(item),0)/1000).toFixed(2)} t`}</strong></span></div>
    </section>`;
  };
  document.querySelector("#outcomes-chart").innerHTML = `${series.map(makePanel).join("")}<div class="chart-legend"><span><i class="legend-swatch scenario-swatch"></i>Illustrative scenario</span><span><i class="legend-swatch actual-swatch"></i>Company-reported</span></div>`;
}

async function loadProject(projectId = null) {
  const endpoint = projectId ? `/api/projects/${encodeURIComponent(projectId)}` : "/api/demo-project";
  try {
    const response = await fetch(endpoint);
    const project = await response.json();
    if (!response.ok) throw new Error(project.error || "Could not load the project analysis.");
    renderProject(project);
    await loadOutcomes();
    await loadObservations();
  } catch (error) {
    document.querySelector("#analysis-title").textContent = "Project analysis is unavailable";
    document.querySelector("#analysis-subtitle").textContent = error.message;
  }
}

async function loadObservations() {
  if (!currentProject) return;
  if (currentProject.isDemo) {
    currentObservations = [];
    currentTraining = {};
    renderObservations();
    return;
  }
  try {
    const response = await fetch(`/api/observations?projectId=${encodeURIComponent(currentProject.id)}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not load historical waste records.");
    currentObservations = result.observations;
    currentTraining = result.training;
    populateOutcomeLines(currentProject);
  } catch (error) {
    document.querySelector("#observation-list").textContent = error.message;
    showToast(error.message);
  }
}

async function loadOutcomes() {
  if (!currentProject) return;
  try {
    const response = await fetch(`/api/outcomes?projectId=${encodeURIComponent(currentProject.id)}`);
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "Could not load recovery outcomes.");
    currentOutcomes = result.outcomes;
    renderOutcomes();
    renderDashboard(currentProject);
  } catch (error) {
    document.querySelector("#outcome-list").textContent = error.message;
    showToast(error.message);
  }
}

async function loadSavedProjects() {
  try {
    const response = await fetch("/api/projects");
    if (!response.ok) return;
    const { projects } = await response.json();
    const select = document.querySelector("#saved-projects");
    if (!projects.length) return;
    select.innerHTML = `<option value="">Select a saved analysis…</option>${projects.map((project) => `<option value="${escapeHtml(project.id)}">${escapeHtml(project.name)} — ${escapeHtml(project.location)}</option>`).join("")}`;
    document.querySelector("#saved-project-wrap").hidden = false;
  } catch (error) {
    showToast("Saved analyses could not be loaded.");
  }
}

async function analyzeProject() {
  projectError.hidden = true;
  const button = document.querySelector("#analyze-project");
  button.disabled = true;
  button.innerHTML = "Analyzing schedule…";
  try {
    const materials = parseCsv(scheduleText.value);
    const payload = {
      name: document.querySelector("#project-name").value.trim(),
      companyName: document.querySelector("#project-company").value.trim(),
      homes: Number(document.querySelector("#project-homes").value),
      location: document.querySelector("#project-location").value.trim(),
      materials,
    };
    const response = await fetch("/api/projects", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The project could not be analyzed.");
    renderProject(result);
    document.querySelector("#demo-badge").hidden = true;
    document.querySelector("#import-message").textContent = `${materials.length} schedule rows analyzed and saved on this device.`;
    await loadOutcomes();
    await loadObservations();
    await loadSavedProjects();
    activateTab("report", true);
  } catch (error) {
    projectError.textContent = error.message;
    projectError.hidden = false;
  } finally {
    button.disabled = false;
    button.innerHTML = 'Analyze schedule <span>↗</span>';
  }
}

function csvCell(value) {
  const text = value === null || value === undefined ? "" : String(value);
  return /[",\r\n]/.test(text) ? `"${text.replace(/"/g, '""')}"` : text;
}

function downloadAnalysis() {
  if (!currentProject) return;
  const headers = [
    "material", "quantity", "unit", "phase", "matched_rule",
    "default_waste_factor_percent", "applied_waste_factor_percent",
    "estimated_byproduct_quantity", "estimate_method", "model_range_low",
    "model_range_high", "model_training_projects", "historical_sources",
    "byproduct", "possible_applications",
    "potential_buyers", "potential_suppliers",
  ];
  const rows = currentProject.materials.map((line) => [
    line.material, line.quantity, line.unit, line.phase, line.ruleId || "",
    line.defaultWastePercent ?? "", line.wasteFactorPercent ?? "",
    line.byproductQuantity ?? "", line.modelEstimate ? line.modelEstimate.method : line.factorSource,
    line.modelEstimate?.low ?? "", line.modelEstimate?.high ?? "",
    line.modelEstimate?.projectCount ?? "",
    line.modelEstimate?.sources?.join("; ") ?? "",
    line.byproduct || "",
    [...line.pathways.map((route) => `${route.type}: ${route.title}`),
      ...line.applications.map((route) => `${route.industry}: ${route.title}`)].join("; ") || "Needs rule review",
    line.buyerMatches.map((match) => {
      const outputs = (match.processingOutputs || []).map((output) => {
        const recipients = output.downstreamMatches || [];
        return `${output.material}${recipients.length ? ` → ${recipients.map((recipient) => recipient.partnerName).join(", ")}` : ""}`;
      });
      return `${match.partnerName} — ${match.status}${outputs.length ? `; outputs: ${outputs.join(", ")}` : ""}`;
    }).join("; "),
    line.supplierMatches.map((match) => `${match.partnerName} — ${match.status}`).join("; "),
  ]);
  const csv = [headers, ...rows].map((row) => row.map(csvCell).join(",")).join("\r\n");
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  link.download = `${currentProject.name.replace(/[^a-z0-9]+/gi, "-").replace(/^-|-$/g, "").toLowerCase()}-byproduct-analysis.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

function activeFilters() {
  return Boolean(searchInput.value.trim() || categoryFilter.value || conditionFilter.value);
}

async function loadMaterials() {
  const params = new URLSearchParams();
  if (searchInput.value.trim()) params.set("search", searchInput.value.trim());
  if (categoryFilter.value) params.set("category", categoryFilter.value);
  if (conditionFilter.value) params.set("condition", conditionFilter.value);
  try {
    const response = await fetch(`/api/materials?${params}`);
    if (!response.ok) throw new Error("Could not load materials.");
    const { materials, count } = await response.json();
    renderMaterials(materials);
    totalCount.textContent = count;
    resultsLabel.textContent = activeFilters()
      ? `${count} ${count === 1 ? "material" : "materials"} match your filters`
      : `Showing all ${count} available ${count === 1 ? "material" : "materials"}`;
    clearFilters.hidden = !activeFilters();
  } catch (error) {
    resultsLabel.textContent = "Could not load materials. Please refresh the page.";
    grid.innerHTML = "";
    emptyState.hidden = true;
  }
}

function renderMaterials(materials) {
  emptyState.hidden = materials.length > 0;
  grid.hidden = materials.length === 0;
  grid.innerHTML = materials.map((material) => `
    <tr class="procurement-row" tabindex="0" role="button" aria-label="View ${escapeHtml(material.name)} offer from ${escapeHtml(material.company || "Demo supplier")}" data-material-id="${escapeHtml(material.id)}">
      <td><span class="procurement-material">${escapeHtml(material.name)}</span><span class="procurement-sub">${escapeHtml(material.category)} · ${escapeHtml(material.condition)}</span></td>
      <td><strong>${formatQuantity(material.quantity)} ${escapeHtml(material.unit)}</strong></td>
      <td><strong>${escapeHtml(material.company || "Demo supplier")}</strong><span class="procurement-sub">Supplier organization</span></td>
      <td>${escapeHtml(material.location)}</td>
      <td><span class="procurement-pathways">${material.pathways.length} stated use${material.pathways.length === 1 ? "" : "s"}</span></td>
      <td><button class="procurement-action" type="button" tabindex="-1" aria-hidden="true">Review offer ↗</button></td>
    </tr>
  `).join("");
}

async function openMaterial(materialId) {
  try {
    const response = await fetch(`/api/materials/${encodeURIComponent(materialId)}`);
    if (!response.ok) throw new Error("Could not load this material.");
    const material = await response.json();
    document.querySelector("#detail-content").innerHTML = `
      <div class="detail-hero">
        <span class="category-tag">${escapeHtml(material.category)}</span>
        <span class="condition-tag ${conditionClass(material.condition)}">${escapeHtml(material.condition)}</span>
        <h2 id="detail-title">${escapeHtml(material.name)}</h2>
        <p class="detail-company">${escapeHtml(material.company || "Demo supplier")} · ${escapeHtml(material.location)}</p>
        <p>${escapeHtml(material.description)}</p>
        <div class="detail-facts">
          <div class="detail-fact"><span>AVAILABLE</span><strong>${formatQuantity(material.quantity)} ${escapeHtml(material.unit)}</strong></div>
          <div class="detail-fact"><span>LOCATION</span><strong>${escapeHtml(material.location)}</strong></div>
        </div>
      </div>
      <div class="detail-body">
        <h3>Possible next lives</h3>
        <div class="pathway-list">${material.pathways.map((pathway) => `
          <article class="pathway">
            <div class="pathway-top"><h4>${escapeHtml(pathway.title)}</h4><span class="pathway-sector">${escapeHtml(pathway.sector)}</span></div>
            <p>${escapeHtml(pathway.description)}</p>
          </article>`).join("")}</div>
        <p class="detail-note">These are starting points, not guarantees. Always check material quality, regulations, transport, and suitability with a qualified professional.</p>
      </div>`;
    detailDialog.showModal();
  } catch (error) {
    showToast(error.message);
  }
}

function showToast(message) {
  toast.textContent = message;
  toast.classList.add("visible");
  clearTimeout(toastTimeout);
  toastTimeout = setTimeout(() => toast.classList.remove("visible"), 3200);
}

function clearAllFilters() {
  searchInput.value = "";
  categoryFilter.value = "";
  conditionFilter.value = "";
  loadMaterials();
}

searchInput.addEventListener("input", () => {
  clearTimeout(searchTimeout);
  searchTimeout = setTimeout(loadMaterials, 180);
});
categoryFilter.addEventListener("change", loadMaterials);
conditionFilter.addEventListener("change", loadMaterials);
clearFilters.addEventListener("click", clearAllFilters);
document.querySelector("#empty-clear").addEventListener("click", clearAllFilters);
grid.addEventListener("click", (event) => {
  const card = event.target.closest("[data-material-id]");
  if (card) openMaterial(card.dataset.materialId);
});
grid.addEventListener("keydown", (event) => {
  if (event.key === "Enter" || event.key === " ") {
    const card = event.target.closest("[data-material-id]");
    if (card) {
      event.preventDefault();
      openMaterial(card.dataset.materialId);
    }
  }
});
document.querySelectorAll("[data-open-form]").forEach((button) => {
  button.addEventListener("click", () => formDialog.showModal());
});
document.querySelectorAll("[data-close-dialog]").forEach((button) => {
  button.addEventListener("click", () => button.closest("dialog").close());
});
for (const dialog of [detailDialog, formDialog]) {
  dialog.addEventListener("click", (event) => {
    if (event.target === dialog) dialog.close();
  });
}
document.addEventListener("keydown", (event) => {
  if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === "k") {
    event.preventDefault();
    searchInput.focus();
  }
});

document.querySelector("#analyze-project").addEventListener("click", analyzeProject);
document.querySelector("#saved-projects").addEventListener("change", (event) => {
  if (event.target.value) {
    loadProject(event.target.value);
    activateTab("report");
  }
});
document.querySelector("#download-analysis").addEventListener("click", downloadAnalysis);
document.querySelector("#load-demo").addEventListener("click", async () => {
  try {
    const response = await fetch("/demo_schedule.csv");
    if (!response.ok) throw new Error("Could not load the demo schedule.");
    scheduleText.value = await response.text();
    document.querySelector("#project-name").value = "Willow Grove · 50-home estate";
    document.querySelector("#project-homes").value = 50;
    document.querySelector("#project-company").value = "Willow Grove Developments Ltd";
    document.querySelector("#project-location").value = "Bristol, UK";
    scheduleFile.value = "";
    document.querySelector("#import-message").textContent = `${parseCsv(scheduleText.value).length} example schedule lines loaded. Select Analyze schedule to save a new analysis.`;
    await loadProject();
    activateTab("import", true);
  } catch (error) {
    projectError.textContent = error.message;
    projectError.hidden = false;
  }
});
scheduleFile.addEventListener("change", async () => {
  const file = scheduleFile.files[0];
  if (!file) return;
  if (!file.name.toLowerCase().endsWith(".csv")) {
    projectError.textContent = "Choose a CSV export from your spreadsheet.";
    projectError.hidden = false;
    return;
  }
  if (file.size > 900_000) {
    projectError.textContent = "This demo supports CSV files up to 900 KB.";
    projectError.hidden = false;
    return;
  }
  try {
    scheduleText.value = await file.text();
    const rows = parseCsv(scheduleText.value);
    document.querySelector("#import-message").textContent = `${file.name} · ${rows.length} schedule rows ready to analyze.`;
    projectError.hidden = true;
  } catch (error) {
    document.querySelector("#import-message").textContent = file.name;
    projectError.textContent = error.message;
    projectError.hidden = false;
  }
});
document.querySelector(".upload-zone").addEventListener("dragover", (event) => {
  event.preventDefault();
  event.currentTarget.classList.add("dragging");
});
document.querySelector(".upload-zone").addEventListener("dragleave", (event) => {
  event.currentTarget.classList.remove("dragging");
});
document.querySelector(".upload-zone").addEventListener("drop", (event) => {
  event.preventDefault();
  event.currentTarget.classList.remove("dragging");
  const file = event.dataTransfer.files[0];
  if (!file) return;
  const transfer = new DataTransfer();
  transfer.items.add(file);
  scheduleFile.files = transfer.files;
  scheduleFile.dispatchEvent(new Event("change"));
});

document.querySelector("#listing-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const errorBox = document.querySelector("#form-error");
  const submitButton = form.querySelector('button[type="submit"]');
  errorBox.hidden = true;
  submitButton.disabled = true;
  submitButton.querySelector(".submit-label").textContent = "Saving…";
  const listing = Object.fromEntries(new FormData(form));
  listing.quantity = Number(listing.quantity);
  try {
    const response = await fetch("/api/materials", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(listing),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The listing could not be saved.");
    form.reset();
    formDialog.close();
    clearAllFilters();
    showToast("Your material is listed and ready for its next life.");
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    submitButton.disabled = false;
    submitButton.querySelector(".submit-label").textContent = "Publish listing";
  }
});

document.querySelectorAll(".workspace-tab").forEach((tab) => {
  tab.addEventListener("click", () => activateTab(tab.dataset.tab));
  tab.addEventListener("keydown", (event) => {
    if (!["ArrowLeft", "ArrowRight", "Home", "End"].includes(event.key)) return;
    event.preventDefault();
    const tabs = [...document.querySelectorAll(".workspace-tab")];
    const currentIndex = tabs.indexOf(tab);
    const nextIndex = event.key === "Home" ? 0
      : event.key === "End" ? tabs.length - 1
        : (currentIndex + (event.key === "ArrowRight" ? 1 : tabs.length - 1)) % tabs.length;
    tabs[nextIndex].focus();
    activateTab(tabs[nextIndex].dataset.tab);
  });
});
document.querySelectorAll("[data-open-tab]").forEach((button) => {
  button.addEventListener("click", () => activateTab(button.dataset.openTab, true));
});
document.querySelectorAll('a[href="#project-import"], a[href="#materials"]').forEach((link) => {
  link.addEventListener("click", () => {
    activateTab(link.getAttribute("href") === "#materials" ? "suppliers" : "import", true);
  });
});

document.querySelector("#outcome-line").addEventListener("change", updateOutcomePartnerOptions);
document.querySelector("#outcome-type").addEventListener("change", updateOutcomePartnerOptions);
document.querySelector("#observation-line").addEventListener("change", updateObservationQuantityLimit);
document.querySelector("#observation-source-type").addEventListener("change", (event) => {
  const isExternal = event.target.value === "external-report";
  document.querySelector("#observation-url-wrap").hidden = !isExternal;
  document.querySelector("#observation-url").required = isExternal;
});
document.querySelector("#outcome-date").value = new Date().toISOString().slice(0, 10);
document.querySelector("#observation-date").value = new Date().toISOString().slice(0, 10);
document.querySelector("#outcome-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const errorBox = document.querySelector("#outcome-error");
  const button = form.querySelector('button[type="submit"]');
  errorBox.hidden = true;
  button.disabled = true;
  button.textContent = "Saving…";
  const formData = new FormData(form);
  const payload = {
    projectId: currentProject.id,
    lineId: formData.get("lineId"),
    outcomeType: formData.get("outcomeType"),
    partnerId: formData.get("partnerId"),
    quantity: Number(formData.get("quantity")),
    avoidedPurchaseGBP: Number(formData.get("avoidedPurchaseGBP") || 0),
    avoidedDisposalGBP: Number(formData.get("avoidedDisposalGBP") || 0),
    date: formData.get("date"),
  };
  try {
    const response = await fetch("/api/outcomes", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The recovery outcome could not be saved.");
    await loadOutcomes();
    form.elements.quantity.value = "";
    form.elements.avoidedPurchaseGBP.value = "0";
    form.elements.avoidedDisposalGBP.value = "0";
    showToast("Company-reported recovery outcome saved.");
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    button.disabled = false;
    button.textContent = "Save reported outcome ↗";
  }
});

document.querySelector("#observation-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  const form = event.currentTarget;
  const errorBox = document.querySelector("#observation-error");
  const button = form.querySelector('button[type="submit"]');
  errorBox.hidden = true;
  button.disabled = true;
  button.textContent = "Saving…";
  const formData = new FormData(form);
  const payload = {
    projectId: currentProject.id,
    lineId: formData.get("lineId"),
    actualWasteQuantity: Number(formData.get("actualWasteQuantity")),
    sourceType: formData.get("sourceType"),
    sourceReference: formData.get("sourceReference"),
    sourceUrl: formData.get("sourceUrl"),
    observationDate: formData.get("observationDate"),
  };
  try {
    const response = await fetch("/api/observations", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    const result = await response.json();
    if (!response.ok) throw new Error(result.error || "The measured waste record could not be saved.");
    form.elements.actualWasteQuantity.value = "";
    form.elements.sourceReference.value = "";
    form.elements.sourceUrl.value = "";
    await loadProject(currentProject.id);
    activateTab("outcomes");
    showToast(result.modelReady
      ? "Saved. The experiment has enough historical examples to make estimates for other projects."
      : `Saved. ${result.sampleCount} project records for this material; more comparable projects are needed before model estimates are enabled.`);
  } catch (error) {
    errorBox.textContent = error.message;
    errorBox.hidden = false;
  } finally {
    button.disabled = currentProject?.isDemo || false;
    button.textContent = "Save measured waste data ↗";
  }
});

loadMaterials();
fetch("/api/waste-rules").then((response) => response.json()).then((rules) => {
  document.querySelector("#rules-version").textContent = rules.version;
}).catch(() => {
  document.querySelector("#rules-version").textContent = "Unavailable";
});
loadProject();
loadSavedProjects();
