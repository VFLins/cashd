from decimal import Decimal

from sqlalchemy.types import Integer, String, TypeDecorator

from cashd_core.fmt import FmtCurrency, FmtPhone, FmtName, FmtRequiredName


class RequiredText(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return FmtRequiredName(value).value


class NotRequiredText(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return FmtName(value).value or ""


class RequiredStateAcronym(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return FmtRequiredName(value).value.upper()


class PhoneNumberText(TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return FmtPhone(value).value


class CurrencyAmount(TypeDecorator):
    impl = Integer
    cache_ok = True

    def process_bind_param(self, value, dialect):
        fmt = FmtCurrency(cents=value)
        if not fmt.is_valid():
            raise ValueError(fmt.invalid_reason)
        return fmt.value

    def coerce_compared_value(self, op, value):
        return Integer()


REQUIRED_TYPES = [RequiredStateAcronym, RequiredText, PhoneNumberText]
