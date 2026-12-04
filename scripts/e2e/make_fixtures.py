import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pymupdf

out = Path(sys.argv[1])
pages = [
    ("Steam Gasification of Pine Sawdust for Hydrogen-Rich Syngas",
     "Abstract\nSteam gasification of pine sawdust was studied in a bench-scale fluidized bed.\n"
     "Hydrogen concentration increased from 38 vol% at 700 C to 54 vol% at 900 C.\n"
     "Keywords: gasification; hydrogen; biomass; steam\n\n1. Introduction\nBiomass gasification produces syngas for hydrogen and fuels."),
    (None, "2. Experimental\nThe steam-to-biomass (S/B) ratio was varied from 0.5 to 2.0 at 850 C.\n"
           "Biomass feed rate was 0.5 kg/h and the bed material was olivine.\nGas composition was measured by micro-GC."),
    (None, "3. Results and discussion\nIncreasing S/B from 0.5 to 1.5 raised H2 yield from 42 to 61 g/kg biomass.\n"
           "Above S/B = 1.5 the H2 yield plateaued because the bed temperature dropped.\n"
           "Tar content decreased from 8.1 to 2.3 g/Nm3 as temperature increased.\n\n4. Conclusions\nOptimal conditions were 850-900 C and S/B = 1.5."),
]
doc = pymupdf.open()
for title, body in pages:
    p = doc.new_page()
    y = 72
    if title:
        p.insert_text((72, y), title, fontsize=16)
        y += 40
    for line in body.split("\n"):
        p.insert_text((72, y), line, fontsize=10)
        y += 15
doc.set_metadata({"title": pages[0][0], "author": "J. Doe; R. Roe"})
doc.save(out / "paper.pdf")

n = 600
r = np.random.default_rng(1)
df = pd.DataFrame({
    "timestamp": pd.date_range("2026-11-01", periods=n, freq="10min").astype(str),
    "E101_U_W_m2K": np.linspace(520, 430, n) + r.normal(0, 4, n),
    "P101_power_kW": 55 + r.normal(0, 0.6, n),
    "T_outlet_C": 180 + r.normal(0, 0.8, n),
})
df.loc[[200, 410], "P101_power_kW"] = [63, 64.5]
df.to_csv(out / "plant.csv", index=False)
print("fixtures ok")
