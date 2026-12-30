const $ = (id) => document.getElementById(id);
let latestAssessment = null;
let dataset = null;
let formVersion = 0;

function showToast(message) {
  const toast = $("toast");
  toast.textContent = message;
  toast.classList.add("show");
  window.setTimeout(() => toast.classList.remove("show"), 4200);
}

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      headers: { "Content-Type": "application/json" },
      signal: AbortSignal.timeout(70000),
      ...options,
    });
  } catch {
    throw new Error("The server did not respond. Check your connection and try again.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok || !body) {
    const detail = body?.detail;
    if (Array.isArray(detail)) throw new Error(detail.map((d) => `${d.loc.at(-1)}: ${d.msg}`).join("; "));
    throw new Error(typeof detail === "string" ? detail : `Server error (${response.status}). Try again shortly.`);
  }
  return body;
}

function fillSelect(element, records, labelKey = "name") {
  element.innerHTML = "";
  records.forEach((record) => {
    const option = document.createElement("option");
    option.value = record.id;
    option.textContent = record[labelKey];
    element.appendChild(option);
  });
}

function numberOrNull(id) {
  const value = $(id).value.trim();
  return value === "" ? null : Number(value);
}

function getPayload() {
  const interests = [...document.querySelectorAll('input[name="interest"]:checked')].map((item) => item.value);
  const payload = {
    origin_id: $("origin").value,
    destination_id: $("destination").value,
    travel_date: $("travel-date").value,
    days: Number($("days").value),
    vehicle: $("vehicle").value,
    road_status: $("road-status").value,
    weather_mode: $("weather-mode").value,
    interests,
    note: $("note").value.trim(),
  };
  if (payload.weather_mode === "manual") {
    payload.temperature_c = numberOrNull("temperature");
    payload.snowfall_cm = numberOrNull("snowfall");
    payload.rainfall_mm = numberOrNull("rainfall");
    payload.visibility_km = numberOrNull("visibility");
  }
  return payload;
}

function categoryClass(category) {
  return category.toLowerCase().replaceAll(" ", "-");
}

function renderAssessment(data) {
  const risk = data.risk;
  const category = categoryClass(risk.category);
  $("empty-state").classList.add("hidden");
  $("assessment-result").classList.remove("hidden");
  $("risk-score").textContent = risk.score;
  $("risk-category").textContent = risk.category;
  $("risk-category").className = `risk-pill ${category}`;
  $("score-fill").style.width = `${risk.score}%`;
  $("score-fill").className = category;
  $("suitability").textContent = risk.suitability;
  $("suitability").classList.toggle("blocked", !risk.travel_allowed);
  $("buffer-text").textContent = data.buffer.text;
  $("weather-source").textContent = `${data.weather.source} · ${data.weather.status}`;

  const weatherFields = [
    ["Temperature", data.weather.temperature_c, "°C"],
    ["Snowfall", data.weather.snowfall_cm, "cm"],
    ["Rainfall", data.weather.rainfall_mm, "mm"],
    ["Visibility", data.weather.visibility_km, "km"],
  ];
  $("weather-values").innerHTML = weatherFields.map(([label, value, unit]) =>
    `<div class="weather-item"><span>${label}</span><strong>${value === null || value === undefined ? "Unknown" : `${value} ${unit}`}</strong></div>`
  ).join("");

  $("risk-factors").innerHTML = risk.factors.map((factor) => `
    <div class="factor"><strong>${escapeHtml(factor.factor)}</strong><span class="points">${factor.points > 0 ? "+" : ""}${factor.points}</span><small>${escapeHtml(factor.explanation)}</small></div>
  `).join("");

  const destination = data.destination;
  const advisory = data.advisories;
  const access = String(advisory.seasonal_access || "unknown").replaceAll("_", " ");
  const lines = [
    `<li><strong>${escapeHtml(destination.name)}:</strong> ${escapeHtml(advisory.destination)}</li>`,
    `<li><strong>Seasonal access:</strong> ${escapeHtml(access)}. Best season: ${escapeHtml(advisory.best_season)}.</li>`,
  ];
  if (advisory.origin_gateway) lines.push(`<li><strong>${escapeHtml(advisory.origin_gateway)}:</strong> ${escapeHtml(advisory.origin_note || "")}</li>`);
  if (advisory.gateway_access) lines.push(`<li><strong>Gateway access this month:</strong> ${escapeHtml(String(advisory.gateway_access).replaceAll("_", " "))}</li>`);
  $("advisories").innerHTML = lines.join("");
  $("recommendations").innerHTML = risk.recommendations.map((tip) => `<li>${escapeHtml(tip)}</li>`).join("");
  $("itinerary-button").disabled = !risk.travel_allowed;
  $("itinerary-button").textContent = risk.travel_allowed ? "Generate day-wise itinerary" : "Itinerary unavailable for this risk level";
  $("itinerary-panel").classList.add("hidden");
}

