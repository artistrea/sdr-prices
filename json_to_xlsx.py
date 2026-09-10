"""Render sdrs.normalized.json as a comparison spreadsheet (sdrs.xlsx).

The first block of columns is the layout requested for the SDR survey
(Portuguese headers); the rest are extra fields from the schema that are
useful when comparing devices. Low-confidence rows (source
gnu-radio-wiki / antsdr-comparison) sort to the bottom and are marked in
the "Fonte" column.

Run: uv run json_to_xlsx.py
"""

import json
import re
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

SRC = Path(__file__).parent / "sdrs.normalized.json"
OUT = Path(__file__).parent / "sdrs.xlsx"

LOW_CONFIDENCE = {"gnu-radio-wiki", "antsdr-comparison"}

# extra-dict keys worth surfacing in the "Observações" column, in order
EXTRA_KEYS = [
    "bias_t", "tcxo", "gps_synchronization", "clock_sync", "time_stamp_sync",
    "rx_noise_figure_db", "temperature_sensors", "industrial_temperature_range",
    "supports_peer_to_peer_streaming", "raw_bus_bandwidth", "cpubus_interface",
    "antclk_connectors", "reconfigurable", "fpga_gates_dsp_slices",
    "extra_features", "dimensions",
]


def first_float(value):
    """Leading number in a string, or the number itself. None if none."""
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = re.search(r"-?\d+(?:\.\d+)?", value)
        if m:
            return float(m.group())
    return None


def sample_rate_msps(value):
    """sample_rate -> number in Msps (MS/s == MSPS == Msps already)."""
    return first_float(value)


def bandwidth_mhz(value):
    """instantaneous_bandwidth -> number in MHz (converts a GHz string)."""
    n = first_float(value)
    if n is None:
        return value or ""
    if isinstance(value, str) and re.search(r"gh?z", value, re.I):
        n *= 1000
    return n


def tx_power_dbm(value):
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        m = re.search(r"(-?\d+(?:\.\d+)?)\s*dbm", value, re.I)
        if m:
            return float(m.group(1))
        return value  # keep odd strings like "±0.5V / +4 dBm" visible
    return ""


def hz_pretty(hz):
    if hz is None:
        return None
    hz = float(hz)
    if hz >= 1e9:
        return f"{hz / 1e9:g} GHz"
    if hz >= 1e6:
        return f"{hz / 1e6:g} MHz"
    if hz >= 1e3:
        return f"{hz / 1e3:g} kHz"
    return f"{hz:g} Hz"


def faixa_rf(r):
    if r.get("rf_frequency_range"):
        return r["rf_frequency_range"]
    lo, hi = hz_pretty(r.get("freq_min_hz")), hz_pretty(r.get("freq_max_hz"))
    if lo and hi:
        return f"{lo} - {hi}"
    return lo or hi or ""


def canais(r):
    rx, tx = r.get("rx_channels"), r.get("tx_channels")
    parts = []
    if rx is not None or tx is not None:
        parts.append(f"{rx if rx is not None else '?'}RX / "
                     f"{tx if tx is not None else '?'}TX")
        rxn, txn = rx or 0, tx or 0
        if rxn >= 2 and txn >= 2:
            parts.append(f"MIMO {rxn}x{txn}")
        elif rxn >= 2:
            parts.append(f"{rxn}x RX coerente")
    if r.get("channels_note"):
        parts.append(r["channels_note"])
    return " · ".join(parts)


def preco(r):
    lo, hi, raw = r.get("price_usd_min"), r.get("price_usd_max"), r.get("price_raw")
    if lo is not None and hi is not None:
        return f"US$ {lo:,.0f}" if lo == hi else f"US$ {lo:,.0f} – {hi:,.0f}"
    if lo is not None:
        return f"US$ {lo:,.0f}"
    return raw or ""


def preco_num(r):
    """Plain number for sorting: price_usd_min, else max, else the first
    number found in price_raw (handles '~ US$ 16,750 (est.)')."""
    for key in ("price_usd_min", "price_usd_max"):
        if isinstance(r.get(key), (int, float)):
            return float(r[key])
    raw = r.get("price_raw")
    if isinstance(raw, str):
        m = re.search(r"\d[\d,]*(?:\.\d+)?", raw)
        if m:
            return float(m.group().replace(",", ""))
    return ""


def yes_no(v):
    return {True: "Sim", False: "Não"}.get(v, "")


def duplex(v):
    return {"full": "full", "half": "half",
            "rx-only": "RX only", "tx-only": "TX only"}.get(v, v or "")


def observacoes(r):
    extra = r.get("extra") or {}
    bits = []
    for k in EXTRA_KEYS:
        if k in extra and extra[k] not in (None, "", False):
            val = "sim" if extra[k] is True else extra[k]
            bits.append(f"{k}: {val}")
    return "; ".join(bits)


