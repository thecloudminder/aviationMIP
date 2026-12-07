"""Make a netCDF version of the AviationMIP submission template.

Converts the 'data' tab of the Excel submission template into netCDF in scmdata's layout,
so groups who prefer netCDF can start from a file that already has the right structure.
Run from the top folder of the AviationMIP repository:

    python src/make_netcdf_template.py

By default this reads the latest data/outputs/AviationMIP_submission_template_v*.xlsx
and writes the netCDF template next to it as YourModel_v1.0.0.nc, the name a group's
first netCDF submission would have once 'YourModel' is replaced by their model name.
Re-run it whenever the Excel template changes. Use --template and --output to change
either file.

The netCDF file has dimensions scenario, quantile and time (1 January of each year), one
data variable per requested variable (with '|' replaced by '__' and spaces by '_'; the
full name is in its long_name attribute and the unit in its units attribute), and the
model and region as the global attributes scmdata_metadata_model and
scmdata_metadata_region. All values are missing (NaN), ready to be filled in.

Requires: pandas, openpyxl, scmdata (tested with 0.19.0) and netCDF4, all listed in the
repository's requirements.txt (pip install -r requirements.txt)
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import netCDF4
import numpy as np
import pandas as pd
from scmdata import ScmRun
from scmdata.netcdf import nc_to_run, run_to_nc

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_PATTERN = "data/outputs/AviationMIP_submission_template_v*.xlsx"
LABEL_COLUMNS = ["model", "scenario", "region", "variable", "unit", "quantile"]
# scmdata's netCDF layout used for AviationMIP submissions
NETCDF_DIMENSIONS = ("scenario", "quantile")
# Name of the netCDF template, written next to the Excel template. It follows the
# submission naming convention (<model>_v<x.y.z>.nc) with a placeholder model name
NETCDF_TEMPLATE_NAME = "YourModel_v1.0.0.nc"


def latest_template() -> Path:
    """The latest Excel submission template in data/outputs."""
    candidates = sorted(REPOSITORY_ROOT.glob(TEMPLATE_PATTERN))
    if not candidates:
        sys.exit(f"No template matching {TEMPLATE_PATTERN} found.")
    return candidates[-1]


def read_data_tab(template_path: Path) -> pd.DataFrame:
    """The template's data tab, with year headers as whole numbers."""
    data_tab = pd.read_excel(template_path, sheet_name="data")
    data_tab.columns = [int(c) if str(c).replace(".0", "").isdigit() else c
                        for c in data_tab.columns]
    label_headers = [c for c in data_tab.columns if not isinstance(c, int)]
    if label_headers != LABEL_COLUMNS:
        sys.exit(f"Unexpected data tab headers {label_headers}; expected {LABEL_COLUMNS}.")
    # The model column is blank in the template (groups fill it in), so pandas reads it as
    # numbers. Keep it blank in the netCDF file as empty text rather than a missing number
    data_tab["model"] = data_tab["model"].astype(object).fillna("")
    return data_tab


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n\n")[0])
    parser.add_argument("--template", help="Excel template to convert "
                                           "(default: the latest one in data/outputs)")
    parser.add_argument("--output", help=f"netCDF file to write (default: "
                                         f"{NETCDF_TEMPLATE_NAME} next to the template)")
    arguments = parser.parse_args()

    template_path = Path(arguments.template) if arguments.template else latest_template()
    output_path = (Path(arguments.output) if arguments.output
                   else template_path.parent / NETCDF_TEMPLATE_NAME)

    data_tab = read_data_tab(template_path)
    run = ScmRun(data_tab)
    run_to_nc(run, output_path, dimensions=NETCDF_DIMENSIONS)

    # Short instructions inside the file, for anyone who opens it without the read_me
    with netCDF4.Dataset(output_path, "a") as netcdf_file:
        netcdf_file.title = f"AviationMIP submission template ({template_path.stem}), netCDF"
        netcdf_file.comment = (
            f"Blank AviationMIP submission template in scmdata's netCDF layout, converted "
            f"from the data tab of {template_path.name}. Rename the file to your model name "
            f"and submission version (e.g. FaIR_v1.0.0.nc), fill in the values, set the "
            f"global attribute scmdata_metadata_model to your model name and version, and leave "
            f"anything your model does not calculate as missing (NaN), never 0. Add further "
            f"experiments along the scenario dimension. See the read_me tab of "
            f"{template_path.name} for the reporting conventions."
        )

    # Check the file reads back with scmdata with the same rows as the template
    # scmdata annotates nc_to_run's first argument as an instance, but it takes the class
    read_back = nc_to_run(ScmRun, output_path)  # pyright: ignore[reportArgumentType]
    same_rows = (sorted(map(tuple, read_back.meta[["scenario", "variable", "quantile"]].values))
                 == sorted(map(tuple, data_tab[["scenario", "variable", "quantile"]].values)))
    all_blank = bool(np.isnan(read_back.values).all())
    print(f"Wrote {output_path}: {len(read_back)} timeseries "
          f"({data_tab['variable'].nunique()} variables x {data_tab['quantile'].nunique()} "
          f"quantiles, scenario {', '.join(data_tab['scenario'].unique())}, "
          f"{data_tab.columns[6]}-{data_tab.columns[-1]}). "
          f"Reads back with scmdata: {'yes' if same_rows else 'NO'}; "
          f"all values blank: {'yes' if all_blank else 'no'}.")
    return 0 if same_rows else 1


if __name__ == "__main__":
    sys.exit(main())
