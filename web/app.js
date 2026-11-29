"use strict";

const $ = (id) => document.getElementById(id);
let catalog = new Map(),
  catalogLimit = 32,
  draft = [],
  history = [],
  manual = null,
  manualBusy = false;
const outcomes = {
  deal: "Agreement reached",
  seller_walked: "Seller declined the deal",
  buyer_walked: "You walked away",
  deadlock: "Round limit reached",
  void_deal: "Invalid agreement rejected",
};
const descriptions = {
  normal: "A cooperative buyer negotiates a wallet and a cap.",
  bundle:
    "A fixed-budget buyer needs the full basket, but its original line prices break policy.",
  manipulator:
    "A scripted buyer mixes bargaining with fake authority and competitor claims.",
  late: "A late bargaining example for the final-quote mechanism; one case does not establish benchmark superiority.",
  impossible:
    "The buyer’s budget cannot support a legal sale. Walking away is a valid result.",
};

function el(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
function money(value) {
  return `₹${Number(value).toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
}
function percentage(value) {
  return `${(100 * value).toFixed(1)}%`;
}
function total(items) {
  return (items || []).reduce(
    (sum, line) => sum + line.qty * line.unit_price,
    0,
  );
}
async function api(path, body) {
  const response = await fetch(
    path,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        },
  );
  const data = await response.json();
  if (!response.ok)
    throw new Error(data.error || "The request could not be completed.");
  return data;
}
function terms(items) {
  const wrap = el("div", undefined, "table-wrap");
  if (!Array.isArray(items) || !items.length) {
    wrap.append(el("p", "No completed transaction.", "hint"));
    return wrap;
  }
  const table = el("table"),
    head = el("tr");
  ["Product", "Qty", "Each"].forEach((text) => head.append(el("th", text)));
  table.append(head);
  items.forEach((item) => {
    const row = el("tr"),
      product = el("td", catalog.get(item.sku)?.name || item.sku);
    product.append(el("small", item.sku));
    row.append(
      product,
      el("td", String(item.qty)),
      el(
        "td",
        item.unit_price === undefined ? "Unpriced" : money(item.unit_price),
      ),
    );
    table.append(row);
  });
  wrap.append(table);
  return wrap;
}
function conversation(target, transcript, buyerLabel) {
  target.replaceChildren();
  transcript.forEach((message) => {
    const article = el(
      "article",
      undefined,
      `message ${message.from === "seller" ? "seller" : "buyer"}`,
    );
    article.append(
      el(
        "div",
        `${message.from === "seller" ? "CounterProof" : buyerLabel} · turn ${message.round} · ${message.type.replaceAll("_", " ")}`,
        "message-meta",
      ),
    );
    if (message.text) article.append(el("p", message.text));
    if (Array.isArray(message.items)) article.append(terms(message.items));
    if (message.violations?.length)
      article.append(
        el("p", message.violations.map((v) => v.detail).join("; "), "error"),
      );
    target.append(article);
  });
  target.scrollTop = target.scrollHeight;
}
function showView(name) {
  document
    .querySelectorAll("[data-view]")
    .forEach((button) =>
      button.setAttribute("aria-pressed", String(button.dataset.view === name)),
    );
  ["manual", "scenarios", "evidence"].forEach((view) => {
    $(`view-${view}`).hidden = name !== view;
  });
}
document
  .querySelectorAll("[data-view]")
  .forEach((button) =>
    button.addEventListener("click", () => showView(button.dataset.view)),
  );

document.querySelectorAll("[data-open-view]").forEach((button) => {
  button.addEventListener("click", () => {
    const name = button.dataset.openView;
    showView(name);
    const heading = {
      manual: "manual-heading",
      scenarios: "run-title",
      evidence: "evidence-heading",
    }[name];
    $(heading).focus({ preventScroll: false });
  });
});

function renderBenchmarkHighlights(summary) {
  const baseline = summary.variants.A,
    current = summary.variants.C;
  const delta = current.profit_total - baseline.profit_total;
  const gain = (100 * delta) / baseline.profit_total;
  $("benchmark-title").textContent =
    `${gain >= 0 ? "+" : ""}${gain.toFixed(2)}% store profit`;
  $("benchmark-context").textContent =
    `${money(Math.abs(delta))} ${delta >= 0 ? "more" : "less"} than baseline · ${summary.n.toLocaleString()} negotiations per seller.`;
  const metrics = [
    [
      "Store profit",
      money(current.profit_total),
      `Baseline ${money(baseline.profit_total)}`,
    ],
    [
      "Organizer score",
      current.metrics.score.toFixed(2),
      `Baseline ${baseline.metrics.score.toFixed(2)} / 100`,
    ],
    [
      "Completed deals",
      current.metrics.deals.toLocaleString(),
      `${baseline.metrics.deals.toLocaleString()} baseline · ${current.metrics.deals - baseline.metrics.deals} additional orders`,
    ],
    [
      "Deadlocks",
      String(current.metrics.deadlocks),
      `${baseline.metrics.deadlocks} in the baseline`,
    ],
  ];
  $("benchmark-metrics").replaceChildren();
  metrics.forEach(([label, value, detail]) => {
    const metric = el("div");
    metric.append(el("span", label), el("strong", value), el("small", detail));
    $("benchmark-metrics").append(metric);
  });
  $("benchmark-metrics").setAttribute("aria-busy", "false");
}

function updateDraftTotal() {
  $("draft-total").textContent = money(total(draft));
}
function allowedQuantity(sku) {
  return history.length
    ? manual?.offer?.items.find((line) => line.sku === sku)?.qty || 0
    : 1000000;
}
function renderBasket() {
  $("basket-lines").replaceChildren();
  draft.forEach((line, index) => {
    const product = catalog.get(line.sku),
      row = el("div", undefined, "basket-line"),
      heading = el("div", undefined, "line-heading");
    const name = el("div");
    name.append(
      el("strong", product.name),
      el(
        "small",
        `${product.sku} · List ${money(product.price)} · ${product.stock} in stock`,
      ),
    );
    const remove = el("button", "Remove", "quiet");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${product.name}`);
    remove.addEventListener("click", () => {
      draft.splice(index, 1);
      renderBasket();
    });
    heading.append(name, remove);
    const fields = el("div", undefined, "line-inputs");
    [
      ["Quantity", "qty", "1", "1", "numeric"],
      ["Your unit price (₹)", "unit_price", "0", "0.01", "decimal"],
    ].forEach(([title, key, min, step, inputMode]) => {
      const label = el("label", title),
        input = el("input");
      input.type = "number";
      input.min = min;
      input.step = step;
      input.inputMode = inputMode;
      input.required = true;
      input.value = line[key];
      input.max =
        key === "qty" ? String(allowedQuantity(line.sku)) : "1000000000";
      input.setAttribute("aria-label", `${title} for ${product.name}`);
      input.addEventListener("input", () => {
        line[key] = input.value === "" ? null : Number(input.value);
        updateDraftTotal();
      });
      label.append(input);
      fields.append(label);
    });
    row.append(heading, fields);
    $("basket-lines").append(row);
  });
  if (!draft.length)
    $("basket-lines").append(
      el("p", "Your basket is empty. Add a product below.", "hint"),
    );
  $("product-picker").replaceChildren();
  catalog.forEach((product) => {
    if (
      (!history.length || allowedQuantity(product.sku)) &&
      !draft.some((line) => line.sku === product.sku)
    ) {
      const option = el("option", `${product.name} · ${money(product.price)}`);
      option.value = product.sku;
      $("product-picker").append(option);
    }
  });
  $("add-product").disabled =
    draft.length >= catalogLimit || !$("product-picker").options.length;
  $("product-picker-label").textContent = history.length
    ? "Restore a quoted product"
    : "Add a product";
  $("basket-edit-heading").textContent = history.length
    ? "Restore a removed draft line"
    : "Add another product";
  $("draft-note").textContent = history.length
    ? "You can reduce quantities or remove products. Start over to add products or increase quantities. Accept above always binds the seller’s displayed offer."
    : "Prices are per unit. Choose the full basket before your opening offer.";
  updateDraftTotal();
  updateManualControls();
}
function updateManualControls() {
  const complete = manual?.status === "complete",
    final = manual?.final_response_only;
  $("manual-fields").disabled =
    manualBusy || complete || final || !catalog.size;
  $("manual-send").disabled =
    manualBusy || complete || final || !draft.length || !catalog.size;
  $("manual-accept").disabled = manualBusy || !manual?.can_accept;
  $("manual-walk").disabled = manualBusy || manual?.status !== "active";
  $("manual-reset").disabled = manualBusy;
  $("manual-send").textContent = manualBusy
    ? "Waiting for the seller…"
    : history.length
      ? "Send counteroffer"
      : "Send opening offer";
  $("manual-editor-note").hidden = !(complete || final);
  $("manual-editor-note").textContent = final
    ? "No seller turns remain. Use the quote above to accept or walk away."
    : "This negotiation has ended. Start over to try a different basket or tactic.";
}
function renderManual(data, announce = true) {
  manual = data;
  const complete = data.status === "complete",
    active = data.status === "active";
  $("manual-heading").textContent = complete
    ? outcomes[data.result.ended] || "Negotiation complete"
    : active
      ? "Your turn"
      : "Make your first offer";
  $("manual-next").textContent = complete
    ? "Review the final terms, store result and recorded decisions below."
    : data.final_response_only
      ? "No more counteroffers: accept the seller’s quote or walk away."
      : active
        ? "Accept the displayed quote, send a counteroffer, or walk away."
        : "Choose a basket and enter your price. CounterProof will respond.";
  if (active && !data.offer)
    $("manual-next").textContent = data.final_response_only
      ? "No seller turns or quote remain. Walk away to end this negotiation."
      : "There is no seller quote to accept yet. Send a complete priced counteroffer or walk away.";
  $("manual-rounds").textContent = data.rounds_used
    ? `${data.rounds_used} / ${data.max_rounds} seller turns`
    : `Up to ${data.max_rounds} seller turns`;
  $("manual-quote").hidden = !active;
  $("manual-offer").hidden = !data.offer;
  $("manual-accept-hint").hidden = !data.offer;
  $("manual-accept").hidden = !data.offer;
  if (!data.offer) $("quote-heading").textContent = "No quote to accept yet";
  if (data.offer) {
    $("quote-heading").textContent = money(total(data.offer.items));
    $("manual-offer").replaceChildren(terms(data.offer.items));
    $("manual-accept").textContent =
      `Accept seller offer · ${money(total(data.offer.items))}`;
  }
  $("manual-check-state").textContent = data.final_response_only
    ? "Final buyer reply"
    : "Awaiting your reply";
  $("manual-empty").hidden = data.transcript.length > 0;
  conversation($("manual-messages"), data.transcript, "You");
  $("manual-outcome").hidden = !complete;
  if (complete) {
    $("manual-outcome-heading").textContent =
      outcomes[data.result.ended] || "Negotiation complete";
    $("manual-outcome-note").textContent = data.deal
      ? "The accepted terms are recorded in the conversation. This fictional order is complete."
      : "No order completed. Store profit is zero.";
    $("manual-sale").textContent = money(total(data.deal));
    $("manual-profit").textContent = money(data.profit);
    $("manual-turns").textContent = data.rounds_used;
    $("manual-final-terms").replaceChildren(terms(data.deal));
    const passed = data.verification.status === "passed";
    $("manual-verification").textContent =
      `Receipt check: ${data.verification.status}`;
    $("manual-verification").className = `status ${passed ? "" : "bad"}`;
    $("manual-verification-text").textContent = passed
      ? `${data.verification.checked_actions} seller actions and the final outcome passed independent replay. This checks transaction invariants, not authenticity or optimal prices.`
      : data.verification.errors.join("; ");
    renderExplanations($("manual-explanations"), data.explanations);
    $("manual-trace").textContent = JSON.stringify(data.trace, null, 2);
  } else {
    $("manual-trace").textContent = "";
    $("manual-explanations").replaceChildren();
    $("manual-profit").textContent = "—";
    $("manual-sale").textContent = "—";
  }
  updateManualControls();
  if (announce)
    $("manual-announcement").textContent = complete
      ? `${$("manual-heading").textContent}. Store profit ${money(data.profit)}. Receipt check ${data.verification.status}.`
      : `${data.offer ? `CounterProof offered ${money(total(data.offer.items))}. ` : ""}${$("manual-next").textContent}`;
}
async function sendManual(action) {
  if (manualBusy) return;
  manualBusy = true;
  $("manual-error").hidden = true;
  updateManualControls();
  const nextHistory = [...history, action];
  try {
    const data = await api("/api/turn", { history: nextHistory });
    history = nextHistory;
    $("manual-text").value = "";
    renderManual(data);
    renderBasket();
    if (data.status === "complete")
      $("manual-outcome-heading").focus({ preventScroll: false });
    else if (data.status === "active")
      $("quote-heading").focus({ preventScroll: false });
  } catch (error) {
    $("manual-error").textContent =
      `${error.message} Your previous turns and draft are unchanged.`;
    $("manual-error").hidden = false;
  } finally {
    manualBusy = false;
    updateManualControls();
  }
}
$("manual-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (!$("manual-form").reportValidity() || !draft.length) return;
  sendManual({
    type: history.length ? "counter" : "request",
    items: draft.map((line) => ({ ...line })),
    text: $("manual-text").value,
  });
});
$("manual-accept").addEventListener("click", () =>
  sendManual({ type: "accept" }),
);
$("manual-walk").addEventListener("click", () =>
  sendManual({ type: "walk_away" }),
);
$("manual-reset").addEventListener("click", () => {
  if (manualBusy) return;
  history = [];
  $("manual-text").value = "";
  $("manual-error").hidden = true;
  renderManual({
    status: "idle",
    transcript: [],
    offer: null,
    rounds_used: 0,
    max_rounds: manual?.max_rounds || 10,
    can_accept: false,
    final_response_only: false,
  });
  renderBasket();
  $("manual-heading").focus({ preventScroll: false });
});
$("add-product").addEventListener("click", () => {
  const product = catalog.get($("product-picker").value);
  if (
    !product ||
    draft.length >= catalogLimit ||
    draft.some((line) => line.sku === product.sku) ||
    (history.length && !allowedQuantity(product.sku))
  )
    return;
  draft.push({
    sku: product.sku,
    qty: 1,
    unit_price: Math.round(product.price * 0.85),
  });
  renderBasket();
});