# (header, value function, column width, wrap?)
COLUMNS = [
    ("Fabricante",                     lambda r: r.get("manufacturer") or "", 22, False),
    ("Nome",                           lambda r: r.get("model") or "",        26, False),
    ("Descrição resumida",             lambda r: r.get("description") or "",   40, True),
    ("Faixa RF",                       faixa_rf,                               22, False),
    ("Dispositivos (acessórios inclusos)", lambda r: "",                       26, True),
    ("Duplex (full/half)",             lambda r: duplex(r.get("duplex")),      14, False),
    ("Taxa de amostragem (Msps)",      lambda r: sample_rate_msps(r.get("sample_rate")), 16, False),
    ("Canais (MIMO)",                  canais,                                 30, True),
    ("Conexão com PC",                 lambda r: r.get("interface") or "",     26, False),
    ("Preço",                          preco,                                  16, False),
    ("Preço (US$)",                    preco_num,                              12, False),
    ("Link do site/datasheet",         lambda r: r.get("datasheet_url") or "", 34, False),
    ("Link para compra",               lambda r: r.get("purchase_url") or "",  34, False),
    # --- extras ---
    ("Banda instantânea (MHz)",        lambda r: bandwidth_mhz(r.get("instantaneous_bandwidth")), 16, False),
    ("Potência TX (dBm)",              lambda r: tx_power_dbm(r.get("tx_power")), 14, False),
    ("Resolução ADC/DAC (bits)",       lambda r: r.get("adc_dac_resolution_bits") if r.get("adc_dac_resolution_bits") is not None else "", 14, False),
    ("Chipset RF",                     lambda r: r.get("rf_chipset") or "",    28, False),
    ("FPGA",                           lambda r: r.get("fpga") or "",          30, False),
    ("GPS/GPSDO",                      lambda r: yes_no(r.get("gps")),         10, False),
    ("Standalone (embarcado)",         lambda r: yes_no(r.get("embedded")),    12, False),
    ("Nível open source",              lambda r: r.get("open_source_level") or "", 18, False),
    ("Form factor",                    lambda r: r.get("form_factor") or "",   18, False),
    ("Disponibilidade",                lambda r: r.get("availability") or "",  16, False),
    ("Estabilidade de clock",          lambda r: r.get("clock_stability_ppm") or "", 20, False),
    ("Fonte",                          lambda r: (r.get("source") or "")
                                       + ("  (baixa confiança)" if r.get("source") in LOW_CONFIDENCE else ""), 22, False),
    ("Observações (campo extra)",      observacoes,                            40, True),
]

LINK_COLS = {"Link do site/datasheet", "Link para compra"}


def main():
    rows = json.loads(SRC.read_text(encoding="utf-8"))
    rows.sort(key=lambda r: (r.get("source") in LOW_CONFIDENCE,
                             (r.get("manufacturer") or "~").lower(),
                             (r.get("model") or "").lower()))

    wb = Workbook()
    ws = wb.active
    ws.title = "SDRs"

    header_fill = PatternFill("solid", fgColor="1F3864")
    header_font = Font(bold=True, color="FFFFFF")
    link_font = Font(color="0563C1", underline="single")
    top = Alignment(vertical="top", wrap_text=True)

    for c, (name, _fn, width, _wrap) in enumerate(COLUMNS, 1):
        cell = ws.cell(row=1, column=c, value=name)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(vertical="center", wrap_text=True)
        ws.column_dimensions[get_column_letter(c)].width = width

    for rr, row in enumerate(rows, 2):
        for c, (name, fn, _w, wrap) in enumerate(COLUMNS, 1):
            value = fn(row)
            cell = ws.cell(row=rr, column=c, value=value)
            if wrap:
                cell.alignment = top
            else:
                cell.alignment = Alignment(vertical="top")
            if name in LINK_COLS and isinstance(value, str) and value.startswith("http"):
                cell.hyperlink = value
                cell.font = link_font
            if name == "Preço (US$)" and isinstance(value, float):
                cell.number_format = "#,##0"

    ws.freeze_panes = "C2"                       # keep Fabricante + Nome visible
    ws.auto_filter.ref = (
        f"A1:{get_column_letter(len(COLUMNS))}{len(rows) + 1}"
    )
    ws.row_dimensions[1].height = 30

    wb.save(OUT)
    low = sum(1 for r in rows if r.get("source") in LOW_CONFIDENCE)
    print(f"{len(rows)} rows -> {OUT.name}  "
          f"({len(rows) - low} primary, {low} low-confidence duplicates)")


if __name__ == "__main__":
    main()
