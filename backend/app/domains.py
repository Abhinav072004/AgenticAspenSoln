"""Engineering knowledge taxonomy. Add domains/topics here; keys are stable identifiers
stored in user profiles and projects, so never rename an existing key."""

TAXONOMY: list[dict] = [
    {
        "key": "core_cheme", "name": "Core Chemical Engineering", "icon": "flask-conical",
        "topics": ["Material & energy balances", "Chemical thermodynamics", "Fluid mechanics", "Heat transfer",
                   "Mass transfer", "Mechanical operations", "Reaction engineering", "Separation processes",
                   "Process equipment design", "Process dynamics & control", "Process economics"],
    },
    {
        "key": "petroleum", "name": "Petroleum & Hydrocarbon Engineering", "icon": "fuel",
        "topics": ["Petroleum refining", "Crude characterization", "Crude & vacuum distillation", "Fluid catalytic cracking",
                   "Hydrocracking", "Hydrotreating", "Catalytic reforming", "Alkylation", "Natural gas processing",
                   "Gas sweetening", "LNG", "Petrochemicals", "Reservoir & production engineering", "Drilling & wells",
                   "Pipeline engineering", "Multiphase flow", "Product quality"],
    },
    {
        "key": "process_industrial", "name": "Process & Industrial Engineering", "icon": "factory",
        "topics": ["Process design", "PFDs", "P&IDs", "Process simulation", "Equipment sizing", "Heat exchanger networks",
                   "Pumps & compressors", "Distillation columns", "Reactors", "Utilities", "Process optimization",
                   "Predictive maintenance", "Troubleshooting", "Digital twins"],
    },
    {
        "key": "energy_sustainability", "name": "Energy & Sustainability", "icon": "leaf",
        "topics": ["Biomass conversion", "Gasification", "Pyrolysis", "Combustion", "Biofuels", "Hydrogen production",
                   "Carbon capture & utilization", "Renewable energy", "Waste-to-energy", "Energy integration",
                   "Life-cycle assessment", "Carbon accounting", "Circular economy"],
    },
    {
        "key": "environmental", "name": "Environmental Engineering", "icon": "droplets",
        "topics": ["Wastewater treatment", "Industrial effluents", "Solid waste management", "Air pollution control",
                   "Sewage sludge treatment", "Industrial emissions", "Environmental compliance", "Waste valorization"],
    },
    {
        "key": "materials", "name": "Materials & Related Industries", "icon": "layers",
        "topics": ["Polymer engineering", "Plastics processing", "Corrosion", "Materials selection", "Surface engineering",
                   "Nanomaterials", "Pharmaceutical processes", "Biochemical engineering", "Food process engineering",
                   "Specialty chemicals"],
    },
    {
        "key": "safety", "name": "Industrial Safety", "icon": "shield-alert",
        "topics": ["HAZOP", "HAZID", "Risk assessment", "Process safety management", "Chemical hazards",
                   "Relief systems", "Accident prevention", "Safety data sheets"],
    },
]

DOMAIN_KEYS = {d["key"] for d in TAXONOMY}

USER_TYPES = [
    ("student_cheme", "Chemical engineering student"),
    ("student_petroleum", "Petroleum engineering student"),
    ("researcher", "Research scholar / PhD"),
    ("faculty", "Professor / faculty"),
    ("process_engineer", "Process / design engineer"),
    ("simulation_engineer", "Process simulation engineer"),
    ("refinery_engineer", "Refinery / petroleum engineer"),
    ("energy_env_engineer", "Energy / environmental engineer"),
    ("safety_engineer", "Process safety engineer"),
    ("rd_professional", "Industrial R&D professional"),
    ("consultant", "Engineering consultant"),
    ("other", "Other"),
]
