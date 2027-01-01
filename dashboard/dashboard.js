const formatNumber = new Intl.NumberFormat("en-US", { maximumFractionDigits: 0 });
const formatOneDecimal = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 1,
  minimumFractionDigits: 1,
});
const formatPercent = new Intl.NumberFormat("en-US", {
  maximumFractionDigits: 2,
  minimumFractionDigits: 2,
  signDisplay: "always",
});
const svgNamespace = "http://www.w3.org/2000/svg";

const elements = {
  region: document.querySelector("#region-filter"),
  municipality: document.querySelector("#municipality-filter"),
  year: document.querySelector("#year-filter"),
  population: document.querySelector("#population-value"),
  populationFoot: document.querySelector("#population-foot"),
  sales: document.querySelector("#sales-value"),
  activity: document.querySelector("#activity-value"),
  price: document.querySelector("#price-value"),
  priceFoot: document.querySelector("#price-foot"),
  caption: document.querySelector("#selection-caption"),
  dataRange: document.querySelector("#data-range"),
  rankingCaption: document.querySelector("#ranking-caption"),
  rankingChart: document.querySelector("#ranking-chart"),
  rankingEmpty: document.querySelector("#ranking-empty"),
  trendCaption: document.querySelector("#trend-caption"),
  trendChart: document.querySelector("#trend-chart"),
  changeSummary: document.querySelector("#change-summary"),
  table: document.querySelector("#municipality-table"),
  tableCount: document.querySelector("#table-count"),
};

let data;
let municipalityRows;
let indexRows;

function option(value, label) {
  const element = document.createElement("option");
  element.value = value;
  element.textContent = label;
  return element;
}

function uniqueBy(rows, key, labelKey) {
  const values = new Map(rows.map((row) => [row[key], row[labelKey]]));
  return [...values.entries()].sort((a, b) => a[1].localeCompare(b[1]));
}

function setupFilters() {
  const regions = uniqueBy(municipalityRows, "region_code", "region_name");
  elements.region.replaceChildren(option("all", "All regions"));
  for (const [code, name] of regions) {
    elements.region.append(option(code, name));
  }
  elements.region.value = regions.some(([code]) => code === "MK01") ? "MK01" : "all";

  const years = [...new Set(municipalityRows.map((row) => row.year))].sort((a, b) => b - a);
  for (const year of years) {
    elements.year.append(option(String(year), String(year)));
  }
  elements.year.value = String(years[0]);

  elements.region.addEventListener("change", () => {
    updateMunicipalityOptions();
    render();
  });
  elements.municipality.addEventListener("change", render);
  elements.year.addEventListener("change", render);
  updateMunicipalityOptions();
}

function updateMunicipalityOptions() {
  const regionCode = elements.region.value;
  const rows = regionCode === "all"
    ? municipalityRows
    : municipalityRows.filter((row) => row.region_code === regionCode);
  const municipalities = uniqueBy(rows, "municipality_code", "municipality_name");
  elements.municipality.replaceChildren(option("all", "All municipalities"));
  for (const [code, name] of municipalities) {
    elements.municipality.append(option(code, name));
  }
}

function selectedRows() {
  const year = Number(elements.year.value);
  return municipalityRows.filter((row) => (
    row.year === year
    && (elements.region.value === "all" || row.region_code === elements.region.value)
    && (elements.municipality.value === "all" || row.municipality_code === elements.municipality.value)
  ));
}

function currentRegion() {
  if (elements.region.value !== "all") {
    return elements.region.value;
  }
  const rows = selectedRows();
  const codes = [...new Set(rows.map((row) => row.region_code))];
  if (codes.length === 1) {
    return codes[0];
  }
  return "all";
}

