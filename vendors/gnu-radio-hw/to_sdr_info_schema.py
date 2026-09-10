"""Convert gnu-radio-hw records into SDRInfoSchema.

This folder holds two different datasets with different shapes:

- ``output.json``  - the GNU Radio wiki "Summary Of Features For Some
  SDRs" table. Broad, but low confidence: it mixes vendors, has
  transcription errors and at least one misaligned row. ``source`` is set
  to ``"gnu-radio-wiki"`` so callers can down-weight it.
- ``output2.json`` - the comparison table on the Crowd Supply AntSDR
  E200 page (curated by MicroPhase). ``source`` -> ``"antsdr-comparison"``.

``to_sdr_info_schema`` dispatches on the keys present in the record.
"""

import re
from pathlib import Path

from sdr_prices import SDRInfoSchema
from sdr_prices.overrides import apply_overrides, load_overrides
from sdr_prices.parsing import (
    clean,
    norm_duplex,
    norm_open_source,
    parse_bits,
    parse_bool,
    parse_freq_range,
    parse_price_usd,
)

_OVERRIDES = load_overrides(Path(__file__).parent / "overrides.json")


def to_sdr_info_schema(record: dict) -> SDRInfoSchema | None:
    if "tuning_range" in record:
        schema = _from_wiki(record)
    elif "frequency_range" in record:
        schema = _from_comparison(record)
    else:
        return None
    return apply_overrides(schema, _OVERRIDES) if schema else None


# --------------------------------------------------------------------------
# GNU Radio wiki table
# --------------------------------------------------------------------------

def _wiki_channels(raw) -> tuple[int | None, int | None, str | None]:
    raw = clean(raw)
    if raw is None:
        return (None, None, None)
    if isinstance(raw, int):
        return (raw, raw, None)  # bare count: assume per-direction

    s = str(raw)
    low = s.lower()

    m = re.search(r"(\d+)\s*rx.*?(\d+)\s*tx", low)
    if m:
        return (int(m.group(1)), int(m.group(2)), s)

    if "rx only" in low or "rx-only" in low:
        m = re.search(r"\d+", low)
        return (int(m.group(0)) if m else None, 0, s)

    if re.fullmatch(r"\s*\d+\s*", s):
        n = int(s)
        return (n, n, None)

    m = re.match(r"\s*(\d+)", s)
    if m:
        n = int(m.group(1))
        return (n, n, s)  # keep the raw text, there was extra detail

    return (None, None, s)


def _join_fpga(model, gates) -> str | None:
    parts = [p for p in (clean(model), clean(gates)) if p]
    return ", ".join(parts) or None


def _from_wiki(record: dict) -> SDRInfoSchema | None:
    model = clean(record.get("model"))
    if not model:
        return None

    freq_raw = clean(record.get("tuning_range"))
    f_min, f_max = parse_freq_range(freq_raw)
    rx, tx, ch_note = _wiki_channels(record.get("channels"))
    p_min, p_max, p_raw = parse_price_usd(record.get("price_typical_us"))

    extra_keys = (
        "rx_noise_figure_db", "industrial_temperature_range", "temperature_sensors",
        "tcxo", "raw_bus_bandwidth", "dimensions", "extra_features", "clock_sync",
        "time_stamp_sync", "bias_t", "antclk_connectors", "cpubus_interface",
        "fpga_gates_dsp_slices", "gps_synchronization",
    )
    extra = {k: record[k] for k in extra_keys if record.get(k) not in (None, "")}

    return SDRInfoSchema(
        model=model,
        source="gnu-radio-wiki",
        rf_frequency_range=freq_raw,
        freq_min_hz=f_min,
        freq_max_hz=f_max,
        instantaneous_bandwidth=clean(record.get("max_rf_bandwidth")),
        tx_power=clean(record.get("transmit_power")),
        rf_chipset=clean(record.get("rf_chipset")),
        fpga=_join_fpga(record.get("fpga"), record.get("fpga_gates_dsp_slices")),
        adc_dac_resolution_bits=parse_bits(record.get("adcdac_resolution")),
        rx_channels=rx,
        tx_channels=tx,
        channels_note=ch_note,
        duplex=norm_duplex(record.get("duplex")),
        gps=parse_bool(record.get("gps_synchronization")),
        clock_stability_ppm=clean(record.get("frequency_stability")),
        interface=clean(record.get("businterface")),
        price_usd_min=p_min,
        price_usd_max=p_max,
        price_raw=p_raw,
        extra=extra,
    )


# --------------------------------------------------------------------------
# AntSDR E200 page comparison table
# --------------------------------------------------------------------------

def _from_comparison(record: dict) -> SDRInfoSchema | None:
    model = clean(record.get("model"))
    if not model:
        return None

    freq_raw = clean(record.get("frequency_range"))
    f_min, f_max = parse_freq_range(freq_raw)

    rx = record.get("receivers")
    tx = record.get("transmitter_channels")
    rx = rx if isinstance(rx, int) else None
    tx = tx if isinstance(tx, int) else None

    duplex = norm_duplex(record.get("duplex"))
    if duplex is None and tx == 0 and rx:
        duplex = "rx-only"

    return SDRInfoSchema(
        model=model,
        source="antsdr-comparison",
        rf_chipset=clean(record.get("chipset")),
        rf_frequency_range=freq_raw,
        freq_min_hz=f_min,
        freq_max_hz=f_max,
        instantaneous_bandwidth=clean(record.get("rf_bandwidth")),
        sample_rate=clean(record.get("sample_rate")),
        tx_power=clean(record.get("transmit_power")),
        fpga=clean(record.get("programmable_logic_gates")),
        adc_dac_resolution_bits=parse_bits(record.get("sample_depth")),
        embedded=parse_bool(record.get("embedded")),
        rx_channels=rx,
        tx_channels=tx,
        duplex=duplex,
        clock_stability_ppm=clean(record.get("oscillator_precision")),
        interface=clean(record.get("interface")),
        open_source_level=norm_open_source(record.get("open_source")),
    )
