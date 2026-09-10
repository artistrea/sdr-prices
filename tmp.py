from pathlib import Path
import json
import glob


if __name__ == "__main__":
    p = Path("./vendors/")
    arr = []
    for vendor_p in p.iterdir():
        json_fps = glob.glob(str(vendor_p / "*.json"))
        if len(json_fps) == 0:
            print(f"Skipping '{vendor_p}' since there's no json")
            continue

        for json_fp in json_fps:
            d = json.loads(Path(json_fp).read_text())
            arr.append(list(d[0].keys()))

    print(json.dumps(arr, indent=2))
