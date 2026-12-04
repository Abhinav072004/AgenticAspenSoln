"""Extraction templates: which parameters to pull from a paper, and the canonical unit for each.

`kind` drives unit normalization (see units.py). `hints` are retrieval keywords used to pick the
excerpts that most likely contain the parameter.
"""

from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Field:
    key: str
    label: str
    kind: str  # text | temperature | pressure | percent | ratio | mass_yield | volume_yield | energy_per_volume | mass_concentration | molar_energy | inverse_time | time
    hints: str = ""
    description: str = ""


@dataclass(frozen=True)
class Template:
    id: str
    name: str
    description: str
    fields: tuple[Field, ...] = field(default_factory=tuple)

    def public(self) -> dict:
        from .units import CANONICAL

        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "fields": [{**asdict(f), "unit": CANONICAL.get(f.kind, "")} for f in self.fields],
        }


GASIFICATION = Template(
    id="gasification",
    name="Biomass / coal gasification",
    description="Operating conditions, syngas composition, yields, tar and efficiencies.",
    fields=(
        Field("feedstock", "Feedstock", "text", "feedstock biomass coal sawdust wood straw husk proximate ultimate analysis", "Material gasified (with particle size if stated)"),
        Field("reactor", "Reactor / gasifier", "text", "reactor gasifier fluidized bed fixed downdraft updraft entrained bubbling circulating", "Gasifier type and scale"),
        Field("agent", "Gasifying agent", "text", "gasifying agent steam air oxygen co2 medium", "Air, steam, O2, CO2 or mixtures"),
        Field("catalyst", "Catalyst / bed material", "text", "catalyst bed material olivine dolomite nickel calcined", "Catalyst or bed material"),
        Field("temperature", "Temperature", "temperature", "temperature °C K gasification temperature bed temperature", "Gasification temperature(s) studied"),
        Field("pressure", "Pressure", "pressure", "pressure bar MPa atmospheric", "Operating pressure"),
        Field("equivalence_ratio", "Equivalence ratio (ER)", "ratio", "equivalence ratio ER air ratio", "ER, dimensionless"),
        Field("steam_to_biomass", "Steam-to-biomass ratio (S/B)", "ratio", "steam-to-biomass S/B steam to biomass ratio steam/fuel", "S/B on a mass basis unless stated"),
        Field("h2", "H₂ in syngas", "percent", "H2 hydrogen concentration vol% syngas composition", "H₂ concentration in product gas"),
        Field("co", "CO in syngas", "percent", "CO carbon monoxide vol% composition", "CO concentration"),
        Field("co2", "CO₂ in syngas", "percent", "CO2 carbon dioxide vol% composition", "CO₂ concentration"),
        Field("ch4", "CH₄ in syngas", "percent", "CH4 methane vol% composition", "CH₄ concentration"),
        Field("h2_co_ratio", "H₂/CO ratio", "ratio", "H2/CO ratio", "Molar H₂/CO"),
        Field("h2_yield", "H₂ yield", "mass_yield", "hydrogen yield H2 yield g/kg mol/kg", "H₂ produced per mass of feed"),
        Field("gas_yield", "Gas yield", "volume_yield", "gas yield Nm3/kg syngas yield dry gas yield", "Product gas volume per mass of feed"),
        Field("lhv", "Syngas LHV", "energy_per_volume", "lower heating value LHV MJ/Nm3 heating value", "Lower heating value of the product gas"),
        Field("tar", "Tar content", "mass_concentration", "tar content g/Nm3 tar yield", "Tar in product gas"),
        Field("carbon_conversion", "Carbon conversion", "percent", "carbon conversion efficiency CCE", "Carbon conversion efficiency"),
        Field("cold_gas_efficiency", "Cold gas efficiency", "percent", "cold gas efficiency CGE", "Cold gas efficiency"),
    ),
)

CATALYSIS = Template(
    id="catalysis",
    name="Catalysis & reaction kinetics",
    description="Catalyst, conditions, conversion/selectivity/yield and kinetic parameters.",
    fields=(
        Field("reaction", "Reaction", "text", "reaction reforming hydrogenation oxidation synthesis", "Reaction studied"),
        Field("catalyst", "Catalyst", "text", "catalyst support loading wt% Ni Pt zeolite", "Catalyst and support"),
        Field("reactor", "Reactor", "text", "reactor fixed-bed batch CSTR plug flow", "Reactor type"),
        Field("temperature", "Temperature", "temperature", "temperature °C K reaction temperature", "Reaction temperature(s)"),
        Field("pressure", "Pressure", "pressure", "pressure bar MPa", "Operating pressure"),
        Field("space_velocity", "Space velocity (GHSV/WHSV)", "inverse_time", "GHSV WHSV space velocity h-1", "Space velocity"),
        Field("conversion", "Conversion", "percent", "conversion %", "Conversion of the key reactant"),
        Field("selectivity", "Selectivity", "percent", "selectivity %", "Selectivity to the main product"),
        Field("yield", "Yield", "percent", "yield %", "Product yield"),
        Field("activation_energy", "Activation energy", "molar_energy", "activation energy Ea kJ/mol Arrhenius", "Apparent activation energy"),
        Field("stability", "Stability / time on stream", "text", "stability deactivation time on stream TOS hours", "Stability observations"),
    ),
)

TEMPLATES: dict[str, Template] = {t.id: t for t in (GASIFICATION, CATALYSIS)}
