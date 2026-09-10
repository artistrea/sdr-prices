from dataclasses import dataclass, field
from typing import Any, Literal

Duplex = Literal["full", "half", "rx-only", "tx-only"]


@dataclass
class SDRInfoSchema:
    """Normalized view of a single SDR, produced by each vendor's
    ``to_sdr_info_schema.py`` and concatenated by ``aggregate.py``.

    Conventions:
    - Unknown / not-provided values are ``None`` (never the string "N/A"),
      so "missing" is always machine-detectable.
    - Messy real-world strings are kept verbatim in a ``*_raw`` field and,
      where useful, also parsed into numbers (frequency, price). Parsing is
      best-effort; the raw string stays authoritative.
    - Anything a source provides that doesn't map to a field below goes in
      ``extra`` rather than growing the core schema (e.g. noise figure,
      exact dimensions, funding %, bias-tee, temp sensors).

    Source coverage today (rough):
    - crowdsupply : model, manufacturer, description, price(none), links
    - nuand       : model, manufacturer, description, price, purchase_url
    - ni-ettus    : model, freq range, bandwidth, channels, interface, gps
    - gnu-radio   : nearly everything, but low confidence (mixed vendors,
      transcription errors) -> keep ``source`` so callers can down-weight it
    """

    # --- identity / provenance ---
    model: str
    manufacturer: str | None = None
    source: str | None = None          # dataset of origin: "nuand", "crowdsupply", "ni-ettus", "gnu-radio-wiki"
    sku: str | None = None             # manufacturer part number / SKU / project id
    description: str | None = None

    # --- RF front end ---
    rf_frequency_range: str | None = None   # verbatim, e.g. "70 MHz - 6 GHz"
    freq_min_hz: float | None = None        # parsed, best-effort
    freq_max_hz: float | None = None
    instantaneous_bandwidth: str | None = None   # analog RF bandwidth, e.g. "56 MHz"
    sample_rate: str | None = None               # digital rate, e.g. "61.44 MSPS"
    tx_power: str | None = None                   # e.g. "10 dBm", "0 to 10 dBm"; None on rx-only
    rf_chipset: str | None = None

    # --- digital / compute ---
    fpga: str | None = None                       # model + size, e.g. "Zynq 7020, 85k LE"
    adc_dac_resolution_bits: int | None = None    # e.g. 12
    embedded: bool | None = None                  # runs DSP without a host PC (was "host_independent")

    # --- channels / sync ---
    rx_channels: int | None = None
    tx_channels: int | None = None
    channels_note: str | None = None             # free text when counts miss nuance ("2 for B210")
    duplex: Duplex | None = None                  # MIMO/SISO lives in the channel counts, not here
    gps: bool | None = None                       # onboard GPSDO / GPS discipline
    clock_stability_ppm: str | None = None        # e.g. "±2.5 ppm"

    # --- packaging / connectivity / commercial ---
    interface: str | None = None                  # "USB 3.0", "PCIe", "Ethernet"...
    form_factor: str | None = None                # "M.2", "Mini PCIe", "USB stick", "Raspberry Pi HAT"...
    availability: str | None = None               # "in stock", "pre-order", "coming soon", "discontinued"
    open_source_level: str | None = None          # "full", "schematic & firmware", "no"
    price_usd_min: float | None = None
    price_usd_max: float | None = None
    price_raw: str | None = None                  # original string, e.g. "$686 - $1,119"

    # --- links ---
    purchase_url: str | None = None
    datasheet_url: str | None = None
    image_url: str | None = None

    # --- source-specific leftovers ---
    extra: dict[str, Any] = field(default_factory=dict)
