"""Display helpers; never normalize or persist customer data."""

import re

import phonenumbers

_E164 = re.compile(r"\+[1-9][0-9]{1,14}\Z", flags=re.ASCII)


def format_phone(value):
    """Display valid E.164 phones nationally in Brazil, internationally elsewhere.

    Noncanonical, invalid and incomplete values stay as supplied. Parsing has no
    default region, and the E.164 round trip prevents implicit digit corrections.
    None becomes an empty string; templates can choose their own null marker.
    """
    if value is None:
        return ""
    if not isinstance(value, str) or not _E164.fullmatch(value):
        return value
    try:
        number = phonenumbers.parse(value, None)
    except phonenumbers.NumberParseException:
        return value
    if (
        not phonenumbers.is_valid_number(number)
        or phonenumbers.format_number(number, phonenumbers.PhoneNumberFormat.E164) != value
    ):
        return value
    number_format = (
        phonenumbers.PhoneNumberFormat.NATIONAL
        if phonenumbers.region_code_for_number(number) == "BR"
        else phonenumbers.PhoneNumberFormat.INTERNATIONAL
    )
    return phonenumbers.format_number(number, number_format)
