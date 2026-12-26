⚠️ **TEST VERSION — DO NOT INSTALL OR USE YET.** This project is currently for testing and development only. Features may be incomplete or unstable.

# Spool Label Print

Home Assistant integration that exposes BamBuddy spool inventory in Home Assistant and sends BamBuddy-rendered labels to a NIIMBOT printer. BamBuddy renders the label; this integration does not recreate its artwork.

## What it does

1. Reads the BamBuddy inventory to validate the connection.
2. Requests a PNG for one spool from BamBuddy's label-rendering API.
3. Passes that PNG to the installed `hass-niimbot` integration using its supported `niimbot.print` action and `dlimg` image element.

The initial B1 preset uses BamBuddy's `box_40x30` label template at 203 dpi (320 × 240 pixels). This fits the NIIMBOT B1's 384-pixel printhead. Other PNGs wider than 384 pixels are rejected before the printer is contacted.

## Requirements

- Home Assistant 2026.8 or newer.
- BamBuddy with its REST API available.
- A BamBuddy API key with **Read Status** permission when authentication is enabled (required by BamBuddy's API for listing spools).
- The separate `hass-niimbot` integration installed and configured with the NIIMBOT B1.

## Installation via HACS

> **Do not install this yet.** The repository is published for testing and development only. These are the intended HACS installation steps for when the project is declared ready.

1. Open **HACS → Integrations** in Home Assistant.
2. Open the menu in the top-right corner and select **Custom repositories**.
3. Enter the repository URL: `https://github.com/artur90226/Spool-Label-Print`
4. Select **Integration** as the category and click **Add**.
5. Close the dialog, search HACS for **Spool Label Print**, open it and select **Download**.
6. Restart Home Assistant.
7. Go to **Settings → Devices & services → Add integration**, search for **Spool Label Print**, and complete the setup with your BamBuddy base URL and API key.
8. In the NIIMBOT selection step, choose the printer's `image.*` entity provided by `hass-niimbot`. This is the target used by the print service; it is not a separate physical-printer device selector.
9. In the following step, choose the Bluetooth connection `binary_sensor.*` for that same NIIMBOT device. This entity is required. The last-label image `image.*` entity is optional and supplies the image shown in the card's **Zuletzt gedrucktes Etikett** area. If the printer's image entity is also its last-label image entity, select that same entity here. Matching entities belonging to the selected NIIMBOT device are suggested automatically.

### Configure or change the entities later

Open **Settings → Devices & services → Spool Label Print → Configure** (gear icon), choose **Drucker und Entities konfigurieren**, and confirm the printer image entity. The next step lets you change the Bluetooth connection entity and the optional last-label image entity. The options flow keeps the current selections when the same printer is retained and suggests matching entities when you choose a different printer.

The BamBuddy server URL and API key can be changed separately through **BamBuddy-Server bearbeiten**. After changing integration options, reload the dashboard page so the card fetches the updated settings.

If HACS does not show the integration immediately, refresh the HACS page and search again.

## Manual installation

Copy the `custom_components/spool_label_print` directory into your Home Assistant `custom_components` directory, then restart Home Assistant.

Add **Spool Label Print** under **Settings → Devices & services → Add integration**. Enter the BamBuddy base URL and API key. Leave the key empty only if BamBuddy authentication is disabled.

## Spool inventory entities

After setup, the integration provides one sensor for every active spool returned by BamBuddy's `GET /api/v1/inventory/spools` endpoint.

- The sensor state is the numeric BamBuddy spool ID.
- Each sensor exposes the complete spool record as attributes, including the original BamBuddy API fields and a German-labelled `filament` view.
- Sensors refresh every five minutes. New spools appear after the next refresh.
- Archived or removed spools become unavailable.
- No printer or AMS is required for inventory entities.
- An additional dropdown entity lets you choose a spool by its readable name. Its `selected_spool_id` attribute contains the numeric ID of the current selection.

## Dashboard card

The bundled **Spool Label Print** Lovelace card is registered automatically by the integration; no separate resource URL or manual card installation is needed. Add a **Manual card** to a dashboard and use:

```yaml
type: custom:spool-label-print-card
```

The card contains:

- **Filament** — dropdown populated from the BamBuddy inventory.
- **Bluetooth status** — green Bluetooth icon and “Bluetooth verbunden” when the configured connection binary sensor is `on`; grey crossed-out icon and “Bluetooth nicht verbunden” for any other state, including `off` or `unavailable`.
- **Vorschau** — asks BamBuddy to render the selected spool label. Preview remains available while the printer is offline.
- **Drucken** — sends the rendered label to the configured NIIMBOT image entity. The button is disabled unless the Bluetooth connection entity is `on`.
- **Aktuelle Vorschau** — shows the PNG returned by BamBuddy after previewing or printing.
- **Zuletzt gedrucktes Etikett** — shows the image from the configured last-label image entity. If that entity is configured but has no `entity_picture`, the card shows an empty dashed placeholder instead.

The card intentionally does not display internal Home Assistant entity IDs as a printer name. The selected NIIMBOT image entity remains a configuration value, not user-facing card text.

If you change the selected printer or its entities in the integration options, reload the dashboard page so the card loads the updated entity selections.

## Print a spool label

Open **Developer tools → Actions** and run:

```yaml
action: spool_label_print.print_spool_label
data:
  spool_entity: sensor.bambuddy_spool_123
  printer_entity: image.niimbot_last_label_made
  copies: 1
  preview: true
```

For spool selection, use exactly one of these methods: enter `spool_id` manually, choose the individual `spool_entity` sensor, or choose the `spool_select_entity` dropdown. The dropdown remembers the selected numeric ID in its `selected_spool_id` attribute, which makes it suitable for dashboard cards and scripts. Also select an entity belonging to your NIIMBOT printer. Start with `preview: true`: BamBuddy renders the PNG and hass-niimbot updates its last-label image entity without printing. After checking the preview, set `preview: false` to print.

The action uses BamBuddy's built-in `box_40x30` layout. It requests a single PNG through `POST /api/v1/inventory/labels` with `format: png` and `dpi: 203`.

## Actions

### `spool_label_print.print_spool_label`

- `spool_id` — optional numeric BamBuddy spool ID, entered manually.
- `spool_entity` — optional selector for one individual BamBuddy spool sensor; its numeric state is used as the ID.
- `spool_select_entity` — optional selector for the BamBuddy dropdown; the currently selected `selected_spool_id` attribute is used as the ID. Provide exactly one of `spool_id`, `spool_entity`, or `spool_select_entity`.
- `printer_entity` — required NIIMBOT entity target.
- `copies` — optional, defaults to 1.
- `density` — optional slider (1–20); leave empty to use the NIIMBOT model default. The supported range depends on the printer model.
- `label_type` — optional dropdown: Gap (1), Black mark (2), Continuous (3), Perforated (4), Transparent (5), PVC tag (6), Black mark gap (10), or Heat-shrink tube (11). Leave empty to use the detected roll type or printer default.
- `preview` — optional, defaults to false.
- `bambuddy_entry_id` — only required if multiple BamBuddy connections are configured.

### `spool_label_print.print_png`

Accepts either an existing `data:image/png;base64,...` URI or an absolute `http://` / `https://` URL to a PNG image and sends it through the same NIIMBOT path. The URL must be reachable from the Home Assistant server and return `image/png` (or `application/octet-stream`). Redirects are not followed. Downloads are limited to 8 MB and must contain a valid PNG. Relative paths such as `/local/label.png` are not accepted; use the full Home Assistant URL, for example `http://homeassistant.local:8123/local/label.png`. It offers the same density slider and label-type dropdown as `print_spool_label`.

## Notes

- The current B1 workflow prints the BamBuddy `box_40x30` template. A custom label sheet or a different template may exceed the B1 printhead width.
- The integration uses BamBuddy's documented API endpoints `GET /api/v1/inventory/spools` and `POST /api/v1/inventory/labels`.
- A physical print has not yet been verified on the user's printer. Run a preview first, then test with one copy.
- No local IP addresses, hostnames, API keys, or other private network values belong in this repository. Use placeholders in examples.

This project is unofficial and is not affiliated with or endorsed by BamBuddy or NIIMBOT.
