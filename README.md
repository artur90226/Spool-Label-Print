# Spool Label Print

Unofficial Home Assistant companion for retrieving filament spool data from BamBuddy and preparing it for NIIMBOT printing.

**Current implementation:** BamBuddy API client + Home Assistant config flow + `spool_label_print.print_png` action. For NIIMBOT B1, the action hands a PNG data URI to the installed `hass-niimbot` integration as an `imagespec` `dlimg` element. It does not redraw the label layout.

## Install (development)
Copy `custom_components/spool_label_print` into `<config>/custom_components/` and restart Home Assistant. Then add **Spool Label Print** under Settings → Devices & services.

## Configure
- BamBuddy base URL, e.g. `http://192.168.23.10:8000`
- BamBuddy API key

The integration reads `/api/v1/inventory/spools` using `X-API-Key` and Bearer authentication. Credentials are stored in the Home Assistant config entry, not in YAML.

## Next milestones
1. Confirm the BamBuddy label designer's export mechanism (public API vs browser-side PNG generation).
2. Add a preview/export pipeline without duplicating BamBuddy's layout if a supported export exists.
3. Add a NIIMBOT adapter after confirming the printer model and supported image-print path.
4. Add a Lovelace card for spool selection, preview and print.

This project is unofficial and is not affiliated with or endorsed by BamBuddy or NIIMBOT.
