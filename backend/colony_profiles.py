"""Summarise own-colony roles from verified installation functions."""

from math import isfinite


CAPABILITIES = {
    "extraction": ("MiningProductionValue",),
    "terraforming": ("TerraformValue",),
    "research": ("ResearchValue", "GeneticModificationValue"),
    "manufacturing": ("ConstructionValue", "OrdnanceProductionValue", "FighterProductionValue"),
    "fuel": ("RefineryProductionValue",),
    "logistics": ("MassDriverValue", "CargoShuttleValue", "MassRefuelling", "MassOrdnanceTransfer"),
    "surveillance": ("SensorValue", "AetherGateMonitoringValue"),
    "defence": ("GroundTrainingValue", "AcademyValue", "NavalHeadquartersValue", "MaintenanceValue"),
    "administration": ("SectorCommandValue", "FinancialProductionValue"),
    "residential-support": ("InfrastructureValue", "LGInfrastructureValue"),
}
NAME_ROLES = {
    "fuel refinery": "fuel",
    "naval shipyard complex": "shipbuilding",
    "commercial shipyard complex": "shipbuilding",
    "light naval shipyard": "shipbuilding",
    "repair yard": "defence",
    "construction factory": "manufacturing",
    "conventional industry": "manufacturing",
    "ordnance factory": "manufacturing",
    "light naval factory": "manufacturing",
    "terraforming installation": "terraforming",
    "mine": "extraction",
    "automated mine": "extraction",
    "civilian mining complex": "extraction",
    "ex-civilian mining complex": "extraction",
    "research facility": "research",
    "genetic modification centre": "research",
    "deep space tracking station": "surveillance",
    "aether gate monitoring station": "surveillance",
    "ground force construction complex": "defence",
    "maintenance facility": "defence",
    "military academy": "defence",
    "naval headquarters": "defence",
    "sector command": "administration",
    "financial centre": "administration",
    "mass driver": "logistics",
    "spaceport": "logistics",
    "refuelling station": "logistics",
    "ordnance transfer station": "logistics",
    "cargo shuttle station": "logistics",
    "infrastructure": "residential-support",
}
ROLE_LABELS = {
    "extraction": "mineral extraction",
    "terraforming": "terraforming",
    "research": "research",
    "manufacturing": "industrial production",
    "fuel": "fuel processing",
    "shipbuilding": "shipbuilding",
    "logistics": "transport and servicing",
    "surveillance": "sensor coverage",
    "defence": "service and defence support",
    "administration": "administration",
    "residential-support": "habitation support",
}
PRIMARY_ROLES = ("extraction", "terraforming", "research", "manufacturing", "fuel", "shipbuilding")


def capabilities_for(name, definition):
    roles = [
        role for role, columns in CAPABILITIES.items()
        if any(available(definition.get(column)) for column in columns)
    ]
    match = NAME_ROLES.get(name.casefold())
    if match and match not in roles:
        roles.append(match)
    return roles


def available(value):
    return isinstance(value, (int, float)) and isfinite(value) and value > 0


def readable_list(values):
    if len(values) <= 1:
        return "".join(values)
    return ", ".join(values[:-1]) + " and " + values[-1]


def profile_for(colony, facilities):
    """Describe capability recorded by the installations, without asserting activity."""
    population = colony["population"]
    inhabited = available(population)
    roles = sorted({role for facility in facilities or [] for role in facility["roles"]})
    extraction = [facility["name"].casefold() for facility in facilities or [] if "extraction" in facility["roles"]]
    civilian_mines = bool(extraction) and all(name == "civilian mining complex" for name in extraction)
    primary = [role for role in PRIMARY_ROLES if role in roles]
    label = role_label(colony["capital"], inhabited, roles, primary, civilian_mines)
    if roles:
        focus = primary or [role for role in ("logistics", "surveillance", "defence", "administration", "residential-support") if role in roles]
        profile = "The recorded facilities support " + readable_list([ROLE_LABELS[role] for role in focus]) + "."
    elif facilities is None:
        profile = "Facility details are unavailable in this save."
    elif facilities:
        profile = "The save lists facilities whose operational role is unclassified."
    else:
        profile = "The save lists no facilities at this site."
    if "logistics" in roles and primary:
        profile += " Transport or service installations support the site's primary functions."
    if population == 0:
        profile += " The save records zero residents."
    return {
        "label": label, "description": profile, "roles": roles,
        "facilities": facilities, "populationMillions": population,
    }


def role_label(capital, inhabited, roles, primary, civilian_mines):
    if capital:
        return "Civilisation capital"
    if len(primary) > 1:
        return "Multi-role colony" if inhabited else "Multi-role facility site"
    if primary == ["extraction"]:
        if civilian_mines and not inhabited:
            return "Civilian mining outpost"
        return "Mining colony" if inhabited else "Resource extraction outpost"
    if primary == ["terraforming"]:
        return "Terraforming colony" if inhabited else "Terraforming operations site"
    if primary == ["research"]:
        return "Research colony" if inhabited else "Scientific outpost"
    if primary == ["manufacturing"]:
        return "Industrial colony" if inhabited else "Production outpost"
    if primary == ["fuel"]:
        return "Refinery colony" if inhabited else "Fuel processing outpost"
    if primary == ["shipbuilding"]:
        return "Shipbuilding colony" if inhabited else "Shipyard site"
    if "logistics" in roles:
        return "Transport and services colony" if inhabited else "Logistics waystation"
    if "surveillance" in roles:
        return "Surveillance colony" if inhabited else "Tracking outpost"
    if "defence" in roles:
        return "Service colony" if inhabited else "Service and defence outpost"
    if "administration" in roles:
        return "Administrative colony" if inhabited else "Administrative site"
    return "Settled colony" if inhabited else "Recorded colony site"
