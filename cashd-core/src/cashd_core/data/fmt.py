
from decimal import Decimal

import phonenumbers


def fmt_text(inp: str | None, required: bool = False) -> str:
    """Coerces input into a title cased string.

    :param inp: Input value
    :param required: Boolean value indicating if it is allowed to be empty.
    :raises ValueError: If it cannot be coerced to expected format.
    """
    if inp is None:
        inp = ""
    if required and (len(inp) == 0):
        raise ValueError("Campo obrigatório não pode ficar vazio")
    return inp.title()


def fmt_phonenumber(inp: str) -> str:
    """Coerces input into a formatted phone number.

    :param inp: Input value
    :raises ValueError: If it cannot be coerced to expected format.
    """
    try:
        return phonenumbers.format_number(
            numobj=phonenumbers.parse(inp, "BR"),
            num_format=phonenumbers.PhoneNumberFormat.NATIONAL,
        )
    except phonenumbers.NumberParseException:
        raise ValueError("Número de telefone inválido")


def fmt_currency(inp: str | float ) -> int:
    """Coerces input into a non-zero integer value used to store currency in db.

    :param inp: Input value
    :raises ValueError: If it cannot be coerced to expected format.
    """
    if isinstance(inp, (str)):
        inp = inp.replace(",", "").replace(".", "")
    if isinstance(inp, (Decimal, float)):
        inp = inp * 100
    return int(inp)