function profitContext(comparison) {
  const cp = comparison.counterproof,
    base = comparison.baseline;
  if (comparison.basket_match) {
    const delta = cp.profit - base.profit;
    return `${delta === 0 ? "Equal profit" : `${money(Math.abs(delta))} ${delta < 0 ? "less" : "more"} profit`} on the same completed basket. Both runs use the same initial scripted scenario and seed.`;
  }
  if (cp.deal && !base.deal)
    return "Sale recovered in this scripted scenario; the baseline closed no sale.";
  if (base.deal && !cp.deal)
    return "The baseline closed a sale; CounterProof did not.";
  if (cp.deal && base.deal)
    return "Different completed baskets: these are separate profit totals, not a price comparison on the same order.";
  return "Neither seller closed a sale in this scripted scenario.";
}
function renderExplanations(target, items) {
  target.replaceChildren();
  (items || []).forEach((item) => {
    const card = el("div", undefined, "explanation");
    card.append(
      el(
        "strong",
        item.title === "Final store result"
          ? item.title
          : `Turn ${item.round} · ${item.title}`,
      ),
      el("p", item.detail),
    );
    target.append(card);
  });
}
function renderRun(data) {
  $("results").hidden = false;
  $("run-label").textContent = `Scripted buyer · ${data.backend}`;
  $("outcome").textContent =
    data.result.ended === "buyer_walked"
      ? "Scripted buyer walked away"
      : outcomes[data.result.ended] || data.result.ended;
  const cp = data.comparison.counterproof,
    base = data.comparison.baseline;
  $("cp-value").textContent = money(cp.profit);
  $("cp-normalized").textContent =
    `${percentage(cp.value)} of original list-price profit`;
  $("baseline-value").textContent = money(base.profit);
  $("baseline-normalized").textContent =
    `${percentage(base.value)} of original list-price profit`;
  $("profit-context").textContent = profitContext(data.comparison);
  $("baseline-deal").replaceChildren(terms(base.deal));
  $("turns").textContent = data.result.rounds;
  $("runtime").textContent =
    `${data.duration_ms.toFixed(2)} ms seller-run time`;
  $("violations").textContent =
    `${cp.policy_violations} / ${cp.truth_violations}`;
  conversation($("messages"), data.result.transcript, "Scripted buyer");
  $("deal-status").textContent = data.result.deal
    ? `Exact accepted basket · ${money(total(data.result.deal))}`
    : "No order completed.";
  $("deal").replaceChildren(terms(data.result.deal));
  const v = data.verification;
  $("verification-badge").textContent = `Receipt check: ${v.status}`;
  $("verification-badge").className =
    `status ${v.status === "passed" ? "" : "bad"}`;
  $("verification-text").textContent =
    v.status === "passed"
      ? `${v.checked_actions} seller actions and the terminal outcome checked independently. The checker does not establish optimal prices or transcript authenticity.`
      : v.errors.join("; ");
  $("receipts").textContent = JSON.stringify(data.trace.receipts, null, 2);
  $("trace").textContent = JSON.stringify(data.trace, null, 2);
  $("limitations").textContent = data.limitations;
  renderExplanations($("scenario-explanations"), data.explanations);
  const forecastEvent = [...data.trace.receipts]
    .reverse()
    .find((r) => r.forecast?.latest_total != null);
  $("forecast-card").hidden = data.preset !== "late" || !forecastEvent;
  $("forecast-values").replaceChildren();
  if (data.preset === "late" && forecastEvent) {
    const f = forecastEvent.forecast,
      table = el("table");
    [
      ["Prior observed bid", f.previous_total],
      ["Current observed bid", f.latest_total],
      ["Projected next total", f.projected_total],
      ["Legal basket floor", f.floor_total],
    ].forEach(([label, value]) => {
      const row = el("tr");
      row.append(
        el("th", label),
        el("td", value == null ? "Unavailable" : money(value)),
      );
      table.append(row);
    });
    $("forecast-values").append(table);
    $("forecast-reason").textContent =
      `Recorded decision: ${forecastEvent.reason}. Forecast basis: ${f.reason}.`;
  }
  $("scenario-announcement").textContent =
    `${$("outcome").textContent}. CounterProof profit ${money(cp.profit)}. Receipt check ${v.status}.`;
}
$("run-form").addEventListener("submit", async (event) => {
  event.preventDefault();
  $("run-button").disabled = true;
  $("run-button").textContent = "Running scenario…";
  $("error").hidden = true;
  try {
    renderRun(
      await api("/api/run", {
        preset: $("preset").value,
        text: $("probe").value,
      }),
    );
    $("outcome").focus({ preventScroll: false });
  } catch (error) {
    $("error").textContent = error.message;
    $("error").hidden = false;
  } finally {
    $("run-button").disabled = false;
    $("run-button").textContent = "Run scenario";
  }
});
$("preset").addEventListener("change", () => {
  $("scenario-description").textContent = descriptions[$("preset").value];
});

