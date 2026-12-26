const SPOOL_SELECT_ENTITY = "select.bambuddy_spule";

class SpoolLabelPrintCard extends HTMLElement {
  setConfig(config) { this.config = config || {}; }
  connectedCallback() {
    if (this._hass) {
      if (this.data || this.status) this.render();
      else if (!this._loaded) { this._loaded = true; this.load(); }
    }
  }
  set hass(hass) {
    const previous = this._relevantStateSignature;
    this._hass = hass;
    if (!this._loaded) {
      this._loaded = true;
      this.load();
      return;
    }
    const next = this.relevantStateSignature();
    if (this.isConnected && next !== previous) {
      this._relevantStateSignature = next;
      this.syncSpoolSelection();
      this.render();
    }
  }
  relevantStateSignature() {
    const select = this._hass?.states?.[SPOOL_SELECT_ENTITY];
    const connection = this.connectionEntity ? this._hass?.states?.[this.connectionEntity] : null;
    const image = this.imageEntity ? this._hass?.states?.[this.imageEntity] : null;
    return JSON.stringify({
      selectState: select?.state,
      selectedSpoolId: select?.attributes?.selected_spool_id,
      options: select?.attributes?.options,
      connection: connection?.state,
      image: image?.attributes?.entity_picture,
    });
  }
  async request(command, data = {}) {
    return this._hass.callWS({type: "spool_label_print/" + command, ...data});
  }
  async load() {
    this.status = "Lade BamBuddy-Lager …";
    this.render();
    try {
      this.data = await this.request("get_data");
      this.printer = this.config.printer || this.data.default_printer || this.data.printers[0]?.entity_id || "";
      this.connectionEntity = this.data.printer_connection_entity || "";
      this.imageEntity = this.data.printer_image_entity || "";
      this.status = "";
    } catch (e) {
      this.status = e.message || "Fehler beim Laden";
    }
    this.render();
  }
  get spoolSelectState() {
    return this._hass?.states?.[SPOOL_SELECT_ENTITY] || null;
  }
  spoolIdFromOption(option) {
    const match = String(option ?? "").match(/\(#(\d+)\)\s*$/);
    if (!match) return null;
    const spoolId = Number(match[1]);
    return Number.isSafeInteger(spoolId) && spoolId > 0 ? spoolId : null;
  }
  syncSpoolSelection() {
    const select = this.spoolSelectState;
    const value = select?.attributes?.selected_spool_id;
    const attributeId = (typeof value === "number" ||
      (typeof value === "string" && /^\d+$/.test(value)))
      ? Number(value)
      : null;
    this._selectedSpoolId = Number.isSafeInteger(attributeId) && attributeId > 0
      ? attributeId
      : this.spoolIdFromOption(select?.state);
    this._selectedSpoolOption = select?.state || "";
  }
  get selectedSpoolId() {
    const localId = this._selectedSpoolId;
    if (Number.isSafeInteger(localId) && localId > 0) return localId;

    const select = this.spoolSelectState;
    const value = select?.attributes?.selected_spool_id;
    const attributeId = (typeof value === "number" ||
      (typeof value === "string" && /^\d+$/.test(value)))
      ? Number(value)
      : null;
    if (Number.isSafeInteger(attributeId) && attributeId > 0) return attributeId;

    return this.spoolIdFromOption(select?.state);
  }
  async selectSpool(option) {
    const spoolId = this.spoolIdFromOption(option);
    if (!spoolId) {
      this._selectedSpoolId = null;
      this._selectedSpoolOption = option;
      this.status = "Keine gültige Spule ausgewählt.";
      this.render();
      return;
    }

    // Keep the user's choice available while Home Assistant propagates the
    // select entity state update to this card.
    this._selectedSpoolId = spoolId;
    this._selectedSpoolOption = option;
    this.image = "";
    this.status = "Filament wird ausgewählt …";
    this.render();
    try {
      await this._hass.callService("select", "select_option", {
        entity_id: SPOOL_SELECT_ENTITY,
        option,
      });
      this.status = "";
      this.render();
    } catch (e) {
      this.syncSpoolSelection();
      this.status = e.message || "Filament konnte nicht ausgewählt werden";
      this.render();
    }
  }
  async createPreview() {
    const spoolId = this.selectedSpoolId;
    if (!spoolId) {
      this.status = "Bitte zuerst ein Filament auswählen.";
      this.render();
      return;
    }
    this.status = "Erstelle Vorschau …";
    this.render();
    try {
      const r = await this.request("preview", {entry_id: this.data.entry_id, spool_id: spoolId});
      this.image = r.image;
      this.status = "";
    } catch (e) {
      this.status = e.message || "Vorschau fehlgeschlagen";
    }
    this.render();
  }
  isPrinterOnline() {
    const state = this.connectionEntity ? this._hass?.states?.[this.connectionEntity]?.state : null;
    return state === "on";
  }
  async print() {
    const spoolId = this.selectedSpoolId;
    if (!spoolId || !this.printer || !this.isPrinterOnline()) return;
    this.status = "Druckauftrag wird übergeben …";
    this.render();
    try {
      const result = await this.request("print", {
        entry_id: this.data.entry_id,
        spool_id: spoolId,
        printer_entity: this.printer,
      });
      if (result?.image) this.image = result.image;
      this.status = "Druckauftrag übergeben.";
    } catch (e) {
      this.status = e.message || "Drucken fehlgeschlagen";
    }
    this.render();
  }
  render() {
    if (!this._hass || !this.isConnected) return;
    if (!this.data) {
      this.innerHTML = '<ha-card header="Spool Label Print"><div class="content">' +
        this.esc(this.status || "Initialisiere …") +
        ' <mwc-button id="reload">Neu laden</mwc-button></div></ha-card>';
      this.querySelector("#reload")?.addEventListener("click", () => this.load());
      return;
    }

    const spoolSelect = this.spoolSelectState;
    const spoolOptions = spoolSelect?.attributes?.options || [];
    const selectedOption = this._selectedSpoolOption || spoolSelect?.state || "";
    const selectedSpoolId = this.selectedSpoolId;
    const online = this.isPrinterOnline();
    const connectionText = online ? "Bluetooth verbunden" : "Bluetooth nicht verbunden";
    const connectionIcon = online ? "mdi:bluetooth" : "mdi:bluetooth-off";
    const lastLabelPath = this.imageEntity
      ? this._hass?.states?.[this.imageEntity]?.attributes?.entity_picture
      : "";
    const lastLabelImage = lastLabelPath
      ? (this._hass.hassUrl ? this._hass.hassUrl(lastLabelPath) : lastLabelPath)
      : "";
    const optionsHtml = spoolOptions.map(option =>
      '<option value="' + this.esc(option) + '"' +
      (option === selectedOption ? " selected" : "") + '>' +
      this.esc(option) + '</option>'
    ).join("");

    this.innerHTML = '<ha-card header="Spool Label Print"><div class="content">' +
      '<label for="spool">Filament</label>' +
      '<select id="spool" ' + (spoolSelect ? "" : "disabled") + '>' +
      (spoolSelect ? optionsHtml : '<option>Entity nicht gefunden: ' + SPOOL_SELECT_ENTITY + '</option>') +
      '</select>' +
      '<div class="connection ' + (online ? "online" : "offline") + '">' +
      '<ha-icon icon="' + connectionIcon + '"></ha-icon><span>' +
      this.esc(connectionText) + '</span></div>' +
      '<div class="actions"><mwc-button id="preview" raised>Vorschau</mwc-button>' +
      '<mwc-button id="print" raised ' +
      (online && selectedSpoolId ? "" : "disabled") + '>Drucken</mwc-button></div>' +
      (this.image ? '<div class="preview"><div class="image-title">Aktuelle Vorschau</div>' +
        '<img src="' + this.esc(this.image) + '" alt="Etikettvorschau"></div>' : '') +
      (this.imageEntity ? '<div class="last-label"><div class="image-title">Zuletzt gedrucktes Etikett</div>' +
        (lastLabelImage
          ? '<img src="' + this.esc(lastLabelImage) + '" alt="Zuletzt gedrucktes NIIMBOT-Etikett">'
          : '<div class="image-empty"><ha-icon icon="mdi:image-off-outline"></ha-icon>' +
            '<span>Noch kein Etikett vorhanden</span></div>') + '</div>' : '') +
      '<p class="status">' + this.esc(this.status || "") + '</p></div></ha-card>';

    this._relevantStateSignature = this.relevantStateSignature();
    this.querySelector("#spool")?.addEventListener("change", e => this.selectSpool(e.target.value));
    this.querySelector("#preview")?.addEventListener("click", () => this.createPreview());
    this.querySelector("#print")?.addEventListener("click", () => this.print());

    const style = document.createElement("style");
    style.textContent = '.content{padding:18px}label{display:block;font-weight:600;margin:8px 0 7px}.connection{display:flex;align-items:center;gap:9px;margin-top:16px;padding:10px 12px;border-radius:10px;font-weight:600;font-size:.92em}.connection ha-icon{--mdc-icon-size:22px;flex:none}.connection.online{background:rgba(46,125,50,.12);color:var(--success-color)}.connection.offline{background:var(--secondary-background-color);color:var(--disabled-text-color)}select{box-sizing:border-box;width:100%;padding:12px;border:1px solid var(--divider-color);border-radius:10px;background:var(--card-background-color);color:var(--primary-text-color);font:inherit}.actions{display:flex;gap:14px;margin:20px 0 16px}.actions mwc-button{flex:1;min-height:48px;--mdc-typography-button-font-size:14px}.actions mwc-button:not([disabled]){box-shadow:0 2px 5px rgba(0,0,0,.18);border-radius:10px}.preview,.last-label{text-align:center;background:var(--secondary-background-color);padding:12px;border-radius:10px;margin-top:12px}.image-title{font-weight:600;font-size:.9em;margin-bottom:10px}.preview img,.last-label img{max-width:100%;height:auto;object-fit:contain}.image-empty{min-height:150px;box-sizing:border-box;border:1px dashed var(--outline-color,var(--disabled-text-color));border-radius:8px;display:flex;flex-direction:column;align-items:center;justify-content:center;gap:10px;color:var(--secondary-text-color);font-size:.9em;padding:18px}.image-empty ha-icon{--mdc-icon-size:32px;opacity:.65}.status{color:var(--secondary-text-color)}';
    this.querySelector(".content").append(style);
  }
  esc(v) {
    return String(v ?? "").replace(/[&<>"']/g, c =>
      ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c])
    );
  }
  getCardSize() { return 5; }
}
customElements.define("spool-label-print-card", SpoolLabelPrintCard);
window.customCards = window.customCards || [];
window.customCards.push({
  type: "spool-label-print-card",
  name: "Spool Label Print",
  description: "BamBuddy Filamentetiketten vorschauen und drucken."
});