function setMetrics(rows) {
  const population = rows.reduce((total, row) => total + (row.population ?? 0), 0);
  const salesRows = rows.filter((row) => row.sales_count !== null);
  const sales = salesRows.reduce((total, row) => total + row.sales_count, 0);
  const activity = population ? (1000 * sales) / population : null;
  const pricedRows = rows.filter((row) => row.price_per_m2_eur !== null && row.sales_count > 0);
  const priceSales = pricedRows.reduce((total, row) => total + row.sales_count, 0);
  const weightedPrice = priceSales
    ? pricedRows.reduce((total, row) => total + row.price_per_m2_eur * row.sales_count, 0) / priceSales
    : null;

  elements.population.textContent = formatNumber.format(population);
  elements.sales.textContent = salesRows.length ? formatNumber.format(sales) : "n/a";
  elements.activity.textContent = activity === null ? "n/a" : formatOneDecimal.format(activity);
  elements.price.textContent = weightedPrice === null ? "n/a" : `€${formatNumber.format(weightedPrice)}`;
  elements.populationFoot.textContent = rows.length === 1 ? "Residents in selected municipality" : "Residents in selected area";
  elements.priceFoot.textContent = rows.length === 1
    ? "EUR per m² · published municipality price"
    : "Sales-weighted mean of published municipality prices";
  elements.caption.textContent = rows.length === 1
    ? `${rows[0].municipality_name} · ${rows[0].region_name} · ${rows[0].year}`
    : `${rows.length} municipalities in ${elements.region.value === "all" ? "Finland" : elements.region.selectedOptions[0].text}`;
}

function svgElement(name, attrs = {}, text = null) {
  const node = document.createElementNS(svgNamespace, name);
  for (const [key, value] of Object.entries(attrs)) {
    node.setAttribute(key, value);
  }
  if (text !== null) {
    node.textContent = text;
  }
  return node;
}

function renderRanking(rows) {
  const chart = elements.rankingChart;
  chart.replaceChildren();
  const ranked = rows
    .filter((row) => row.sales_per_1000_residents !== null)
    .sort((a, b) => b.sales_per_1000_residents - a.sales_per_1000_residents)
    .slice(0, 8);

  elements.rankingEmpty.hidden = ranked.length > 0;
  elements.rankingCaption.textContent = ranked.length
    ? "Top municipalities by reported housing sales"
    : "";
  chart.setAttribute("viewBox", `0 0 520 ${Math.max(48, ranked.length * 38 + 12)}`);
  chart.setAttribute("aria-label", ranked.length
    ? `Top ${ranked.length} municipalities by housing sales per 1,000 residents`
    : "No published market activity");
  if (!ranked.length) {
    return;
  }

  const maximum = Math.max(...ranked.map((row) => row.sales_per_1000_residents), 0.1);
  for (const [index, row] of ranked.entries()) {
    const y = index * 38 + 4;
    chart.append(svgElement("text", { x: 0, y: y + 15, class: "chart-label" }, row.municipality_name));
    chart.append(svgElement("rect", { x: 164, y, width: 268, height: 19, rx: 5, class: "bar-track" }));
    chart.append(svgElement("rect", {
      x: 164,
      y,
      width: Math.max(2, (268 * row.sales_per_1000_residents) / maximum),
      height: 19,
      rx: 5,
      class: "bar-fill",
    }));
    chart.append(svgElement(
      "text",
      { x: 444, y: y + 14, class: "chart-value" },
      formatOneDecimal.format(row.sales_per_1000_residents),
    ));
  }
}