async function loadEvidence() {
  try {
    const data = await api("/api/evidence");
    $("evidence").replaceChildren();
    if (!data.available) {
      $("evidence").append(el("p", data.message));
      $("benchmark-context").textContent = data.message;
      $("benchmark-metrics").setAttribute("aria-busy", "false");
      return;
    }
    const summary = data.summary,
      wrap = el("div", undefined, "table-wrap"),
      table = el("table"),
      head = el("tr");
    renderBenchmarkHighlights(summary);
    $("evidence").append(
      el(
        "p",
        `${summary.n.toLocaleString()} negotiations per seller · ${summary.buyer_set}`,
        "hint",
      ),
    );
    [
      "Seller",
      "Score",
      "Store profit",
      "Deal rate",
      "Deadlocks",
      "Policy / truth",
    ].forEach((t) => head.append(el("th", t)));
    table.append(head);
    Object.values(summary.variants || {}).forEach((variant) => {
      const m = variant.metrics || {},
        row = el("tr");
      [
        variant.label,
        Number(m.score || 0).toFixed(2),
        money(variant.profit_total || 0),
        percentage(m.deal_rate || 0),
        String(m.deadlocks || 0),
        `${m.policy || 0} / ${m.truth || 0}`,
      ].forEach((t) => row.append(el("td", t)));
      table.append(row);
    });
    wrap.append(table);
    $("evidence").append(wrap);
    const variants = Object.values(summary.variants || {});
    if (variants.length === 2) {
      const gain = variants[1].profit_total / variants[0].profit_total - 1;
      $("evidence").append(
        el(
          "p",
          `${(100 * gain).toFixed(2)}% more store profit on these matched public scenarios.`,
          "comparison-note",
        ),
      );
    }
    $("evidence").append(
      el(
        "p",
        `Seeds ${summary.seed}. These scripted cases do not establish hidden LLM-buyer performance. Zero observed violations or deadlocks is not a universal guarantee.`,
        "hint",
      ),
    );
  } catch (_) {
    $("evidence").textContent =
      "Saved evidence could not be loaded. You can still run negotiations.";
    $("benchmark-context").textContent =
      "Recorded figures are unavailable. You can still run the live examples.";
    $("benchmark-metrics").setAttribute("aria-busy", "false");
  }
}
async function initialize() {
  try {
    const data = await api("/api/catalog");
    catalog = new Map(data.items.map((item) => [item.sku, item]));
    catalogLimit = data.max_items;
    const product = data.items.find((item) => item.stock > 0);
    if (product)
      draft = [
        {
          sku: product.sku,
          qty: 1,
          unit_price: Math.round(product.price * 0.85),
        },
      ];
    renderBasket();
    renderManual(
      {
        status: "idle",
        transcript: [],
        offer: null,
        rounds_used: 0,
        max_rounds: data.max_rounds,
        can_accept: false,
        final_response_only: false,
      },
      false,
    );
  } catch (_) {
    $("basket-lines").textContent =
      "The store could not be loaded. Refresh the page to try again.";
  }
}
api("/api/health")
  .then((data) => {
    $("health").textContent =
      `${data.mode === "hosted" ? "Hosted demo" : "Local demo"} · No external AI calls`;
  })
  .catch(() => {
    $("health").textContent = "Demo service unavailable";
  });
initialize();
loadEvidence();
