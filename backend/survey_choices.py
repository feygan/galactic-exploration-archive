"""Presentation and scientific emphasis for planetary survey reports."""


THEMES = {
    "balanced-survey": ("Balanced planetary survey", ""),
    "biosphere-and-habitats": ("Biosphere and habitats", "Compare the documented conditions for possible habitats and preserve the scope of the original biosphere assessment."),
    "atmosphere-and-climate": ("Atmosphere and climate", "Relate measured gases, pressure and temperature where available, and identify which observations could resolve uncertainties in climate."),
    "terrain-and-geology": ("Terrain and geology", "Focus on the geology survey, terrain and the limits of known surface conditions. For a gaseous body, discuss where direct terrain observations are inapplicable."),
    "orbits-and-illumination": ("Orbits and illumination", "Lead with the recorded host, orbit and illumination. Discuss temporal variability as an inference or an observation to plan."),
    "expedition-and-landing": ("Expedition and landing", "Lead with reconnaissance, measurement and operational questions. Make surface access or landing recommendations conditional on the existence and character of a surface."),
    "settlement-feasibility": ("Settlement feasibility", "Identify environmental constraints on habitation using the available readings. Treat habitability, transport and supply implications as planning questions, with existing colonies reported only from the record."),
    "resource-prospecting": ("Resource prospecting", "Give priority to confirmed mineral accessibility and survey coverage. Identify unresolved prospecting questions without extrapolating reserves or extraction yields."),
    "archaeology-and-xenotechnology": ("Archaeology and xenotechnology", "Discuss the documentation and investigation of known ruins and constructs. If none are visible in the survey, describe the limitations of coverage and avoid implying a site exists."),
    "comparative-planetology": ("Comparative planetology", "Focus on repeatable measurements and useful comparisons over time. Where there is no earlier survey, identify measurements to repeat on a later visit."),
}

STYLES = {
    "directorate-standard": ("Directorate standard", ""),
    "scientific-journal": ("Scientific journal", "Write for researchers in a formal, neutral voice. Present the observations, their significance, and the bounds of the analysis."),
    "expedition-field-notes": ("Expedition field notes", "Use short, observation-led passages that could guide an expedition. Describe a planned observation as a plan and keep past actions limited to the record."),
    "command-briefing": ("Command briefing", "Open each section with its operational significance. Keep implications brief and state what should be checked before decisions are made."),
    "reference-atlas": ("Reference atlas", "Write self-contained passages that can be read independently. Name the body, stellar context and comparable measurements whenever they clarify the entry."),
    "archival-folio": ("Archival folio", "Use a measured historical register. Emphasise the date, source of measurements, and continuity with earlier written records."),
    "technical-bulletin": ("Technical bulletin", "Use concise, explicit engineering and scientific language. Prioritise units, observed limitations, and checks another crew can repeat."),
    "public-exhibit": ("Public exhibit", "Write for readers without specialist training. Explain the most significant observation in accessible language and distinguish interpretation from records."),
    "frontier-field-circular": ("Frontier field circular", "Use direct language appropriate to a practical circular for remote crews. State which conditions matter to the assignment and which remain uncertain."),
    "minimal-print": ("Minimal print", "Use plain concise prose and keep the focus on the readings, the comparison where available, and the next observation."),
}


FOCUS = {
    "biosphere-and-habitats": "The survey looks for environments where local observations could distinguish a biological process from ordinary chemistry. The biosphere assessment establishes the scope of the evidence for that investigation.",
    "atmosphere-and-climate": "The survey examines how atmospheric composition and stellar illumination relate to the observed temperature. Repeat measurements across contrasting conditions would help establish how representative the recorded values are.",
    "terrain-and-geology": "This report prioritises the extent and limits of geological coverage. Its findings help determine which environments are suitable for a closer survey and where further observations are necessary.",
    "orbits-and-illumination": "The survey relates the world to its recorded host and orbital setting. Observations at more than one point in the orbit would help distinguish persistent conditions from changes linked to illumination.",
    "expedition-and-landing": "This survey prioritises the information a returning expedition needs before choosing observation platforms and approach geometry. A landing assessment depends on verified local conditions and an accessible surface.",
    "settlement-feasibility": "This survey examines the environment as a planning baseline for long-term habitation. The feasibility of any proposed settlement depends on local exposure, reliable access, and a separate assessment of usable resources.",
    "resource-prospecting": "This survey reviews which resources and access conditions the available exploration record establishes. Further prospecting would need local measurements to estimate the distribution and practical availability of any deposits.",
    "archaeology-and-xenotechnology": "This survey considers what the body record can establish about past activity. Any candidates for further investigation need a recorded location, context and comparable background observations before interpretation.",
    "comparative-planetology": "The survey emphasises observations that can be repeated on later visits or compared with other worlds. Its measurement record preserves the definitions and conditions needed to judge whether an apparent difference is meaningful.",
}

FOCUSED_SECTIONS = {
    "archaeology-and-xenotechnology": ("Archaeological Report", "Xenotechnology Dossier"),
    "biosphere-and-habitats": ("Biosphere assessment",),
    "atmosphere-and-climate": ("environment",),
    "terrain-and-geology": ("investigation",),
    "orbits-and-illumination": ("environment",),
    "expedition-and-landing": ("operations",),
    "settlement-feasibility": ("operations", "environment"),
    "resource-prospecting": ("Survey Record",),
    "comparative-planetology": ("resurvey", "investigation"),
}


def focus_section(choices, observations):
    theme = choices["reportTheme"]
    overview = FOCUS.get(theme)
    if not overview:
        return None
    if observations["gaseousBody"] and theme == "terrain-and-geology":
        overview = "The body is recorded as gaseous. Atmospheric structures are the practical target for this investigation because surface geology cannot be surveyed here."
    return {"kind": "scope", "title": choices["reportThemeLabel"], "paragraphs": [overview]}