function renderTrend() {
  const regionCode = currentRegion();
  elements.trendChart.replaceChildren();
  elements.changeSummary.replaceChildren();

  if (regionCode === "all") {
    elements.trendCaption.textContent = "Select one region to view its official price-index trend.";
    elements.trendChart.setAttribute("viewBox", "0 0 440 210");
    elements.trendChart.setAttribute("aria-label", "Select one region to display the price index trend");
    return;
  }

  const series = indexRows
    .filter((row) => row.region_code === regionCode)
    .sort((a, b) => a.year - b.year);
  if (!series.length) {
    elements.trendCaption.textContent = "No published index for this region.";
    elements.trendChart.setAttribute("viewBox", "0 0 440 210");
    elements.trendChart.setAttribute("aria-label", "No published regional price index");
    return;
  }

  const regionName = series[0].region_name;
  elements.trendCaption.textContent = `${regionName} · nominal and inflation-adjusted index`;
  elements.trendChart.setAttribute("viewBox", "0 0 440 210");
  elements.trendChart.setAttribute(
    "aria-label",
    `${regionName} nominal and real housing price index from ${series[0].year} to ${series.at(-1).year}, 2015 equals 100`,
  );
  const values = series.flatMap((row) => [row.nominal_index_2015, row.real_index_2015]);
  const min = Math.floor(Math.min(...values) / 10) * 10;
  const max = Math.ceil(Math.max(...values) / 10) * 10;
  const left = 38;
  const top = 14;
  const width = 386;
  const height = 150;
  const x = (index) => left + (width * index) / Math.max(series.length - 1, 1);
  const y = (value) => top + height - ((value - min) / Math.max(max - min, 1)) * height;

  for (let tick = min; tick <= max; tick += 10) {
    const tickY = y(tick);
    elements.trendChart.append(svgElement("line", {
      x1: left, y1: tickY, x2: left + width, y2: tickY, class: "chart-grid",
    }));
    elements.trendChart.append(svgElement("text", {
      x: 2, y: tickY + 4, class: "chart-value",
    }, String(tick)));
  }

  const pathFor = (key) => series.map((row, index) => (
    `${index === 0 ? "M" : "L"}${x(index)},${y(row[key])}`
  )).join(" ");
  elements.trendChart.append(svgElement("path", { d: pathFor("nominal_index_2015"), class: "trend-nominal" }));
  elements.trendChart.append(svgElement("path", { d: pathFor("real_index_2015"), class: "trend-real" }));

  for (const [index, row] of series.entries()) {
    elements.trendChart.append(svgElement("circle", {
      cx: x(index), cy: y(row.nominal_index_2015), r: 3.5, class: "trend-dot-nominal",
    }));
    elements.trendChart.append(svgElement("circle", {
      cx: x(index), cy: y(row.real_index_2015), r: 3.5, class: "trend-dot-real",
    }));
    if (index % 2 === 0 || index === series.length - 1) {
      elements.trendChart.append(svgElement("text", {
        x: x(index), y: 187, "text-anchor": "middle", class: "chart-value",
      }, String(row.year)));
    }
  }

  const last = series.at(-1);
  const previous = series.at(-2);
  const annualChange = (label, value) => {
    const item = document.createElement("span");
    item.append(document.createTextNode(`${label}: `));
    const strong = document.createElement("strong");
    strong.textContent = value === null ? "n/a" : `${formatPercent.format(value)}%`;
    item.append(strong);
    return item;
  };
  elements.changeSummary.append(
    annualChange(`${last.year} nominal change`, last.nominal_change_pct),
    annualChange(`${last.year} real change`, last.real_change_pct),
    annualChange("Nominal change since 2015", 100 * (last.nominal_index_2015 / 100 - 1)),
  );
}

function renderTable(rows) {
  const sorted = [...rows].sort((a, b) => {
    const aValue = a.sales_per_1000_residents ?? -1;
    const bValue = b.sales_per_1000_residents ?? -1;
    return bValue - aValue || a.municipality_name.localeCompare(b.municipality_name);
  });
  elements.table.replaceChildren();
  for (const row of sorted) {
    const tr = document.createElement("tr");
    const name = document.createElement("td");
    name.textContent = row.municipality_name;
    if (row.is_combined_from_merged_municipalities) {
      const badge = document.createElement("span");
      badge.className = "combined-tag";
      badge.textContent = "combined";
      badge.title = "Sales include municipalities merged into this municipality";
      name.append(badge);
    }
    tr.append(name);
    for (const value of [
      formatNumber.format(row.population),
      row.sales_count === null ? "n/a" : formatNumber.format(row.sales_count),
      row.sales_per_1000_residents === null ? "n/a" : formatOneDecimal.format(row.sales_per_1000_residents),
      row.price_per_m2_eur === null ? "withheld" : `€${formatNumber.format(row.price_per_m2_eur)}`,
    ]) {
      const cell = document.createElement("td");
      cell.textContent = value;
      tr.append(cell);
    }
    elements.table.append(tr);
  }
  elements.tableCount.textContent = `${sorted.length} municipalities`;
}

function render() {
  const rows = selectedRows();
  setMetrics(rows);
  renderRanking(rows);
  renderTrend();
  renderTable(rows);
}

async function initialize() {
  const response = await fetch("data.json");
  if (!response.ok) {
    throw new Error(`Could not load dashboard data (${response.status}).`);
  }
  data = await response.json();
  municipalityRows = data.municipality_market;
  indexRows = data.regional_price_index;

  const years = municipalityRows.map((row) => row.year);
  elements.dataRange.textContent = `Municipality series: ${Math.min(...years)}–${Math.max(...years)} · Source: Statistics Finland`;
  setupFilters();
  render();
}

initialize().catch((error) => {
  document.querySelector("main").replaceChildren();
  const message = document.createElement("p");
  message.className = "load-error";
  message.textContent = `Dashboard data could not be loaded: ${error.message}`;
  document.querySelector("main").append(message);
});
