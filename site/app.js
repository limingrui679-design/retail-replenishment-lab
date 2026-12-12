const get = (id) => document.getElementById(id);
const number = new Intl.NumberFormat("en-GB");
const labels = {
  recent: "Recent sales",
  two_week: "Two-week quantile",
  protected: "Lead-adjusted quantile",
  marginal: "Marginal allocation",
};
function node(tag, className, text) {
  const result = document.createElement(tag);
  if (className) result.className = className;
  if (text !== undefined) result.textContent = text;
  return result;
}
async function records(filename) {
  const response = await fetch("results/" + filename);
  if (!response.ok) throw new Error(filename);
  const [heading, ...lines] = (await response.text()).trim().split(/\r?\n/);
  const fields = heading.split(",");
  // Numeric and ISO-date fields in the project's generated CSV schema contain no commas.
  return lines.map((line) =>
    Object.fromEntries(
      line
        .split(",")
        .map((v, i) => [
          fields[i],
          ["date", "rule"].includes(fields[i]) ? v : Number(v),
        ]),
    ),
  );
}
function bars(path) {
  const max = Math.max(...path.map((r) => r.demand));
  const chart = node("div", "hist");
  for (const r of path) {
    const item = node("div", "bar");
    item.style.height = (100 * r.demand) / max + "%";
    item.title =
      r.date +
      " · " +
      number.format(r.filled) +
      " filled of " +
      number.format(r.demand);
    for (const [key, css] of [
      ["filled", "fill"],
      ["lost", "miss"],
    ]) {
      const part = node("i", css);
      part.style.height = (100 * r[key]) / r.demand + "%";
      item.append(part);
    }
    chart.append(item);
  }
  const foot = node("div", "graph-foot");
  const dateLabel = (value) =>
    new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "short",
      timeZone: "UTC",
    }).format(new Date(value));
  foot.append(
    node("span", "", dateLabel(path[0].date)),
    node("span", "", "Scale 0–" + number.format(max) + " units"),
    node("span", "", dateLabel(path.at(-1).date)),
  );
  get("sequence").replaceChildren(chart, foot);
}
function ranking(rows, selected) {
  const sorted = [...rows].sort((a, b) => a.cost - b.cost);
  const max = Math.max(...rows.map((r) => r.cost));
  get("ranking").replaceChildren(
    ...sorted.map((r) => {
      const row = node(
        "div",
        "rank" + (r.rule === selected ? " selected" : ""),
      );
      const label = node("div", "rank-label");
      label.append(
        node("span", "", labels[r.rule]),
        node("b", "", number.format(r.cost)),
      );
      const track = node("div", "track");
      const bar = node("i");
      bar.style.width = (r.cost / max) * 100 + "%";
      track.append(bar);
      row.append(label, track);
      return row;
    }),
  );
}
function render(summary, periods) {
  const matches = (r) =>
    r.lead_weeks === +get("lead").value &&
    r.cap_percent === +get("cap").value &&
    r.penalty === +get("penalty").value;
  const group = summary.filter(matches),
    rule = get("rule").value;
  const result = group.find((r) => r.rule === rule);
  const path = periods.filter((r) => matches(r) && r.rule === rule);
  for (const key of ["filled", "ending", "pipeline"])
    get(key).textContent = number.format(result[key]);
  get("fillNote").textContent =
    ((100 * result.filled) / result.demand).toFixed(1) +
    "% of recorded unit sales";
  bars(path);
  ranking(group, rule);
  get("ledger").replaceChildren(
    ...path.map((r) => {
      const tr = node("tr");
      for (const key of [
        "date",
        "opening",
        "purchased",
        "received",
        "filled",
        "lost",
        "ending",
        "pipeline",
      ]) {
        tr.append(
          node("td", "", key === "date" ? r[key] : number.format(r[key])),
        );
      }
      return tr;
    }),
  );
}
Promise.all([records("lead-summary.csv"), records("lead-periods.csv")])
  .then(([summary, periods]) => {
    const reference = periods.slice(0, 8);
    const max = Math.max(...reference.map((r) => r.demand));
    get("spark").replaceChildren(
      ...reference.map((r) => {
        const bar = node("i");
        bar.style.height = (100 * r.demand) / max + "%";
        bar.title = r.date + " · " + number.format(r.demand) + " units";
        return bar;
      }),
    );
    for (const id of ["lead", "cap", "penalty", "rule"])
      get(id).addEventListener("change", () => render(summary, periods));
    render(summary, periods);
  })
  .catch(() => {
    get("status").textContent =
      "The result tables could not load. Reload the page or download the period data below the planner.";
  });
