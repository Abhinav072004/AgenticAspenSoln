"""Simulation-results analysis: stream tables, Aspen Plus .rep parsing, balances and checks."""

import io

import pandas as pd
import pytest

from app.services.simulation_report import ReportError, analyze_report

# Mixer M1 (FEED1 + FEED2 -> S3), flash F1 (S3 -> VAP + LIQ). Units column, From/To rows, component mass flows.
TABLE = """Stream,Units,FEED1,FEED2,S3,VAP,LIQ
From,,,,M1,F1,F1
To,,M1,M1,F1,,
Temperature,C,25,80,50.5,60,60
Pressure,bar,1.5,1.5,1.4,1.2,1.2
Vapor Fraction,,0,0,0.2,1,0
Mass Flow,kg/hr,1000,500,1500,300,1200
Mass Flows,kg/hr,,,,,
WATER,kg/hr,900,500,1400,250,1150
ETHANOL,kg/hr,100,0,100,50,50
"""


def test_stream_table_balances_and_units():
    r = analyze_report(TABLE.encode(), "streams.csv")
    assert r["source"] == "stream_table" and len(r["streams"]) == 5
    s3 = next(s for s in r["streams"] if s["name"] == "S3")
    assert s3["source"] == "M1" and s3["dest"] == "F1" and s3["temperature_c"] == pytest.approx(50.5)
    assert s3["mass_flow_kgh"] == 1500 and s3["components"] == {"WATER": 1400, "ETHANOL": 100} and s3["component_basis"] == "mass_flow"
    ov = r["balance"]["overall"]
    assert ov["in"] == 1500 and ov["out"] == 1500 and ov["relative"] == 0
    assert sorted(ov["feeds"]) == ["FEED1", "FEED2"] and sorted(ov["products"]) == ["LIQ", "VAP"]
    blocks = {b["block"]: b for b in r["balance"]["blocks"]}
    assert blocks["M1"]["relative"] == 0 and blocks["F1"]["relative"] == 0
    assert not [c for c in r["checks"] if c["level"] in ("error", "warning")]
    assert "Overall mass balance" in r["summary"]


def test_stream_table_flags_inconsistencies_and_converts_units():
    bad = (
        TABLE.replace("Vapor Fraction,,0,0,0.2,1,0", "Vapor Fraction,,0,0,1.2,1,0")
        .replace("Mass Flow,kg/hr,1000,500,1500,300,1200", "Mass Flow,kg/hr,1000,500,1500,300,1100")
        .replace("Temperature,C,", "Temperature,K,")
    )
    r = analyze_report(bad.encode(), "streams.csv")
    msgs = " | ".join(f"{c['where']}: {c['message']}" for c in r["checks"])
    assert "S3: Vapor fraction 1.2 is outside 0–1" in msgs
    assert "F1: Mass balance around the block closes to" in msgs
    assert "flowsheet: Overall mass balance closes to" in msgs
    assert "LIQ: Component mass flows sum to 1200" in msgs
    feed1 = next(s for s in r["streams"] if s["name"] == "FEED1")
    assert feed1["temperature_c"] == pytest.approx(25 - 273.15)
    cold = analyze_report(TABLE.replace("Temperature,C,25,", "Temperature,C,-300,").encode(), "streams.csv")
    assert any(c["where"] == "FEED1" and "below absolute zero" in c["message"] for c in cold["checks"])


def test_stream_table_xlsx_with_units_in_labels_and_fractions():
    df = pd.DataFrame(
        [
            ["Name", "A", "B"],
            ["Temperature (F)", 212, 32],
            ["Pressure [psia]", 14.6959, 29.3918],
            ["Molar Flow (lbmol/hr)", 1, 2],
            ["Mole Fractions", "", ""],
            ["Methane", 0.5, 0.9],
            ["Ethane", 0.4, 0.1],
        ]
    )
    buf = io.BytesIO()
    df.to_excel(buf, header=False, index=False)
    r = analyze_report(buf.getvalue(), "streams.xlsx")
    a = next(s for s in r["streams"] if s["name"] == "A")
    assert a["temperature_c"] == pytest.approx(100) and a["pressure_bar"] == pytest.approx(1.01325, rel=1e-5)
    assert a["mole_flow_kmolh"] == pytest.approx(0.45359237)
    assert a["component_basis"] == "mole_frac"
    assert any(c["where"] == "A" and "sum to 0.9000" in c["message"] for c in r["checks"])
    assert "No total mass flows" in r["balance"]["note"]