function escapeHtml(value) {
  return String(value).replace(/[&<>"']/g, (char) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
  })[char]);
}

async function assessTrip(event) {
  event.preventDefault();
  const button = $("assess-button");
  button.disabled = true;
  button.textContent = "Assessing conditions…";
  const version = formVersion;
  try {
    const payload = getPayload();
    const result = await api("/api/assess", { method: "POST", body: JSON.stringify(payload) });
    if (version !== formVersion) return;
    latestAssessment = payload;
    renderAssessment(result);
    if (window.innerWidth <= 860) $("assessment-result").scrollIntoView();
    $("disclaimer").textContent = result.disclaimer;
  } catch (error) {
    showToast(`Could not assess trip: ${error.message}`);
  } finally {
    button.disabled = false;
    button.textContent = "Assess trip risk";
  }
}

async function generateItinerary() {
  if (!latestAssessment) return;
  const button = $("itinerary-button");
  button.disabled = true;
  button.textContent = "Generating itinerary…";
  const version = formVersion;
  try {
    const result = await api("/api/itinerary", { method: "POST", body: JSON.stringify(latestAssessment) });
    if (version !== formVersion) return;
    const itinerary = result.itinerary;
    $("itinerary-source").textContent = `Source: ${itinerary.source}${itinerary.days_needed ? ` · Minimum recommended duration: ${itinerary.days_needed} day(s)` : ""}`;
    let content = escapeHtml(itinerary.text).replace(/\*\*(.*?)\*\*/g, "<strong>$1</strong>").replace(/\n/g, "<br>");
    if (itinerary.fits === false && itinerary.days_needed) {
      content = `<p class="suitability blocked">This trip needs at least ${itinerary.days_needed} days, but you selected ${latestAssessment.days}. Extend the trip or choose a closer destination. Do not remove the travel buffer.</p>${content}`;
    }
    $("itinerary-content").innerHTML = content;
    $("itinerary-panel").classList.remove("hidden");
    $("itinerary-panel").scrollIntoView({ behavior: "smooth", block: "start" });
  } catch (error) {
    showToast(`Could not generate itinerary: ${error.message}`);
  } finally {
    button.disabled = false;
    button.textContent = "Generate day-wise itinerary";
    if (version !== formVersion) $("itinerary-panel").classList.add("hidden");
  }
}

function invalidateAssessment() {
  formVersion += 1;
  if (!latestAssessment) return;
  latestAssessment = null;
  $("assessment-result").classList.add("hidden");
  $("empty-state").classList.remove("hidden");
  $("itinerary-panel").classList.add("hidden");
  $("empty-state").querySelector("h3").textContent = "Trip details changed.";
  $("empty-state").querySelector("p").textContent = "Assess the updated trip details to refresh the risk result.";
}

async function initialise() {
  const today = new Date();
  const localDate = new Date(today.getTime() - today.getTimezoneOffset() * 60000).toISOString().slice(0, 10);
  $("travel-date").value = localDate;
  $("travel-date").min = localDate;
  $("weather-mode").addEventListener("change", () => {
    $("manual-weather").classList.toggle("hidden", $("weather-mode").value !== "manual");
  });
  $("trip-form").addEventListener("submit", assessTrip);
  $("trip-form").addEventListener("input", invalidateAssessment);
  $("trip-form").addEventListener("change", invalidateAssessment);
  $("itinerary-button").addEventListener("click", generateItinerary);
  $("retry-button").addEventListener("click", loadDestinations);
  await loadDestinations();
}

async function loadDestinations() {
  const button = $("assess-button");
  button.disabled = true;
  button.textContent = "Loading destinations…";
  $("load-error").classList.add("hidden");
  try {
    dataset = await api("/api/destinations");
    fillSelect($("origin"), dataset.origins);
    fillSelect($("destination"), dataset.destinations);
    if (dataset.destinations.some((item) => item.id === "kalash_bumburet")) $("destination").value = "kalash_bumburet";
    button.disabled = false;
  } catch (error) {
    $("load-error").querySelector("p").textContent = `Destinations could not be loaded. ${error.message}`;
    $("load-error").classList.remove("hidden");
  }
  button.textContent = "Assess trip risk";
}

document.addEventListener("DOMContentLoaded", initialise);
