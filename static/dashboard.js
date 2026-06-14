"use strict";

const REFRESH_MS = 5000;
const charts = {}; // slot_id -> Chart instance

function rangeHours() {
  return Number(document.getElementById("range").value);
}

function fmt(n, digits = 0) {
  return n === null || n === undefined ? "—" : Number(n).toFixed(digits);
}

function cardHtml(slot) {
  const low = slot.below_threshold;
  const qty =
    slot.estimated_quantity != null && slot.unit
      ? `~${fmt(slot.estimated_quantity, 1)} ${slot.unit} left`
      : slot.net_grams != null
      ? `${fmt(slot.net_grams)} g left`
      : "no reading yet";
  const pct = slot.percent != null ? slot.percent : 0;
  return `
    <div class="card-head">
      <h2>${slot.name}</h2>
      <div class="percent">${slot.percent != null ? fmt(slot.percent) + "%" : "—"}</div>
    </div>
    <div class="bar"><span style="width:${Math.max(0, Math.min(100, pct))}%"></span></div>
    <div class="meta">
      ${qty} · threshold ${fmt(slot.low_threshold_pct)}%
      ${low ? '<span class="badge">Low</span>' : ""}
    </div>
    <div class="chart-wrap"><canvas id="chart-${slot.id}"></canvas></div>
  `;
}

async function loadHistory(slotId) {
  try {
    const res = await fetch(`/api/slots/${slotId}/history?hours=${rangeHours()}`);
    const points = await res.json();
    const labels = points.map((p) => new Date(p.ts).toLocaleString());
    const data = points.map((p) => p.percent);

    const ctx = document.getElementById(`chart-${slotId}`);
    if (!ctx) return;

    if (charts[slotId]) {
      charts[slotId].data.labels = labels;
      charts[slotId].data.datasets[0].data = data;
      charts[slotId].update("none");
    } else {
      charts[slotId] = new Chart(ctx, {
        type: "line",
        data: {
          labels,
          datasets: [
            {
              label: "% remaining",
              data,
              borderColor: "#2f81f7",
              backgroundColor: "rgba(47,129,247,0.15)",
              fill: true,
              tension: 0.25,
              pointRadius: 0,
              borderWidth: 2,
            },
          ],
        },
        options: {
          responsive: true,
          maintainAspectRatio: false,
          scales: {
            y: { min: 0, max: 100, ticks: { color: "#8b98a5" }, grid: { color: "#2d3640" } },
            x: { display: false },
          },
          plugins: { legend: { display: false } },
        },
      });
    }
  } catch (e) {
    /* leave the existing chart in place on transient errors */
  }
}

async function refresh() {
  const statusEl = document.getElementById("status");
  try {
    const res = await fetch("/api/slots");
    const slots = await res.json();
    const container = document.getElementById("slots");

    for (const slot of slots) {
      let card = document.getElementById(`card-${slot.id}`);
      if (!card) {
        card = document.createElement("section");
        card.className = "card";
        card.id = `card-${slot.id}`;
        container.appendChild(card);
      }
      card.classList.toggle("low", !!slot.below_threshold);
      card.innerHTML = cardHtml(slot);
    }

    await Promise.all(slots.map((s) => loadHistory(s.id)));
    statusEl.textContent = "updated " + new Date().toLocaleTimeString();
  } catch (e) {
    statusEl.textContent = "connection lost…";
  }
}

document.getElementById("range").addEventListener("change", refresh);
refresh();
setInterval(refresh, REFRESH_MS);
