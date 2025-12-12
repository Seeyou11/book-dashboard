const cardsEl = document.getElementById("cards");
const ratingSelect = document.getElementById("ratingFilter");
const priceMinInput = document.getElementById("priceMin");
const priceMaxInput = document.getElementById("priceMax");
const resetBtn = document.getElementById("resetFilters");
const countLabel = document.getElementById("countLabel");
const lastUpdated = document.getElementById("lastUpdated");

let chart;

function buildUrl() {
  const params = new URLSearchParams();
  if (ratingSelect.value) params.set("rating", ratingSelect.value);
  if (priceMinInput.value) params.set("price_min", priceMinInput.value);
  if (priceMaxInput.value) params.set("price_max", priceMaxInput.value);
  return `/books?${params.toString()}`;
}

async function fetchBooks() {
  try {
    const res = await fetch(buildUrl());
    const data = await res.json();
    renderCards(data);
    updateChart(data);
    countLabel.textContent = `${data.length} books`;
    lastUpdated.textContent = `Updated ${new Date().toLocaleTimeString()}`;
  } catch (err) {
    countLabel.textContent = "Failed to load books";
    console.error(err);
  }
}

function renderCards(books) {
  if (!books.length) {
    cardsEl.innerHTML = `<article class="card"><p>No books match these filters.</p></article>`;
    return;
  }

  cardsEl.innerHTML = books
    .map(
      (b) => `
      <article class="card">
        <div class="meta">
          <span class="badge">${b.rating} ★</span>
          <span class="availability">${b.availability}</span>
        </div>
        <h3>${b.title}</h3>
        <div class="meta">
          <strong>£${b.price.toFixed(2)}</strong>
          <a href="${b.product_url}" target="_blank" rel="noreferrer">View</a>
        </div>
      </article>
    `
    )
    .join("");
}

function updateChart(books) {
  const counts = [1, 2, 3, 4, 5].map(
    (star) => books.filter((b) => b.rating === star).length
  );

  const ctx = document.getElementById("ratingChart").getContext("2d");
  if (chart) chart.destroy();

  chart = new Chart(ctx, {
    type: "bar",
    data: {
      labels: ["1★", "2★", "3★", "4★", "5★"],
      datasets: [
        {
          label: "Books per rating",
          data: counts,
          backgroundColor: "rgba(56, 189, 248, 0.6)",
          borderColor: "#38bdf8",
          borderWidth: 1.5,
          borderRadius: 8,
        },
      ],
    },
    options: {
      plugins: {
        legend: { display: false },
      },
      scales: {
        x: {
          grid: { display: false },
        },
        y: {
          beginAtZero: true,
          grid: { color: "rgba(148, 163, 184, 0.2)" },
          ticks: { precision: 0 },
        },
      },
    },
  });
}

let debounceTimer;
function triggerFetch() {
  clearTimeout(debounceTimer);
  debounceTimer = setTimeout(fetchBooks, 200);
}

ratingSelect.addEventListener("change", triggerFetch);
priceMinInput.addEventListener("input", triggerFetch);
priceMaxInput.addEventListener("input", triggerFetch);
resetBtn.addEventListener("click", () => {
  ratingSelect.value = "";
  priceMinInput.value = "";
  priceMaxInput.value = "";
  fetchBooks();
});

// Optional live refresh every 30s
setInterval(fetchBooks, 30_000);
fetchBooks();

