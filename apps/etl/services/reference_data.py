"""Small, versioned local references; no postal or municipal existence lookup.

The UF list is the fixed set of 27 Brazilian federative units. City spellings
only canonicalize known capital names; they do not assert municipality/UF
compatibility. DF neighborhood aliases are limited to ADR-010 examples.
"""

import unicodedata

REFERENCE_VERSION = "2.0.1"


def comparison_key(value):
    value = unicodedata.normalize("NFKD", value)
    return " ".join(
        "".join(char for char in value if not unicodedata.combining(char)).casefold().split()
    )


UF_NAMES = {
    "AC": "Acre",
    "AL": "Alagoas",
    "AP": "Amapá",
    "AM": "Amazonas",
    "BA": "Bahia",
    "CE": "Ceará",
    "DF": "Distrito Federal",
    "ES": "Espírito Santo",
    "GO": "Goiás",
    "MA": "Maranhão",
    "MT": "Mato Grosso",
    "MS": "Mato Grosso do Sul",
    "MG": "Minas Gerais",
    "PA": "Pará",
    "PB": "Paraíba",
    "PR": "Paraná",
    "PE": "Pernambuco",
    "PI": "Piauí",
    "RJ": "Rio de Janeiro",
    "RN": "Rio Grande do Norte",
    "RS": "Rio Grande do Sul",
    "RO": "Rondônia",
    "RR": "Roraima",
    "SC": "Santa Catarina",
    "SP": "São Paulo",
    "SE": "Sergipe",
    "TO": "Tocantins",
}
UF_BY_NAME = {comparison_key(name): acronym for acronym, name in UF_NAMES.items()}

CITY_SPELLINGS = {
    comparison_key(name): name
    for name in (
        "Aracaju",
        "Belém",
        "Belo Horizonte",
        "Boa Vista",
        "Brasília",
        "Campo Grande",
        "Cuiabá",
        "Curitiba",
        "Florianópolis",
        "Fortaleza",
        "Goiânia",
        "João Pessoa",
        "Macapá",
        "Maceió",
        "Manaus",
        "Natal",
        "Palmas",
        "Porto Alegre",
        "Porto Velho",
        "Recife",
        "Rio Branco",
        "Rio de Janeiro",
        "Salvador",
        "São Luís",
        "São Paulo",
        "Teresina",
        "Vitória",
    )
}

DF_NEIGHBORHOODS = {
    "aguas claras": ("Águas Claras", "Águas Claras"),
    "aguas claras norte": ("Norte (Águas Claras)", "Águas Claras"),
    "aguas claras (norte)": ("Norte (Águas Claras)", "Águas Claras"),
    "norte (aguas claras)": ("Norte (Águas Claras)", "Águas Claras"),
    "aguas claras sul": ("Sul (Águas Claras)", "Águas Claras"),
    "aguas claras (sul)": ("Sul (Águas Claras)", "Águas Claras"),
    "sul (aguas claras)": ("Sul (Águas Claras)", "Águas Claras"),
    "taguatinga": ("Taguatinga", "Taguatinga"),
    "taguatinga norte": ("Taguatinga Norte", "Taguatinga"),
    "taguatinga sul": ("Taguatinga Sul", "Taguatinga"),
    "taguatinga/df": ("Taguatinga", "Taguatinga"),
    "taguatinga / df": ("Taguatinga", "Taguatinga"),
    "guara": ("Guará", "Guará"),
    "guara i": ("Guará I", "Guará"),
    "guara ii": ("Guará II", "Guará"),
    "vicente pires": ("Vicente Pires", "Vicente Pires"),
    "v. pires": ("Vicente Pires", "Vicente Pires"),
}

# No personal-name alias has been approved. New sellers remain valid values.
SELLER_EQUIVALENCES = {}

PORTUGUESE_MONTHS = {
    "jan": 1,
    "janeiro": 1,
    "fev": 2,
    "fevereiro": 2,
    "mar": 3,
    "marco": 3,
    "abr": 4,
    "abril": 4,
    "mai": 5,
    "maio": 5,
    "jun": 6,
    "junho": 6,
    "jul": 7,
    "julho": 7,
    "ago": 8,
    "agosto": 8,
    "set": 9,
    "setembro": 9,
    "out": 10,
    "outubro": 10,
    "nov": 11,
    "novembro": 11,
    "dez": 12,
    "dezembro": 12,
}

# Explicit vocabulary for month-first dates, independent of OS locale.
MONTH_FIRST_MONTHS = {
    **PORTUGUESE_MONTHS,
    "jan": 1,
    "january": 1,
    "feb": 2,
    "february": 2,
    "mar": 3,
    "march": 3,
    "apr": 4,
    "april": 4,
    "may": 5,
    "jun": 6,
    "june": 6,
    "jul": 7,
    "july": 7,
    "aug": 8,
    "august": 8,
    "sep": 9,
    "sept": 9,
    "september": 9,
    "oct": 10,
    "october": 10,
    "nov": 11,
    "november": 11,
    "dec": 12,
    "december": 12,
}