REP = """
 BLOCK:  B1       MODEL: MIXER
 ------------------------------
   INLET STREAMS:  1        2
   OUTLET STREAM:  3

 BLOCK:  B2       MODEL: FLASH2
 ------------------------------
  ** WARNING
     FLASH CALCULATIONS ARE NEAR THE CRITICAL POINT
     RESULTS MAY BE INACCURATE

 *** SEVERE ERROR
     BLOCK B2 IS NOT IN MASS BALANCE: MASS INLET FLOW = 0.4167 KG/SEC
     MASS OUTLET FLOW = 0.4100 KG/SEC

 CONVERGENCE BLOCK $OLVER01 NOT CONVERGED

 STREAM SECTION

 STREAM ID                  1          2          3          4          5
 FROM :                     ----       ----       B1         B2         B2
 TO   :                     B1         B1         B2         ----       ----

 SUBSTREAM: MIXED
 PHASE:                     LIQUID     LIQUID     LIQUID     VAPOR      LIQUID
 COMPONENTS: KMOL/HR
   WATER                    50.0000    30.0000    80.0000    10.0000    70.0000
   METHANOL                 10.0000     0.0        10.0000     6.0000     4.0000
 TOTAL FLOW:
   KMOL/HR                  60.0000    30.0000    90.0000    16.0000    74.0000
   KG/HR                    1221.2     540.46     1761.6     372.39     1389.2
   L/MIN                    20.5000    9.10000    30.0000    5000.00    23.0000
 STATE VARIABLES:
   TEMP   C                 25.0000    60.0000    35.0000    80.0000    80.0000
   PRES   BAR               1.01325    1.01325    1.01325    1.00000    1.00000
   VFRAC                    0.0        0.0        0.0        1.00000    0.0
"""


def test_aspen_plus_rep_parsing():
    r = analyze_report(REP.encode(), "case.rep")
    assert r["source"] == "aspen_plus_rep"
    assert {b["name"]: b["model"] for b in r["blocks"]} == {"B1": "MIXER", "B2": "FLASH2"}
    sev = next(m for m in r["messages"] if m["severity"] == "SEVERE ERROR")
    assert sev["block"] == "B2" and "NOT IN MASS BALANCE" in sev["text"]
    assert any(m["severity"] == "WARNING" and "CRITICAL POINT" in m["text"] for m in r["messages"])
    assert r["convergence"] and "NOT CONVERGED" in r["convergence"][0]
    s = {x["name"]: x for x in r["streams"]}
    assert s["3"]["source"] == "B1" and s["3"]["dest"] == "B2" and s["1"]["source"] is None
    assert s["4"]["temperature_c"] == 80 and s["4"]["pressure_bar"] == 1.0 and s["4"]["vapor_fraction"] == 1.0
    assert s["3"]["mole_flow_kmolh"] == 90 and s["3"]["mass_flow_kgh"] == pytest.approx(1761.6)
    assert s["2"]["components"] == {"WATER": 30.0, "METHANOL": 0.0}
    blocks = {b["block"]: b for b in r["balance"]["blocks"]}
    assert abs(blocks["B1"]["relative"]) < 1e-3  # 1221.2 + 540.46 ≈ 1761.7
    assert abs(blocks["B2"]["relative"]) < 1e-3  # 372.39 + 1389.2 ≈ 1761.6
    assert "SEVERE ERROR in B2" in r["summary"]


def test_invalid_inputs():
    with pytest.raises(ReportError):
        analyze_report(b"hello", "data.pdf")
    with pytest.raises(ReportError):
        analyze_report(b"\n\n", "empty.rep")
    with pytest.raises(ReportError):
        analyze_report(b"just one line\n", "one.csv")


def test_analyze_endpoint(user_client):
    r = user_client.post("/api/simulation/analyze", files={"file": ("case.rep", REP.encode(), "text/plain")})
    assert r.status_code == 200, r.text
    assert r.json()["blocks"]
    assert user_client.post("/api/simulation/analyze", files={"file": ("x.pdf", b"%PDF", "application/pdf")}).status_code == 422


def test_analyze_requires_login(client):
    assert client.post("/api/simulation/analyze", files={"file": ("case.rep", REP.encode(), "text/plain")}).status_code == 401
