

class RequiredText(types.TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return fmt_text(value, required=True)

    def process_result_value(self, value, dialect):
        return value


class NotRequiredText(types.TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return fmt_text(value, required=False)

    def process_result_value(self, value, dialect):
        return value


class RequiredStateAcronym(types.TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return fmt_text(value, required=True).upper()

    def process_result_value(self, value, dialect):
        return value


class PhoneNumberText(types.TypeDecorator):
    impl = String
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return fmt_phonenumber(value)

    def process_result_value(self, value, dialect):
        return value


class CurrencyAmount(types.TypeDecorator):
    impl = Numeric
    cache_ok = True

    def process_bind_param(self, value, dialect):
        return fmt_currency(value)

    def process_result_value(self, value, dialect):
        if value:
            return round(Decimal(value), 2)


REQUIRED_TYPES = [RequiredStateAcronym, RequiredText, PhoneNumberText]


