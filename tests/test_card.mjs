import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { runInThisContext } from "node:vm";

let Card;
globalThis.HTMLElement = class HTMLElement {};
globalThis.customElements = {
  define(name, constructor) {
    assert.equal(name, "spool-label-print-card");
    Card = constructor;
  },
};
globalThis.window = { customCards: [] };

const sourcePath = new URL(
  "../custom_components/spool_label_print/www/spool-label-print-card.js",
  import.meta.url,
);
runInThisContext(readFileSync(sourcePath, "utf8"), {
  filename: sourcePath.pathname,
});
assert.ok(Card, "card class was registered");

function makeCard(spoolState) {
  const card = new Card();
  card._hass = {
    states: {
      "select.bambuddy_spule": spoolState,
    },
    callService: async () => {},
  };
  card.syncSpoolSelection();
  card.render = () => {};
  return card;
}

const stateFallback = makeCard({
  state: "PLA Basic (#123)",
  attributes: { options: ["PLA Basic (#123)"] },
});
assert.equal(stateFallback.selectedSpoolId, 123, "selected option ID is parsed");

const attributeState = makeCard({
  state: "PLA Basic (#123)",
  attributes: { selected_spool_id: 456, options: ["PLA Basic (#123)"] },
});
assert.equal(attributeState.selectedSpoolId, 456, "entity attribute takes precedence");

const calls = [];
const immediateSelection = makeCard({
  state: "Old filament (#12)",
  attributes: { selected_spool_id: 12, options: ["Old filament (#12)", "PLA (#34)"] },
});
immediateSelection._hass.callService = async (...args) => calls.push(args);
await immediateSelection.selectSpool("PLA (#34)");
assert.equal(immediateSelection.selectedSpoolId, 34, "new choice is usable before HA state propagation");
assert.equal(immediateSelection.status, "", "selection status clears after service success");
assert.deepEqual(calls, [["select", "select_option", {
  entity_id: "select.bambuddy_spule",
  option: "PLA (#34)",
}]]);

let renderCount = 0;
const stableCard = makeCard({
  state: "PLA (#123)",
  attributes: { selected_spool_id: 123, options: ["PLA (#123)"] },
});
stableCard._loaded = true;
stableCard.isConnected = true;
stableCard.render = () => { renderCount += 1; };
stableCard._relevantStateSignature = stableCard.relevantStateSignature();
stableCard.hass = {
  states: {
    ...stableCard._hass.states,
    "sensor.unrelated": { state: "updated", attributes: {} },
  },
};
assert.equal(renderCount, 0, "unrelated HA updates do not rebuild the card");

const offlinePreview = makeCard({
  state: "PLA (#34)",
  attributes: { selected_spool_id: 34, options: ["PLA (#34)"] },
});
offlinePreview.data = { entry_id: "entry-1" };
offlinePreview.isPrinterOnline = () => false;
const requests = [];
offlinePreview.request = async (...args) => {
  requests.push(args);
  return { image: "data:image/png;base64,preview" };
};
await offlinePreview.createPreview();
assert.equal(requests.length, 1, "preview request is allowed while printer is offline");
assert.equal(requests[0][0], "preview");
assert.equal(requests[0][1].spool_id, 34);
console.log("Card selection and preview tests passed.");
